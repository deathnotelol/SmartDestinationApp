# Pilot City Hotel & Restaurant Directory

The live Hotel & Restaurant recommendation endpoint uses the SQLite `supporting_businesses` catalogue in the production database. It no longer reads the synthetic rows or the TF-IDF supporting-model artifacts.

## Pilot scope

- Yangon
- Mandalay
- Naypyidaw
- Bagan / Nyaung-U
- Taunggyi

The initial catalogue is seeded once when the API starts and the table is empty. It contains named hotels and restaurants with a public source URL. The seed source is an official business website, an official branch/dining page, a tourism authority/member directory, or a named business listing. A source listing establishes that a business is publicly listed; it does not prove that it is currently open, accepting guests, or has a particular price or availability.

## Recommendation policy

- Only active rows in the five pilot cities are returned.
- Synthetic/demo profiles are never returned by the recommendation endpoint.
- A destination outside the five pilot cities receives no fallback to another city or to fictional profiles.
- Price, phone, image, and website fields are optional. Unknown prices remain blank.
- New admin-created rows require a source URL.
- `source_listed_not_live_verified` is the default status. Set `admin_verified` only after direct confirmation with the business.
- Area matching is city/locality-level. It is not a claim that the business is next to a particular attraction.

## Admin CRUD

Open `/admin` and choose **Hotels & Restaurants**. Admin users can create, read, update, deactivate/reactivate, and delete hotel or restaurant records. The directory is stored in the persistent SQLite database, so CRUD changes survive frontend/backend releases and do not require retraining a model.

Fields include business type, name, pilot city, region, address, cuisine/facilities, optional price range, phone, website, source URL, optional image URL, verification status, and recommendation visibility.

## Legacy academic data

`data/supporting/hotels.csv` and `restaurants.csv` remain as historical/model-training datasets and still contain illustrative synthetic rows. They are not the live recommendation source. Do not use their synthetic profiles as factual travel listings.
