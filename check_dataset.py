
import pandas as pd

# Load dataset
df = pd.read_csv(
    "data/myanmar_1000_tourist_destinations_enriched.csv"
)

# Basic information
print("Dataset Shape:", df.shape)

print("\nFirst 5 Rows:")
print(df.head())

print("\nColumn Names:")
print(df.columns.tolist())

print("\nMissing Values:")
print(df.isnull().sum())

print("\nDuplicate Rows:")
print(df.duplicated().sum())

print("\nCategory Distribution:")
print(df["category"].value_counts())