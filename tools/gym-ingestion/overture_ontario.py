"""Extract Ontario gyms and training studios from an Overture Maps Places release.

Usage: python tools/gym-ingestion/overture_ontario.py [--release 2026-11-18.0] [--out data/gyms]
Requires: pip install duckdb  (reads Overture's public S3 bucket anonymously; no API keys)

Produces review files only. Nothing is imported into a database. See docs/04-gym-directory.md.
"""
import argparse, json, re, unicodedata
from collections import Counter
from pathlib import Path
import duckdb

# Overture taxonomy.primary -> SpotMe facility type. Excluded on purpose: fitness_trainer (no public
# facility), dance_studio, gymnastics_center (mostly youth programs), and non-training recreation.
CATEGORY_MAP = {
    'gym': 'gym', 'cycle_studio': 'studio', 'boot_camp': 'studio', 'cardio_class': 'studio',
    'cycling_class': 'studio', 'yoga_studio': 'studio', 'pilates_studio': 'studio', 'barre_class': 'studio',
    'tai_chi_studio': 'studio', 'boxing_gym': 'combat', 'boxing_class': 'combat', 'kickboxing_club': 'combat',
    'martial_arts_club': 'combat', 'chinese_martial_arts_club': 'combat', 'self_defense_class': 'combat',
    'rock_climbing_gym': 'climbing',
}
# Ontario postal codes start with K, L, M, N or P; used only when the region field is missing.
ONTARIO_POSTCODE = re.compile(r'^[KLMNP]\d[A-Z] ?\d[A-Z]\d$')
MIN_CONFIDENCE = 0.5


def slug(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    text = re.sub(r'\bst\.?\s', 'saint ', text + ' ').strip()
    return 'on-' + re.sub(r'[^a-z0-9]+', '-', text).strip('-')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--release', default='2026-11-18.0')
    parser.add_argument('--out', default='data/gyms')
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2';")
    categories = ', '.join(f"'{c}'" for c in CATEGORY_MAP)
    rows = con.sql(f"""
      SELECT id, ST_Y(geometry) lat, ST_X(geometry) lon, confidence, operating_status,
             names.primary name, taxonomy.primary category, addresses[1] address, websites[1] website,
             list_transform(sources, lambda s: struct_pack(dataset := s.dataset, license := s.license, update_time := s.update_time)) sources
      FROM read_parquet('s3://overturemaps-us-west-2/release/{args.release}/theme=places/type=place/*', hive_partitioning=1)
      WHERE bbox.xmin BETWEEN -95.2 AND -74.3 AND bbox.ymin BETWEEN 41.6 AND 56.9
        AND addresses[1].country = 'CA' AND taxonomy.primary IN ({categories})
    """).fetchall()

    records, excluded = [], Counter()
    for (pid, lat, lon, confidence, status, name, category, address, website, sources) in rows:
        address = address or {}
        region, postcode = address.get('region'), (address.get('postcode') or '').upper().strip()
        in_ontario = region in ('ON', 'CA-ON') or (region is None and ONTARIO_POSTCODE.match(postcode))
        if not in_ontario: excluded['outside_ontario'] += 1; continue
        if status == 'permanently_closed': excluded['permanently_closed'] += 1; continue
        if not name or not address.get('freeform') or not address.get('locality'):
            excluded['missing_name_or_address'] += 1; continue
        updated = max((s['update_time'] for s in sources if s['update_time']), default=None)
        records.append({
            'provider': 'overture',
            'provider_record_id': pid,
            'licence_reference': f"Overture Maps {args.release}; " + ', '.join(sorted({f"{s['dataset']} ({s['license']})" for s in sources})),
            'municipality_code': slug(address['locality']),
            'display_name': name.strip(),
            'street_address': address['freeform'].strip(),
            'observed_at': updated if updated and re.match(r'^\d{4}-\d{2}-\d{2}T', updated) else f"{args.release[:10]}T00:00:00Z",
            # Extra review fields; prepare-gyms ignores them.
            'locality': address['locality'].strip(),
            'postcode': postcode or None,
            'lat': round(lat, 6), 'lon': round(lon, 6),
            'facility_type': CATEGORY_MAP[category],
            'overture_category': category,
            'confidence': round(confidence, 3),
            'needs_review': confidence < MIN_CONFIDENCE,
            'website': website,
        })
    records.sort(key=lambda r: (r['municipality_code'], r['display_name'].lower(), r['street_address']))

    municipalities = {}
    for r in records:
        municipalities.setdefault(r['municipality_code'], Counter())[r['locality']] += 1
    manifest = [{'province': 'ON', 'municipality_code': code, 'name': names.most_common(1)[0][0], 'gym_count': sum(names.values())}
                for code, names in sorted(municipalities.items())]

    name = f"ontario-overture-{args.release}"
    (out / f"{name}.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'ontario-localities.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    summary = {
        'release': args.release, 'records': len(records),
        'needs_review_low_confidence': sum(r['needs_review'] for r in records),
        'by_facility_type': dict(Counter(r['facility_type'] for r in records).most_common()),
        'by_category': dict(Counter(r['overture_category'] for r in records).most_common()),
        'top_localities': dict(Counter(r['locality'] for r in records).most_common(25)),
        'localities': len(manifest), 'excluded': dict(excluded),
    }
    (out / f"{name}.summary.json").write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
