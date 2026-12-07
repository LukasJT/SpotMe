# Ontario gym candidates (Overture 2026-11-18.0)

8,313 gyms and training studios across Ontario, extracted on 2026-12-06 from [Overture Maps](https://overturemaps.org) with [`tools/gym-ingestion/overture_ontario.py`](../../tools/gym-ingestion/overture_ontario.py). Each gym is assigned to the municipal boundary that contains it, and every one of Ontario's 2,142 populated places is listed with its gym coverage. These are **review candidates, not an approved directory**: nothing has been imported into a database, and no record is approved.

| File | Contents |
| --- | --- |
| `ontario-overture-2026-11-18.0.json` | One record per gym, in the `prepare-gyms` input format plus review fields: coordinates, postcode, municipality, county, former-municipality `community` (e.g. North York), nearest populated place, facility type, Overture category, how it matched, confidence, website. |
| `ontario-municipalities.json` | The 281 municipalities that have gyms, keyed by Overture boundary ID. This is the `prepare-gyms` manifest. |
| `ontario-places.json` | Every Ontario city, town, village, hamlet and unclassified settlement (2,142), with population where known, municipality, county, the number of gyms nearest to it, and the distance to its closest gym. |
| `ontario-overture-2026-11-18.0.duplicates.json` | 133 records with the same name and address as another, flagged by `prepare-gyms`. |
| `ontario-overture-2026-11-18.0.summary.json` | Counts by category, match type, municipality and place class, plus the 70 towns and cities with no gym within 10 km. |

## How it was selected

1. **By category (8,021):** gym, yoga, Pilates, barre, spin/cycling, boot camp and cardio classes, tai chi, boxing, kickboxing, martial arts (including karate, taekwondo, judo, jiu-jitsu, Muay Thai, MMA clubs), self-defence, and climbing gyms.
2. **By name (292):** places whose name clearly describes a training facility (gym, fitness, CrossFit, YMCA, BJJ, bouldering, and so on) but which Overture filed under a generic sports, recreation or community-centre category, or none. Name matches from other categories (daycares, coaches, clinics, stores) are dropped as too noisy.

Excluded: personal trainers without a facility, dance and gymnastics studios, non-training recreation, places marked permanently closed, places outside Ontario, and places without a name or street address. 1,117 records have `needs_review: true` (every name match, plus anything with Overture confidence below 0.5).

**Municipalities** come from Overture's boundary polygons, not the address text. Toronto, Ottawa, Hamilton, Greater Sudbury, Chatham-Kent and Kawartha Lakes are stored by Overture as a county containing their former municipalities; gyms there are assigned to the amalgamated city with the former name kept in `community`. Gyms in unorganized territory fall back to their district.

Re-run against a newer release with `python tools/gym-ingestion/overture_ontario.py --release <release>` (needs `pip install duckdb`; reads Overture's public bucket, no keys).

## Coverage by place

| Place class | Places | Has a gym nearest to it | Gym within 10 km |
| --- | ---: | ---: | ---: |
| City | 53 | 51 | 52 |
| Town | 260 | 168 | 191 |
| Village | 656 | 185 | 418 |
| Hamlet | 929 | 177 | 670 |
| Unclassified | 244 | 38 | 139 |

Most towns without a nearby gym are remote northern communities and First Nations (Moosonee, Attawapiskat, Red Lake, Wawa). A few southern ones (The Blue Mountains, Essex, Morrisburg, Chesley) are more likely gaps in the source data and are worth checking by hand.

## Known limits

- **Not complete.** Overture does not guarantee coverage. Measure recall against a manually checked sample before calling this the full Ontario list (see [the gym directory spec](../../docs/04-gym-directory.md)).
- **Category noise.** Spot checks found arenas, physiotherapy clinics and coaching businesses labelled `gym`. Climbing gyms are mostly labelled `gym`, so few carry the climbing type.
- Phones and emails were deliberately left out.

## Attribution and licences

Contains data from Overture Maps Foundation, release 2026-11-18.0 (Places and Divisions themes). Each record's `licence_reference` lists its upstream datasets and licences: CDLA-Permissive-2.0 (Overture, Meta, Microsoft, Uberall, DAC, RenderSEO, BrightQuery), Apache-2.0 (Foursquare), and CC0-1.0 (AllThePlaces). The Divisions boundaries and populated places come from OpenStreetMap (ODbL-1.0, © OpenStreetMap contributors) and Esri Community Maps (CC-BY-4.0). The municipality, county, community and place fields are derived from them, so decide the ODbL treatment before shipping those fields in the product (see the spec). Keep these notices, and Foursquare's notice, wherever this data is redistributed. See [Overture attribution](https://docs.overturemaps.org/attribution/).
