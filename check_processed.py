
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy import sparse

# File paths
data_dir = Path("data/processed")

feature_path = data_dir / "destination_features.npz"
id_path = data_dir / "destination_ids.csv"
metadata_path = data_dir / "preprocessing_metadata.json"

# 1. Load feature matrix
X = sparse.load_npz(feature_path)

# 2. Load destination IDs
ids = pd.read_csv(id_path)

# 3. Load preprocessing metadata
with open(metadata_path, "r", encoding="utf-8") as f:
    metadata = json.load(f)

print("===== PROCESSED DATA CHECK =====")

print("\nFeature Matrix Shape:", X.shape)
print("Number of Destinations:", X.shape[0])
print("Number of Features:", X.shape[1])

print("\nMatrix Type:", type(X))
print("Data Type:", X.dtype)

print("\nNon-zero Values:", X.nnz)
print("Sparsity:", round(1 - X.nnz / (X.shape[0] * X.shape[1]), 4))

# 4. Check invalid values
print("\nNaN Values:", np.isnan(X.data).sum())
print("Infinite Values:", np.isinf(X.data).sum())

# 5. Check destination IDs
print("\nID File Shape:", ids.shape)
print("Duplicate IDs:", ids.duplicated().sum())

# 6. Display metadata
print("\n===== METADATA =====")
print(json.dumps(metadata, indent=2, ensure_ascii=False))

print("\n===== CHECK COMPLETED =====")