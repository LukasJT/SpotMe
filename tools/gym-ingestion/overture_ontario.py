"""Extract Ontario gyms and training studios from an Overture Maps release, place by place.

Usage: python tools/gym-ingestion/overture_ontario.py [--release 2026-11-18.0] [--out data/gyms]
Requires: pip install duckdb  (reads Overture's public S3 bucket anonymously; no API keys)

1. Finds gyms by Overture category, plus a name-based pass for gyms filed under other categories.
2. Loads every Ontario populated place (city, town, village, hamlet) and municipal/county boundaries.
3. Assigns each gym to the municipality and county boundary that contains it and to its nearest place.
4. Lists every place with its gym count and the distance to its nearest gym.

Produces review files only. Nothing is imported into a database. See docs/04-gym-directory.md.
"""
import argparse, json, re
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
    'rock_climbing_gym': 'climbing', 'karate_club': 'combat', 'taekwondo_club': 'combat', 'judo_club': 'combat',
    'jiu_jitsu_club': 'combat', 'muay_thai_club': 'combat', 'mma_club': 'combat',
}
# Second pass: names that clearly describe a training facility, filed under a generic sports or
# community category (or none). Other categories (daycares, coaches, agencies, clinics) are too noisy.
NAME_ALLOWED_CATEGORIES = {None, 'sports_and_recreation', 'sport_or_fitness_facility', 'sport_or_recreation_club',
                           'community_center', 'recreation_center', 'rock_climbing_spot', 'fitness_studio',
                           'sports_club_and_league', 'athletic_club', 'swimming_pool', 'sports_complex'}
NAME_PATTERNS = [
    (r'\b(climbing|bouldering)\s+(gym|centre|center)\b|\bboulder(ing)?\b', 'climbing'),
    (r'\b(boxing|kickboxing|karate|taekwondo|tae kwon do|jiu[ -]?jitsu|bjj|judo|muay thai|mma|martial arts|kung fu|krav maga)\b', 'combat'),
    (r'\b(yoga|pilates|barre|crossfit|spin studio|cycle studio|bootcamp|boot camp)\b', 'studio'),
    (r'\b(gym|fitness|athletic club|health club|ymca|goodlife|anytime fitness|planet fitness|la fitness|orangetheory|f45|crunch)\b', 'gym'),
]
ONTARIO_POSTCODE = re.compile(r'^[KLMNP]\d[A-Z] ?\d[A-Z]\d$')  # used only when the region field is missing
# Ontario single-tier cities that Overture models as a county containing former municipalities.
SINGLE_TIER_CITIES = {'Toronto', 'Ottawa', 'Hamilton', 'Greater Sudbury', 'Chatham-Kent', 'Kawartha Lakes'}
MIN_CONFIDENCE = 0.5
NEAREST_PLACE_MAX_KM = 15


