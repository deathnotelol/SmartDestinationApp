
from pathlib import Path
import json
import random

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.model_selection import train_test_split

# ==========================================
# 1. CONFIGURATION
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

FEATURE_PATH = ROOT_DIR / "data/processed/destination_features.npz"
ID_PATH = ROOT_DIR / "data/processed/destination_ids.csv"

MODEL_DIR = ROOT_DIR / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PATH = MODEL_DIR / "destination_autoencoder.pth"
INFO_PATH = MODEL_DIR / "autoencoder_info.json"

LATENT_DIM = 128
HIDDEN_DIM = 512
BATCH_SIZE = 32
EPOCHS = 100
LEARNING_RATE = 0.001
RANDOM_SEED = 42

# ==========================================
# 2. REPRODUCIBILITY
# ==========================================

random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)
torch.manual_seed(RANDOM_SEED)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print("Using device:", DEVICE)

# ==========================================
# 3. LOAD DATA
# ==========================================

print("\nLoading feature matrix...")

X_sparse = sp.load_npz(FEATURE_PATH).tocsr()

destination_ids = pd.read_csv(ID_PATH)

if X_sparse.shape[0] != len(destination_ids):
    raise ValueError(
        "Feature rows and destination IDs do not match."
    )

if X_sparse.nnz == 0:
    raise ValueError("Feature matrix is empty.")

if not np.isfinite(X_sparse.data).all():
    raise ValueError("Feature matrix contains NaN or Inf.")

num_samples, input_dim = X_sparse.shape

print("Destinations:", num_samples)
print("Input features:", input_dim)

# ==========================================
# 4. TRAIN / VALIDATION SPLIT
# ==========================================

indices = np.arange(num_samples)

train_indices, val_indices = train_test_split(
    indices,
    test_size=0.2,
    random_state=RANDOM_SEED
)

print("Training samples:", len(train_indices))
print("Validation samples:", len(val_indices))

# ==========================================
# 5. DATASET
# ==========================================

class SparseBatchDataset:
    """
    Converts only the requested sparse rows
    into dense tensors.
    """

    def __init__(self, sparse_matrix, indices):
        self.matrix = sparse_matrix
        self.indices = indices

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, index):
        row_index = self.indices[index]

        row = self.matrix[row_index].toarray().astype(
            np.float32
        ).ravel()

        return torch.from_numpy(row)

train_dataset = SparseBatchDataset(
    X_sparse,
    train_indices
)

val_dataset = SparseBatchDataset(
    X_sparse,
    val_indices
)

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    shuffle=True
)

val_loader = DataLoader(
    val_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False
)

# ==========================================
# 6. AUTOENCODER MODEL
# ==========================================

class DestinationAutoencoder(nn.Module):

    def __init__(self, input_dim, hidden_dim, latent_dim):
        super().__init__()

        self.encoder = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, latent_dim)
        )

        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, input_dim)
        )

    def forward(self, x):
        embedding = self.encoder(x)
        reconstruction = self.decoder(embedding)

        return reconstruction

    def encode(self, x):
        return self.encoder(x)

model = DestinationAutoencoder(
    input_dim=input_dim,
    hidden_dim=HIDDEN_DIM,
    latent_dim=LATENT_DIM
).to(DEVICE)

criterion = nn.MSELoss()

optimizer = torch.optim.Adam(
    model.parameters(),
    lr=LEARNING_RATE
)

# ==========================================
# 7. TRAINING FUNCTION
# ==========================================

def train_one_epoch(model, loader):

    model.train()
    total_loss = 0.0

    for batch in loader:

        batch = batch.to(DEVICE)

        optimizer.zero_grad()

        output = model(batch)

        loss = criterion(output, batch)

        loss.backward()
        optimizer.step()

        total_loss += loss.item() * batch.size(0)

    return total_loss / len(loader.dataset)

# ==========================================
# 8. VALIDATION FUNCTION
# ==========================================

def validate(model, loader):

    model.eval()
    total_loss = 0.0

    with torch.no_grad():

        for batch in loader:

            batch = batch.to(DEVICE)

            output = model(batch)

            loss = criterion(output, batch)

            total_loss += loss.item() * batch.size(0)

    return total_loss / len(loader.dataset)

# ==========================================
# 9. TRAIN MODEL
# ==========================================

print("\nStarting Autoencoder Training...")

best_val_loss = float("inf")
best_state = None

for epoch in range(EPOCHS):

    train_loss = train_one_epoch(
        model,
        train_loader
    )

    val_loss = validate(
        model,
        val_loader
    )

    if val_loss < best_val_loss:
        best_val_loss = val_loss
        best_state = {
            key: value.detach().cpu().clone()
            for key, value in model.state_dict().items()
        }

    if (epoch + 1) % 10 == 0 or epoch == 0:

        print(
            f"Epoch [{epoch + 1}/{EPOCHS}] "
            f"Train Loss: {train_loss:.6f} "
            f"Val Loss: {val_loss:.6f}"
        )

# ==========================================
# 10. SAVE BEST MODEL
# ==========================================

if best_state is None:
    raise RuntimeError("Training did not produce a valid model.")

model.load_state_dict(best_state)

torch.save(
    {
        "model_state_dict": model.state_dict(),
        "input_dim": input_dim,
        "hidden_dim": HIDDEN_DIM,
        "latent_dim": LATENT_DIM
    },
    MODEL_PATH
)

info = {
    "input_features": input_dim,
    "hidden_dim": HIDDEN_DIM,
    "latent_dim": LATENT_DIM,
    "epochs": EPOCHS,
    "best_validation_loss": best_val_loss,
    "training_samples": len(train_indices),
    "validation_samples": len(val_indices),
    "random_seed": RANDOM_SEED
}

with open(INFO_PATH, "w", encoding="utf-8") as f:
    json.dump(info, f, indent=4)

print("\nTraining completed successfully!")
print("Best validation loss:", best_val_loss)
print("Model saved to:", MODEL_PATH)
print("Model information saved to:", INFO_PATH)