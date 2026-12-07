# Destination Admin and Home Browsing Improvements

## What changed

### 1. Admin destination manager
- The table no longer renders every destination row and thumbnail in one page.
- Search and Region/Category filters remain available.
- The table is paginated, with 10, 20 or 30 records per page (20 by default).
- Only the current page renders thumbnails and View/Edit/Delete controls.
- Search now also checks the Town / Area field.

### 2. Editing enriched destination information
The Edit Destination form retains the existing core fields and adds the important fields introduced by the enriched catalogue:
- Town / Area and popularity level
- Landscape type
- Latitude and longitude
- Recommended visit duration in hours
- Best season and ideal months
- Activity tags and transport options
- Mobility/accessibility
- Opening hours, current access status and safety status
- Estimated cost tier and entrance-fee status
- Indoor/outdoor setting, family-friendly estimate and photo opportunities
- Illustrative accommodation, food, entrance, local transport and other cost estimates

The database update function now accepts only known destination columns (a whitelist), converts numeric values safely, and updates only fields supplied by the edit form. Dataset source IDs are not editable through this form.

### 3. Default home discovery
- When the app first opens, the Destination Results column displays five featured destinations without requiring a chat question.
- Featured ranking uses the catalogue's popularity level first, then available user rating and review-count data.
- When a user asks a question, the existing chat-driven recommendation results continue to take priority.

### 4. Browse all destinations
- A separate Explore All Destinations section provides keyword search, Region and Category filters.
- It displays six compact destination cards per page.
- On the initial home view, the five featured cards are excluded from the browse list to avoid immediate duplication.
- Only the visible page's cards and images are rendered; the full 1,000-record catalogue remains available for search and filtering.

## Notes and limitations
- Pagination reduces Streamlit UI rendering work; the app still loads the destination DataFrame for filtering, itinerary planning and recommendation features.
- Popularity ranking depends on the quality/completeness of the dataset's popularity, rating and review-count fields. It is a catalogue-based ordering, not live popularity analytics.
- Cost fields are illustrative project estimates and must not be represented as verified current prices.
- Coordinates may be approximate township/locality-centre proxies rather than exact attraction entrances.
