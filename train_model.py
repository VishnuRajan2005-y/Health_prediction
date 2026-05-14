from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
from sklearn.calibration import CalibratedClassifierCV
import pandas as pd
import numpy as np
import pickle

# Define mapping dictionaries (consistent across training and prediction)
gender_map = {
    "Male": 1,
    "Female": 0
}
activity_map = {
    "Low": 0,
    "Moderate": 1,
    "High": 2
}
smoking_map = {
    "Current": 2,
    "Former": 1,
    "Never": 0
}
alcohol_map = {
    "Regular": 2,
    "Occasional": 1,
    "Never": 0,
    "None": 0  # Dataset uses "None" for no alcohol
}

# DIABETES MODEL
print("Training Diabetes Model...")
needed_col = [
    "Gender",
    "Age",
    "Physical Activity",
    "Glucose",
    "Blood Pressure",
    "BMI",
    "Smoking Status",
    "Alcohol Intake",
    "Outcome"
]

df = pd.read_csv("Diabetes Dataset.csv")

# Select only needed columns
df = df[needed_col]

# Apply consistent mappings (no double-encoding)
df["Gender"] = df["Gender"].map(gender_map)
df["Physical Activity"] = df["Physical Activity"].map(activity_map)
df["Smoking Status"] = df["Smoking Status"].map(smoking_map)
df["Alcohol Intake"] = df["Alcohol Intake"].map(alcohol_map)

# Encode Outcome: 0=Non-diabetic, 1=Diabetic (explicit to avoid label-order confusion)
df["Outcome"] = df["Outcome"].map({"Non-diabetic": 0, "Diabetic": 1})

# Drop any rows with NaN from unmapped values
df = df.dropna()

# Features & Target
X = df.drop("Outcome", axis=1)
y = df["Outcome"]

# Split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Heavily favor non-diabetic class (0) - dataset is 84% diabetic, model predicts diabetic by default.
# Higher weight for non-diabetic reduces false positives for healthy people.
class_weight = {0: 5.0, 1: 1.0}  # 0=Non-diabetic, 1=Diabetic

rf_model = RandomForestClassifier(random_state=42, class_weight=class_weight, n_estimators=200, max_depth=12)
rf_model.fit(X_train, y_train)

# Calibrate probabilities
model = CalibratedClassifierCV(rf_model, method='isotonic', cv=5)
model.fit(X_train, y_train)

# Save model
pickle.dump(model, open("health_model.pkl", "wb"))

print("Diabetes Model trained & saved successfully")

# HEART DISEASE MODEL
print("Training Heart Disease Model...")
data_set = pd.read_csv("heart_2020_cleaned.csv")

needed_col = [
    "HeartDisease",
    "BMI",
    "Smoking",
    "AlcoholDrinking",
    "PhysicalHealth",
    "Sex",
    "AgeCategory",
    "PhysicalActivity"
]

data_set = data_set[needed_col]

# Apply consistent mappings - heart dataset uses Yes/No for PhysicalActivity
data_set["Smoking"] = data_set["Smoking"].map({"Yes": 1, "No": 0})
data_set["AlcoholDrinking"] = data_set["AlcoholDrinking"].map({"Yes": 1, "No": 0})
data_set["Sex"] = data_set["Sex"].map(gender_map)
data_set["PhysicalActivity"] = data_set["PhysicalActivity"].map({"Yes": 1, "No": 0})
data_set["HeartDisease"] = data_set["HeartDisease"].map({"Yes": 1, "No": 0})

# Encode AgeCategory (categorical ranges) to numeric labels
age_encoder = LabelEncoder()
data_set["AgeCategory"] = age_encoder.fit_transform(data_set["AgeCategory"])

# Features & Target
X = data_set.drop("HeartDisease", axis=1)
y = data_set["HeartDisease"]

# Split and train
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# Lighter model (no calibration) - avoids MemoryError when loading
rf_model2 = RandomForestClassifier(random_state=42, class_weight='balanced', n_estimators=100, max_depth=10)
rf_model2.fit(X_train, y_train)

# Save model (plain RF - much smaller than CalibratedClassifierCV)
pickle.dump(rf_model2, open("heart_model.pkl", "wb"))

print("Heart Disease Model trained & saved successfully")


