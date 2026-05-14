import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix
import pickle

# Check dataset class distribution
df = pd.read_csv("Diabetes Dataset.csv")
print("=" * 60)
print("DATASET CLASS DISTRIBUTION")
print("=" * 60)
print(df["Outcome"].value_counts())
print("\nPercentage:")
print(df["Outcome"].value_counts(normalize=True) * 100)

# Check model predictions on test data
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

needed_col = ["Gender", "Age", "Physical Activity", "Glucose", "Blood Pressure", "BMI", "Smoking Status", "Alcohol Intake", "Outcome"]
df = df[needed_col]

gender_map = {"Male": 1, "Female": 0}
activity_map = {"Low": 0, "Moderate": 1, "High": 2}
smoking_map = {"Current": 2, "Former": 1, "Never": 0}
alcohol_map = {"Regular": 2, "Occasional": 1, "Never": 0}

df["Gender"] = df["Gender"].map(gender_map)
df["Physical Activity"] = df["Physical Activity"].map(activity_map)
df["Smoking Status"] = df["Smoking Status"].map(smoking_map)
df["Alcohol Intake"] = df["Alcohol Intake"].map(alcohol_map)

outcome_encoder = LabelEncoder()
df["Outcome"] = outcome_encoder.fit_transform(df["Outcome"])

X = df.drop("Outcome", axis=1)
y = df["Outcome"]

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# Load model
model = pickle.load(open("health_model.pkl", "rb"))

# Check predictions
y_pred = model.predict(X_test)
y_proba = model.predict_proba(X_test)

print("\n" + "=" * 60)
print("MODEL PERFORMANCE")
print("=" * 60)
print("\nClassification Report:")
print(classification_report(y_test, y_pred, target_names=["Non-Diabetic", "Diabetic"]))

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, y_pred))

print("\n" + "=" * 60)
print("PROBABILITY DISTRIBUTION (Test Set)")
print("=" * 60)
print(f"Mean probability for class 1 (Diabetic): {y_proba[:, 1].mean():.3f}")
print(f"Min probability: {y_proba[:, 1].min():.3f}")
print(f"Max probability: {y_proba[:, 1].max():.3f}")
print(f"Median probability: {pd.Series(y_proba[:, 1]).median():.3f}")

# Test with "healthy" values
import numpy as np
print("\n" + "=" * 60)
print("PREDICTION FOR HEALTHY PERSON")
print("=" * 60)
healthy_data = np.array([[0, 30, 1, 100, 120, 22, 0, 0]])  # Female, 30, Moderate activity, Glucose 100, BP 120, BMI 22, Never smoked, Never drink
proba = model.predict_proba(healthy_data)[0]
print(f"Healthy profile: Female, 30y, Moderate activity, Glucose 100, BP 120, BMI 22")
print(f"Non-Diabetic probability: {proba[0]*100:.1f}%")
print(f"Diabetic probability: {proba[1]*100:.1f}%")
