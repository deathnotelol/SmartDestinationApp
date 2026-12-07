# Smart Destination & Itinerary Recommender
## Project Documentation — Current Progress

**Repository:** [deathnotelol/SmartDestinationApp](https://github.com/deathnotelol/SmartDestinationApp)  
**Status:** Functional prototype / ongoing development

## 1. Project Overview

Smart Destination & Itinerary Recommender is a web application for discovering tourist destinations in Myanmar. It provides two main, currently independent features:

1. **AI Destination Recommendation** — recommends destinations similar to a selected or queried destination.
2. **AI Itinerary Planner** — creates regional, day-by-day trip alternatives based on a starting city, travel duration, filters, and an estimated budget.

The two features operate independently; itinerary generation does not currently consume the recommendation feature's output.

## 2. Project Objectives

- Make Myanmar tourist destinations easier to explore and discover.
- Apply machine-learning and text-similarity techniques to destination recommendation.
- Allow users to compare destinations using attributes such as category, region, budget, season, and rating.
- Generate illustrative multi-day travel plans with estimated expenses.
- Present recommendation and itinerary results through an accessible web interface.

## 3. Technology Stack

| Technology | Role |
|---|---|
| Python | Main application and data-processing language |
| Streamlit | Interactive web application |
| SQLite | Destination data storage |
| Pandas / NumPy | Dataset processing and numerical operations |
| Scikit-learn | TF-IDF and similarity calculations |
| PyTorch | Autoencoder model development |
| GitHub | Version control and source-code hosting |

## 4. Dataset and Database

The project uses an enriched Myanmar tourism dataset containing approximately 1,000 destination records. The dataset includes destination names, regions, categories, budget levels, descriptions, ratings, recommended visit durations, seasonal information, and geographic coordinates.

The data is imported into an SQLite database for application use. Geographic coordinates are also used by the itinerary planner for approximate distance and travel-time calculations.

Supporting documentation:
- [Dataset Audit](DATASET_AUDIT.md)
- [Geographic Audit](GEOGRAPHIC_AUDIT.md)
- [Model and Database Workflow](MODEL_DATABASE_WORKFLOW.md)

## 5. AI Destination Recommendation

The recommendation feature combines learned destination representations with text-based similarity.

### 5.1 Autoencoder

- Uses an unsupervised reconstruction-learning approach.
- Encodes destination feature data into a lower-dimensional latent representation.
- The current embedding representation has 128 dimensions.

### 5.2 TF-IDF and Cosine Similarity

- Converts destination text and descriptive information into numerical text features.
- Uses cosine similarity to estimate textual similarity between destinations.

### 5.3 Hybrid Ranking

The current hybrid weighting is:
- Autoencoder similarity: **80%**
- TF-IDF similarity: **20%**

Additional destination metadata, including category, region, budget, season, and rating, can influence ranking.

Implemented recommendation capabilities include destination lookup, similar-destination ranking, top-N results, similarity-score display, alias handling for selected destination names, and basic diversity handling to reduce repeated attraction families.

### 5.4 Evaluation Notes

Previous model evaluation runs reported:
- Embedding matrix size: **1,000 × 128**
- Category match rate: **92.32%**
- Region match rate: **84.60%**
- Best validation loss: **0.0003066**

These figures describe the recorded model/evaluation run. Category and region match rates are metadata-consistency indicators; they are **not** supervised user-preference accuracy or proof that every recommendation is relevant.

## 6. AI Itinerary Planner

The itinerary planner independently creates regional trip alternatives using user-selected inputs, including:

- Starting city
- Region
- Destination category
- Budget level
- Number of travel days
- Maximum total budget
- Number of trip alternatives

The planner can display:
- Regional trip alternatives
- Destination lists grouped by day
- Estimated visit and travel durations
- Approximate route distance
- Estimated intercity and local transport costs
- Entrance fees, accommodation, food, and other expenses
- Daily and total cost breakdowns
- Remaining budget or estimated budget shortfall
- Regional trip cost comparison chart

### 6.1 Geographic Estimation

Travel distance is estimated from destination coordinates using straight-line geographic distance and a road-distance multiplier. Estimated travel time and transport costs are derived from illustrative assumptions.

The current planner applies approximate daily feasibility limits, including:
- Up to 10 hours of combined estimated travel and visits
- Up to 6 hours of estimated travel per day
- Up to 250 km of estimated route distance per day

Return travel to the starting city is considered in the final day's plan.

**Important limitation:** These are planning estimates, not verified road directions or live transport information. The application is not currently connected to live traffic, bus, train, ferry, or flight schedules and fares. Actual travel times, availability, and prices may differ.

## 7. Current Testing Progress

### 7.1 Destination Recommendation

Test queries have included:
- Similar destinations to Inle Lake
- Similar destinations to Bagan

Testing has covered destination resolution, exclusion of the original query destination from results, duplicate-attraction reduction, result rendering, and similarity-score display. Ranking relevance still requires further evaluation and improvement.

### 7.2 Itinerary Planner

A sample test used:
- Starting city: Yangon
- Duration: 3 days
- Maximum budget: 500,000 MMK
- Alternatives: 3

Regional alternatives have been generated for Yangon Region, Bago Region, and Mon State. The interface displays trip summaries, daily schedules, expense breakdowns, and a regional cost comparison chart.

These are application test results based on illustrative estimates, not confirmed travel quotations.

## 8. Current Limitations and Future Work

The following areas remain suitable for improvement:

1. Improve semantic relevance and consistency of destination rankings.
2. Add and report recommendation metrics such as Precision@K, Recall@K, and NDCG@K using an appropriate evaluation dataset or relevance labels.
3. Continue checking geographic coordinates and destination metadata against reliable references.
4. Improve itinerary route ordering and the realism of estimated costs and travel durations.
5. Connect reliable transport or route data if suitable sources become available.
6. Expand functional testing and document test cases and results.
7. Complete final project documentation and prepare the demonstration.

## 9. Conclusion

The current project has a working foundation consisting of a Myanmar tourism dataset, an SQLite-backed data layer, a hybrid AI destination recommendation feature, and an independent itinerary-planning feature. Users can explore similar destinations and generate illustrative regional travel plans with day-by-day schedules and estimated costs.

The application is currently a functional prototype under development. Further work is focused on recommendation relevance, data quality, itinerary-estimation quality, evaluation, and final testing.
