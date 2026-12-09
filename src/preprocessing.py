"""
Preprocessing utilities for SmartDestinationApp.

Place this file at: src/preprocessing.py
Expected dataset: data/myanmar_1000_tourist_destinations_enriched.csv

This module creates model-ready sparse features from destination metadata.
It deliberately excludes user_preference_label and visited_label because
those columns currently contain no labels.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Union

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


# src/preprocessing.py -> project root is the parent of src/
PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DATA_PATH = (
    PROJECT_ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models"

# Numeric values that can be meaningfully scaled.
NUMERIC_COLUMNS = [
    "recommended_duration_hours",
    "latitude",
    "longitude",
    "user_rating",
    "review_count",
    "prominence_rank",
    "prominence_score",
]

# Low-cardinality / structured text fields suitable for one-hot encoding.
CATEGORICAL_COLUMNS = [
    "state_region",
    "category",
    "attraction_type",
    "popularity_level",
    "budget_level",
    "recommended_duration",
    "landscape_type",
    "best_season",
    "indoor_outdoor",
    "family_friendly_estimate",
    "mobility_accessibility",
    "entrance_fee_status",
    "current_access_status",
    "safety_status",
    "prominence_tier",
    "prominence_scope",
]

# Free-text fields are combined and processed with TF-IDF.
TEXT_COLUMNS = [
    "destination_name",
    "description",
    "ideal_months",
    "travel_style_tags",
    "activity_tags",
    "transport_options",
    "accommodation_nearby",
    "food_options_nearby",
    "photo_opportunities",
    "nearby_destination_group",
    "experience_profile",
    "activity_details",
    "visitor_fit",
    "planning_guidance",
    "recommendation_text",
]

# These fields must never be used as model inputs.
EXCLUDED_COLUMNS = [
    "destination_id",
    "user_preference_label",
    "visited_label",
    "data_confidence",
    "source_note",
    "last_verified_date",
    "source_group",
]


def load_dataset(
    csv_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Load the destination CSV and validate its basic structure."""
    path = Path(csv_path) if csv_path else DEFAULT_DATA_PATH

    if not path.is_absolute():
        path = PROJECT_ROOT / path

    if not path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {path}\n"
            "Place the CSV inside the project's data/ folder."
        )

    # utf-8-sig supports CSV files saved by Excel with a BOM.
    df = pd.read_csv(path, encoding="utf-8-sig")

    if df.empty:
        raise ValueError("The destination dataset is empty.")

    if "destination_name" not in df.columns:
        raise ValueError(
            "Required column 'destination_name' was not found in the CSV."
        )

    return df


def _build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """
    Prepare columns required by the feature transformer.

    Missing optional feature columns are added as empty values. Target labels
    and source metadata are intentionally not included.
    """
    data = df.copy()

    required_feature_columns = (
        NUMERIC_COLUMNS + CATEGORICAL_COLUMNS + TEXT_COLUMNS
    )

    for column in required_feature_columns:
        if column not in data.columns:
            data[column] = np.nan if column in NUMERIC_COLUMNS else ""

    # Convert numeric columns safely; invalid strings become NaN and are
    # handled by the numeric imputer.
    for column in NUMERIC_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")

    # Normalize missing categorical values.
    for column in CATEGORICAL_COLUMNS:
        data[column] = (
            data[column]
            .fillna("Unknown")
            .astype(str)
            .str.strip()
            .replace("", "Unknown")
        )

    # Combine multiple descriptive fields into one TF-IDF input.
    text_data = data[TEXT_COLUMNS].fillna("").astype(str)
    data["_combined_text"] = text_data.agg(" ".join, axis=1)
    data["_combined_text"] = (
        data["_combined_text"]
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    # Do not pass labels, IDs, dates, or source notes to the model.
    model_columns = (
        NUMERIC_COLUMNS + CATEGORICAL_COLUMNS + ["_combined_text"]
    )
    return data[model_columns]


def build_preprocessor() -> ColumnTransformer:
    """Create the reusable numeric + categorical + text transformer."""
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )

    text_pipeline = TfidfVectorizer(
        max_features=3000,
        ngram_range=(1, 2),
        min_df=1,
        strip_accents="unicode",
        sublinear_tf=True,
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("numeric", numeric_pipeline, NUMERIC_COLUMNS),
            ("categorical", categorical_pipeline, CATEGORICAL_COLUMNS),
            ("text", text_pipeline, "_combined_text"),
        ],
        remainder="drop",
    )

    return preprocessor


