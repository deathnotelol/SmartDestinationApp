
from pathlib import Path
import argparse

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch
import torch.nn as nn
import torch.nn.functional as F

from sklearn.metrics.pairwise import cosine_similarity

# ==========================================
# 1. CONFIGURATION
# ==========================================

ROOT_DIR = Path(__file__).resolve().parent.parent

FEATURE_PATH = ROOT_DIR / "data/processed/destination_features.npz"
ID_PATH = ROOT_DIR / "data/processed/destination_ids.csv"

MODEL_PATH = ROOT_DIR / "models/destination_autoencoder.pth"

OUTPUT_PATH = ROOT_DIR / "data/processed/destination_embeddings.npy"
ENCODER_WEIGHTS_PATH = ROOT_DIR / "models/destination_encoder_weights.npz"

BATCH_SIZE = 32

DEVICE = torch.device(
    "cuda" if torch.cuda.is_available() else "cpu"
)

# ==========================================
# 2. MODEL ARCHITECTURE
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
        return self.decoder(embedding)

    def encode(self, x):
        return self.encoder(x)

# ==========================================
# 3. LOAD TRAINED MODEL
# ==========================================

print("Loading trained model...")

try:
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True
    )
except TypeError:
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE
    )

input_dim = checkpoint["input_dim"]
hidden_dim = checkpoint["hidden_dim"]
latent_dim = checkpoint["latent_dim"]

model = DestinationAutoencoder(
    input_dim,
    hidden_dim,
    latent_dim
).to(DEVICE)

model.load_state_dict(checkpoint["model_state_dict"])

model.eval()

# Export the trained encoder's two Linear layers for lightweight NumPy
# inference in the API. This is mathematically equivalent to model.encode()
# and avoids requiring the large PyTorch runtime in the production web service.
np.savez_compressed(
    ENCODER_WEIGHTS_PATH,
    encoder_0_weight=model.encoder[0].weight.detach().cpu().numpy().astype(np.float32),
    encoder_0_bias=model.encoder[0].bias.detach().cpu().numpy().astype(np.float32),
    encoder_2_weight=model.encoder[2].weight.detach().cpu().numpy().astype(np.float32),
    encoder_2_bias=model.encoder[2].bias.detach().cpu().numpy().astype(np.float32),
)

print("Model loaded successfully.")
print("Exported NumPy encoder weights:", ENCODER_WEIGHTS_PATH)
print("Embedding dimensions:", latent_dim)

# ==========================================
# 4. LOAD DESTINATION DATA
# ==========================================

print("\nLoading destination features...")

X = sp.load_npz(FEATURE_PATH).tocsr()

destinations = pd.read_csv(ID_PATH)

if X.shape[0] != len(destinations):
    raise ValueError("Feature and destination count mismatch.")

if X.shape[1] != input_dim:
    raise ValueError("Feature dimension does not match model.")

print("Total destinations:", len(destinations))

# ==========================================
# 5. GENERATE EMBEDDINGS
# ==========================================

print("\nGenerating destination embeddings...")

all_embeddings = []

with torch.no_grad():

    for start in range(0, X.shape[0], BATCH_SIZE):

        end = min(start + BATCH_SIZE, X.shape[0])

        batch = X[start:end].toarray().astype(np.float32)

        batch_tensor = torch.from_numpy(batch).to(DEVICE)

        embeddings = model.encode(batch_tensor)

        # Normalize embeddings for cosine similarity
        embeddings = F.normalize(embeddings, p=2, dim=1)

        all_embeddings.append(
            embeddings.cpu().numpy()
        )

embedding_matrix = np.vstack(all_embeddings)

np.save(OUTPUT_PATH, embedding_matrix)

print("Embedding generation completed.")
print("Embedding shape:", embedding_matrix.shape)
print("Saved to:", OUTPUT_PATH)

# ==========================================
# 6. FIND SIMILAR DESTINATIONS
# ==========================================

def recommend_similar(destination_name, top_k=5):

    matches = destinations[
        destinations["destination_name"].str.lower()
        == destination_name.lower()
    ]

    if matches.empty:
        print(f"\nDestination not found: {destination_name}")
        print("Please check the destination name.")
        return

    index = matches.index[0]

    query_vector = embedding_matrix[index].reshape(1, -1)

    scores = cosine_similarity(
        query_vector,
        embedding_matrix
    )[0]

    # Exclude the destination itself
    scores[index] = -1

    top_indices = np.argsort(scores)[::-1][:top_k]

    results = destinations.iloc[top_indices][
        ["destination_id", "destination_name"]
    ].copy()

    results["similarity_score"] = scores[top_indices]

    print(f"\nSimilar destinations to: {destination_name}")
    print(results.to_string(index=False))

# ==========================================
# 7. MAIN
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--destination",
        type=str,
        default="Shwedagon Pagoda",
        help="Destination name to find similar places"
    )

    parser.add_argument(
        "--top_k",
        type=int,
        default=5
    )

    args = parser.parse_args()

    recommend_similar(
        args.destination,
        args.top_k
    )