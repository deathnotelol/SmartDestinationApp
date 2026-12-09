# External Travel Content and Image Policy

## Tripadvisor content

Do not scrape Tripadvisor pages or copy its photos, review text, ratings, or listing data into this project. Tripadvisor's Terms of Use prohibit automated collection without express written permission.

Official integration options:
- Tripadvisor Content API: https://www.tripadvisor.com/developers
- Terra documentation: https://docs.terra.tripadvisor.com/docs/overview

Tripadvisor's developer information describes API access to location details, photos, reviews and other travel content. Access is subject to account approval, package/usage limits, display attribution, caching and other contractual requirements. The current Content API page advertises the first 5,000 calls per month at no charge after signup, but billing information is required and overages can be charged. Verify the current plan and terms before enabling it.

The older JSON Partner API documentation says that product is being sunset in favour of Terra. New integrations should review Terra rather than build against the legacy JSON Partner API.

## AI / ML restrictions

Tripadvisor's partnership terms restrict using licensed Tripadvisor materials for AI or machine-learning model training or fine-tuning. If an approved API integration is added, keep Tripadvisor content in the display/integration layer and do not add it to the project's training corpus, embeddings, TF-IDF index, or model evaluation data unless Tripadvisor provides explicit written rights that permit that use.

## Recommended project approach

1. Keep the existing Myanmar destination CSV and SQLite database as the project's primary catalogue.
2. Use images with clear licensing/permission or images owned by the project.
3. If API access is approved, request permitted location details/photos/reviews at runtime and follow Tripadvisor's attribution, linking, refresh, caching and display requirements.
4. Store the external provider ID and source/verification metadata separately from the project's own destination ID.
5. If API access is not approved, do not scrape. Continue with the existing destination image manifest and clearly label missing or approximate information.