def preprocess_dataset(
    csv_path: Optional[Union[str, Path]] = None,
    output_dir: Optional[Union[str, Path]] = None,
    model_dir: Optional[Union[str, Path]] = None,
):
    """
    Fit preprocessing on the supplied destination catalogue and save:

      data/processed/destination_features.npz
      data/processed/destination_ids.csv
      models/destination_preprocessor.joblib
      models/feature_names.json

    Returns:
      X: scipy sparse matrix
      destination_ids: pandas Series (or generated row IDs if absent)
      feature_names: list[str]
    """
    df = load_dataset(csv_path)
    feature_frame = _build_feature_frame(df)

    output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    artifact_path = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR

    if not output_path.is_absolute():
        output_path = PROJECT_ROOT / output_path
    if not artifact_path.is_absolute():
        artifact_path = PROJECT_ROOT / artifact_path

    output_path.mkdir(parents=True, exist_ok=True)
    artifact_path.mkdir(parents=True, exist_ok=True)

    preprocessor = build_preprocessor()
    X = preprocessor.fit_transform(feature_frame)

    # Store as CSR sparse matrix to reduce disk and memory usage.
    if not sparse.issparse(X):
        X = sparse.csr_matrix(X)
    else:
        X = X.tocsr()

    feature_names = preprocessor.get_feature_names_out().tolist()

    destination_ids = (
        df["destination_id"].astype(str)
        if "destination_id" in df.columns
        else pd.Series(
            [f"row_{i}" for i in range(len(df))],
            name="destination_id",
        )
    )

    sparse.save_npz(output_path / "destination_features.npz", X)
    pd.DataFrame(
        {
            "destination_id": destination_ids,
            "destination_name": (
                df["destination_name"].astype(str)
                if "destination_name" in df.columns
                else ""
            ),
        }
    ).to_csv(
        output_path / "destination_ids.csv",
        index=False,
        encoding="utf-8-sig",
    )

    joblib.dump(
        preprocessor,
        artifact_path / "destination_preprocessor.joblib",
    )

    with open(
        artifact_path / "feature_names.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(feature_names, file, ensure_ascii=False, indent=2)

    metadata = {
        "rows": int(X.shape[0]),
        "features": int(X.shape[1]),
        "numeric_columns": NUMERIC_COLUMNS,
        "categorical_columns": CATEGORICAL_COLUMNS,
        "text_columns": TEXT_COLUMNS,
        "excluded_columns": EXCLUDED_COLUMNS,
        "target_labels_available": False,
    }

    with open(
        output_path / "preprocessing_metadata.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metadata, file, ensure_ascii=False, indent=2)

    print("Preprocessing completed successfully.")
    print(f"Rows: {X.shape[0]}")
    print(f"Features: {X.shape[1]}")
    print(f"Saved processed data to: {output_path}")
    print(f"Saved preprocessor to: {artifact_path}")

    return X, destination_ids, feature_names


def load_saved_preprocessor(
    model_dir: Optional[Union[str, Path]] = None,
):
    """Load a preprocessor previously saved by preprocess_dataset()."""
    artifact_path = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    if not artifact_path.is_absolute():
        artifact_path = PROJECT_ROOT / artifact_path

    preprocessor_file = artifact_path / "destination_preprocessor.joblib"
    if not preprocessor_file.exists():
        raise FileNotFoundError(
            f"Saved preprocessor not found: {preprocessor_file}"
        )

    return joblib.load(preprocessor_file)


def transform_new_destinations(
    new_df: pd.DataFrame,
    preprocessor=None,
    model_dir: Optional[Union[str, Path]] = None,
):
    """
    Transform new destination rows using the already-fitted preprocessor.
    Do not fit a new preprocessor for inference.
    """
    if preprocessor is None:
        preprocessor = load_saved_preprocessor(model_dir)

    feature_frame = _build_feature_frame(new_df)
    X_new = preprocessor.transform(feature_frame)

    if not sparse.issparse(X_new):
        X_new = sparse.csr_matrix(X_new)

    return X_new.tocsr()


if __name__ == "__main__":
    preprocess_dataset()
