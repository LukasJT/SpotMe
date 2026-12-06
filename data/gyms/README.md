# Ontario gym candidates (Overture Places 2026-11-18.0)

7,989 gyms and training studios in Ontario, extracted on 2026-12-06 from the [Overture Maps](https://overturemaps.org) Places theme with [`tools/gym-ingestion/overture_ontario.py`](../../tools/gym-ingestion/overture_ontario.py). These are **review candidates, not an approved directory**: nothing has been imported into a database, and no record is approved.

| File | Contents |
| --- | --- |
| `ontario-overture-2026-11-18.0.json` | One record per place, in the `prepare-gyms` input format plus review fields (coordinates, postcode, facility type, Overture category, confidence, website). |
| `ontario-localities.json` | Municipality manifest built from the address locality field. |
| `ontario-overture-2026-11-18.0.duplicates.json` | 128 records with the same name and address as another record, flagged by `prepare-gyms`. |
| `ontario-overture-2026-11-18.0.summary.json` | Counts by category, facility type, and locality, and what was excluded. |

## How it was selected

Included Overture categories: gym, yoga, Pilates, barre, spin/cycling, boot camp and cardio classes, tai chi, boxing, kickboxing, martial arts, self-defence, and climbing gyms. Excluded: personal trainers without a facility, dance and gymnastics studios, and non-training recreation (bowling, golf, arenas classified as such). Places marked permanently closed, outside Ontario, or without a name, street address, and locality were dropped. Records with Overture confidence below 0.5 (826) have `needs_review: true`.

Re-run against a newer release with `python tools/gym-ingestion/overture_ontario.py --release <release>` (needs `pip install duckdb`; reads Overture's public bucket, no keys).

## Known limits

- **Not complete.** Overture does not guarantee coverage. Measure recall against a manually checked sample before calling this the full Ontario list (see [the gym directory spec](../../docs/04-gym-directory.md)).
- **Localities are not official municipalities.** Codes come from the address locality, so former municipalities such as Etobicoke, North York, and Scarborough appear separately from Toronto, and spelling variants may split a town. Map them to the Ontario municipal boundary dataset before import.
- **Category noise.** Spot checks found arenas, physiotherapy clinics, and coaching businesses labelled `gym`. Climbing gyms are mostly labelled `gym`, so only one carries the climbing type.
- Phones and emails were deliberately left out.

## Attribution and licences

Contains data from Overture Maps Foundation Places, release 2026-11-18.0. Each record's `licence_reference` lists its upstream datasets and licences: CDLA-Permissive-2.0 (Overture, Meta, Microsoft, Uberall, DAC, RenderSEO, BrightQuery), Apache-2.0 (Foursquare), and CC0-1.0 (AllThePlaces). Keep these notices, and Foursquare's notice, wherever this data is redistributed. See [Overture attribution](https://docs.overturemaps.org/attribution/).
