
"""
Evaluate Autoencoder Destination Embeddings.

Checks:
- Embedding matrix integrity
- NaN / Infinite values
- Cosine similarity
- Top-K similar destinations
- Category and region consistency
- Overall recommendation statistics
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

# ==========================================
# 1. Project Paths
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_PATH = ROOT_DIR / "data" / "myanmar_1000_tourist_destinations_enriched.csv"

EMBEDDING_PATH = (
    ROOT_DIR / "data" / "processed" / "destination_embeddings.npy"
)

ID_PATH = ROOT_DIR / "data" / "processed" / "destination_ids.csv"

REPORT_DIR = ROOT_DIR / "data" / "processed" / "evaluation"

# ==========================================
# 2. Load Data
# ==========================================

def load_data():

    print("\nLoading destination data...")

    required_files = [
        DATA_PATH,
        EMBEDDING_PATH,
        ID_PATH,
    ]

    for file_path in required_files:
        if not file_path.exists():
            raise FileNotFoundError(
                f"Required file not found: {file_path}"
            )

    destinations = pd.read_csv(DATA_PATH)

    embeddings = np.load(EMBEDDING_PATH)

    destination_ids = pd.read_csv(ID_PATH)

    if len(destinations) != len(embeddings):
        raise ValueError(
            "Destination count does not match embedding count."
        )

    if len(destination_ids) != len(embeddings):
        raise ValueError(
            "Destination ID count does not match embedding count."
        )

    # Confirm row order is identical.
    if not (
        destinations["destination_id"].astype(str).reset_index(drop=True)
        == destination_ids["destination_id"].astype(str).reset_index(drop=True)
    ).all():

        raise ValueError(
            "Destination row order mismatch between CSV and ID file."
        )

    return destinations, embeddings, destination_ids

# ==========================================
# 3. Validate Embeddings
# ==========================================

def validate_embeddings(embeddings):

    print("\n" + "=" * 55)
    print("EMBEDDING VALIDATION")
    print("=" * 55)

    print("Embedding shape:", embeddings.shape)
    print("Data type:", embeddings.dtype)

    nan_count = int(np.isnan(embeddings).sum())
    inf_count = int(np.isinf(embeddings).sum())

    print("NaN values:", nan_count)
    print("Infinite values:", inf_count)

    print(
        "Minimum value:",
        float(np.min(embeddings))
    )

    print(
        "Maximum value:",
        float(np.max(embeddings))
    )

    print(
        "Mean value:",
        float(np.mean(embeddings))
    )

    print(
        "Standard deviation:",
        float(np.std(embeddings))
    )

    if nan_count > 0 or inf_count > 0:
        raise ValueError(
            "Invalid embeddings detected. "
            "NaN or Infinite values found."
        )

    if embeddings.ndim != 2:
        raise ValueError(
            "Embedding matrix must be 2-dimensional."
        )

    print("\nEmbedding validation passed.")

# ==========================================
# 4. Calculate Similarity Matrix
# ==========================================

def calculate_similarity(embeddings):

    print("\nCalculating cosine similarity...")

    similarity_matrix = cosine_similarity(embeddings)

    print("Similarity matrix shape:", similarity_matrix.shape)

    return similarity_matrix

# ==========================================
# 5. Recommendation Evaluation
# ==========================================

def evaluate_recommendations(
    destinations,
    similarity_matrix,
    top_k=5
):

    print("\n" + "=" * 55)
    print("RECOMMENDATION EVALUATION")
    print("=" * 55)

    total_destinations = len(destinations)

    records = []

    category_matches = []
    region_matches = []

    for index in range(total_destinations):

        scores = similarity_matrix[index].copy()

        # Exclude the destination itself.
        scores[index] = -1

        top_indices = np.argsort(scores)[::-1][:top_k]

        source = destinations.iloc[index]

        for rank, recommended_index in enumerate(
            top_indices,
            start=1
        ):

            recommended = destinations.iloc[recommended_index]

            category_match = (
                str(source.get("category", "")).strip().lower()
                ==
                str(recommended.get("category", "")).strip().lower()
            )

            region_match = (
                str(source.get("state_region", "")).strip().lower()
                ==
                str(recommended.get("state_region", "")).strip().lower()
            )

            category_matches.append(category_match)
            region_matches.append(region_match)

            records.append({

                "source_destination_id":
                    source["destination_id"],

                "source_destination":
                    source["destination_name"],

                "recommended_destination_id":
                    recommended["destination_id"],

                "recommended_destination":
                    recommended["destination_name"],

                "rank":
                    rank,

                "similarity_score":
                    round(
                        float(
                            similarity_matrix[
                                index,
                                recommended_index
                            ]
                        ),
                        6
                    ),

                "same_category":
                    category_match,

                "same_region":
                    region_match,

            })

    results = pd.DataFrame(records)

    category_match_rate = (
        float(np.mean(category_matches)) * 100
        if category_matches else 0.0
    )

    region_match_rate = (
        float(np.mean(region_matches)) * 100
        if region_matches else 0.0
    )

    print("Total destinations:", total_destinations)

    print("Recommendations per destination:", top_k)

    print(
        f"Category match rate: {category_match_rate:.2f}%"
    )

    print(
        f"Region match rate: {region_match_rate:.2f}%"
    )

    return results, category_match_rate, region_match_rate

# ==========================================
# 6. Display Example Recommendations
# ==========================================

def show_example(
    destinations,
    similarity_matrix,
    destination_name,
    top_k=5
):

    print("\n" + "=" * 55)
    print("EXAMPLE RECOMMENDATIONS")
    print("=" * 55)

    matches = destinations[
        destinations["destination_name"].astype(str).str.casefold()
        ==
        destination_name.casefold()
    ]

    if matches.empty:

        print(
            f"Destination not found: {destination_name}"
        )

        return

    index = matches.index[0]

    scores = similarity_matrix[index].copy()

    scores[index] = -1

    top_indices = np.argsort(scores)[::-1][:top_k]

    print(
        f"\nSimilar destinations to: {destination_name}\n"
    )

    for rank, recommended_index in enumerate(
        top_indices,
        start=1
    ):

        destination = destinations.iloc[recommended_index]

        score = similarity_matrix[
            index,
            recommended_index
        ]

        print(
            f"{rank}. {destination['destination_name']} "
            f"({score:.4f})"
        )

# ==========================================
# 7. Save Evaluation Report
# ==========================================

def save_report(
    embeddings,
    results,
    category_match_rate,
    region_match_rate
):

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    recommendations_path = (
        REPORT_DIR / "recommendation_results.csv"
    )

    summary_path = (
        REPORT_DIR / "evaluation_summary.json"
    )

    results.to_csv(
        recommendations_path,
        index=False
    )

    summary = {

        "total_destinations":
            int(embeddings.shape[0]),

        "embedding_dimensions":
            int(embeddings.shape[1]),

        "total_embedding_values":
            int(embeddings.size),

        "nan_values":
            int(np.isnan(embeddings).sum()),

        "infinite_values":
            int(np.isinf(embeddings).sum()),

        "top_k":
            int(results["rank"].max()),

        "average_similarity":
            float(results["similarity_score"].mean()),

        "category_match_rate_percent":
            round(category_match_rate, 2),

        "region_match_rate_percent":
            round(region_match_rate, 2),

        "recommendation_count":
            int(len(results)),

        "evaluation_note":
            "Similarity and metadata consistency checks only. "
            "These metrics do not establish personalized "
            "recommendation quality."

    }

    with open(
        summary_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n" + "=" * 55)
    print("EVALUATION REPORT SAVED")
    print("=" * 55)

    print("Recommendation CSV:", recommendations_path)

    print("Summary JSON:", summary_path)

    print("\nEvaluation Summary:")

    for key, value in summary.items():

        print(f"{key}: {value}")

# ==========================================
# 8. Main
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="Evaluate destination embeddings."
    )

    parser.add_argument(
        "--destination",
        type=str,
        default="Shwedagon Pagoda",
        help="Destination name for example recommendations."
    )

    parser.add_argument(
        "--top_k",
        type=int,
        default=5,
        help="Number of recommendations per destination."
    )

    args = parser.parse_args()

    if args.top_k < 1:
        parser.error("--top_k must be at least 1")

    print("=" * 55)
    print("SMART DESTINATION - MODEL EVALUATION")
    print("=" * 55)

    destinations, embeddings, destination_ids = load_data()

    validate_embeddings(embeddings)

    similarity_matrix = calculate_similarity(embeddings)

    results, category_rate, region_rate = (
        evaluate_recommendations(
            destinations,
            similarity_matrix,
            top_k=args.top_k
        )
    )

    show_example(
        destinations,
        similarity_matrix,
        args.destination,
        top_k=args.top_k
    )

    save_report(
        embeddings,
        results,
        category_rate,
        region_rate
    )

    print("\nEvaluation completed successfully!")

if __name__ == "__main__":
    main()