def name_type(name):
    lowered = name.lower()
    for pattern, kind in NAME_PATTERNS:
        if re.search(pattern, lowered): return kind
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--release', default='2026-11-18.0')
    parser.add_argument('--out', default='data/gyms')
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = f"s3://overturemaps-us-west-2/release/{args.release}"

    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2';")

    print('Reading places...')
    name_regex = '|'.join(p for p, _ in NAME_PATTERNS)
    categories = ', '.join(f"'{c}'" for c in CATEGORY_MAP)
    rows = con.sql(f"""
      SELECT id, ST_Y(geometry) lat, ST_X(geometry) lon, confidence, operating_status,
             names.primary name, taxonomy.primary category, addresses[1] address, websites[1] website,
             list_transform(sources, lambda s: struct_pack(dataset := s.dataset, license := s.license, update_time := s.update_time)) sources
      FROM read_parquet('{base}/theme=places/type=place/*', hive_partitioning=1)
      WHERE bbox.xmin BETWEEN -95.2 AND -74.3 AND bbox.ymin BETWEEN 41.6 AND 56.9
        AND addresses[1].country = 'CA'
        AND (taxonomy.primary IN ({categories}) OR regexp_matches(lower(names.primary), '{name_regex}'))
    """).fetchall()

    records, excluded = [], Counter()
    for (pid, lat, lon, confidence, status, name, category, address, website, sources) in rows:
        address = address or {}
        region, postcode = address.get('region'), (address.get('postcode') or '').upper().strip()
        if not (region in ('ON', 'CA-ON') or (region is None and ONTARIO_POSTCODE.match(postcode))):
            excluded['outside_ontario'] += 1; continue
        if status == 'permanently_closed': excluded['permanently_closed'] += 1; continue
        if not name or not address.get('freeform'): excluded['missing_name_or_address'] += 1; continue
        if category in CATEGORY_MAP:
            facility, match = CATEGORY_MAP[category], 'category'
        else:
            facility, match = name_type(name), 'name'
            if not facility or category not in NAME_ALLOWED_CATEGORIES: excluded['name_match_other_category'] += 1; continue
        updated = max((s['update_time'] for s in sources if s['update_time']), default=None)
        records.append({
            'provider': 'overture',
            'provider_record_id': pid,
            'licence_reference': f"Overture Maps {args.release}; " + ', '.join(sorted({f"{s['dataset']} ({s['license']})" for s in sources})),
            'municipality_code': None,  # filled from the boundary join below
            'display_name': name.strip(),
            'street_address': address['freeform'].strip(),
            'observed_at': updated if updated and re.match(r'^\d{4}-\d{2}-\d{2}T', updated) else f"{args.release[:10]}T00:00:00Z",
            # Extra review fields; prepare-gyms ignores them.
            'address_locality': (address.get('locality') or '').strip() or None,
            'postcode': postcode or None,
            'lat': round(lat, 6), 'lon': round(lon, 6),
            'facility_type': facility,
            'overture_category': category,
            'match': match,
            'confidence': round(confidence, 3),
            'needs_review': match == 'name' or confidence < MIN_CONFIDENCE,
            'website': website,
        })

    print('Reading Ontario places and boundaries...')
    con.sql(f"""CREATE TABLE places AS
      SELECT id, names.primary name, coalesce(class, 'unclassified') class, population,
             ST_Y(geometry) lat, ST_X(geometry) lon
      FROM read_parquet('{base}/theme=divisions/type=division/*', hive_partitioning=1)
      WHERE country = 'CA' AND region = 'CA-ON' AND subtype = 'locality'""")
    con.sql(f"""CREATE TABLE areas AS
      SELECT division_id, subtype, names.primary name, geometry, ST_Area(geometry) size
      FROM read_parquet('{base}/theme=divisions/type=division_area/*', hive_partitioning=1)
      WHERE country = 'CA' AND region = 'CA-ON' AND subtype IN ('locality', 'county') AND class = 'land'""")
    con.sql("CREATE TABLE gyms (id VARCHAR, lat DOUBLE, lon DOUBLE)")
    con.executemany("INSERT INTO gyms VALUES (?, ?, ?)", [(r['provider_record_id'], r['lat'], r['lon']) for r in records])
    con.sql("CREATE TABLE place_area AS SELECT p.id, a.subtype, a.division_id, a.name, a.size FROM places p JOIN areas a ON ST_Contains(a.geometry, ST_Point(p.lon, p.lat))")
    haversine = "6371.0088 * 2 * asin(sqrt(pow(sin(radians(b.lat - a.lat) / 2), 2) + cos(radians(a.lat)) * cos(radians(b.lat)) * pow(sin(radians(b.lon - a.lon) / 2), 2)))"

    # Ordering by size keeps the largest containing boundary of each kind.
    gym_area = {}
    for gid, subtype, division_id, name in con.sql(
            "SELECT g.id, a.subtype, a.division_id, a.name FROM gyms g JOIN areas a ON ST_Contains(a.geometry, ST_Point(g.lon, g.lat)) ORDER BY a.size").fetchall():
        gym_area.setdefault(gid, {})[subtype] = (division_id, name)
    nearest = {gid: (pid, km) for gid, pid, km in con.sql(f"""
      SELECT a.id, arg_min(b.id, {haversine}), min({haversine}) FROM gyms a CROSS JOIN places b GROUP BY a.id""").fetchall()}
    place_info = {pid: dict(name=name, cls=cls, population=pop)
                  for pid, name, cls, pop in con.sql("SELECT id, name, class, population FROM places").fetchall()}

    municipalities = {}
    for r in records:
        area = gym_area.get(r['provider_record_id'], {})
        muni, county = area.get('locality'), area.get('county')
        if not muni and not county: excluded['outside_ontario_boundaries'] += 1; r['drop'] = True; continue
        r['community'] = None
        if county and county[1] in SINGLE_TIER_CITIES:
            # Overture stores amalgamated cities as the county and their former municipalities as localities.
            r['community'] = muni[1] if muni and muni[1] != county[1] else None
            muni = county
        # Unorganized territory has no municipal boundary; fall back to the county/district.
        code, label = muni or county
        r['municipality_code'] = code
        r['municipality'] = label
        r['county'] = county[1] if county else None
        pid, km = nearest[r['provider_record_id']]
        r['nearest_place'] = place_info[pid]['name'] if km <= NEAREST_PLACE_MAX_KM else None
        r['nearest_place_km'] = round(km, 2)
        r['_place'] = pid if km <= NEAREST_PLACE_MAX_KM else None
        municipalities.setdefault(code, {'province': 'ON', 'municipality_code': code, 'name': label,
                                         'county': r['county'], 'gym_count': 0})['gym_count'] += 1
    records = [r for r in records if not r.get('drop')]
    records.sort(key=lambda r: (r['municipality'], r['display_name'].lower(), r['street_address']))

    # Every populated place, with gyms whose nearest place it is and the distance to the closest gym.
    place_counts = Counter(r.pop('_place') for r in records)
    closest = dict(con.sql(f"SELECT a.id, min({haversine}) FROM places a CROSS JOIN gyms b GROUP BY a.id").fetchall())
    place_area = {}
    for pid, subtype, division_id, name in con.sql("SELECT id, subtype, division_id, name FROM place_area ORDER BY size").fetchall():
        place_area.setdefault(pid, {})[subtype] = name
    for area in place_area.values():
        if area.get('county') in SINGLE_TIER_CITIES: area['locality'] = area['county']
    places = sorted(({
        'overture_division_id': pid, 'name': info['name'], 'class': info['cls'], 'population': info['population'],
        'municipality': place_area.get(pid, {}).get('locality'), 'county': place_area.get(pid, {}).get('county'),
        'gyms_nearest_here': place_counts.get(pid, 0), 'closest_gym_km': round(closest.get(pid, 0), 2),
    } for pid, info in place_info.items()), key=lambda p: (-(p['population'] or 0), p['name']))

    name = f"ontario-overture-{args.release}"
    write = lambda file, data: (out / file).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    write(f"{name}.json", records)
    write('ontario-municipalities.json', sorted(municipalities.values(), key=lambda m: m['name']))
    write('ontario-places.json', places)
    stale = out / 'ontario-localities.json'
    if stale.exists(): stale.unlink()

    by_class = {}
    for p in places:
        c = by_class.setdefault(p['class'], Counter())
        c['places'] += 1
        c['with_gym_nearest_here'] += p['gyms_nearest_here'] > 0
        c['gym_within_10km'] += p['closest_gym_km'] <= 10
    summary = {
        'release': args.release, 'records': len(records),
        'needs_review': sum(r['needs_review'] for r in records),
        'by_match': dict(Counter(r['match'] for r in records)),
        'by_facility_type': dict(Counter(r['facility_type'] for r in records).most_common()),
        'by_category': dict(Counter(r['overture_category'] for r in records).most_common(40)),
        'municipalities_with_gyms': len(municipalities),
        'top_municipalities': dict(Counter({m['name']: m['gym_count'] for m in municipalities.values()}).most_common(25)),
        'populated_places': {k: dict(v) for k, v in by_class.items()},
        'towns_and_cities_without_a_gym_within_10km': [p['name'] for p in places
            if p['class'] in ('city', 'town') and p['closest_gym_km'] > 10],
        'excluded': dict(excluded),
    }
    write(f"{name}.summary.json", summary)
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
