import pickle
import numpy as np
from sklearn.preprocessing import LabelEncoder

# Load models
model = pickle.load(open("health_model.pkl", "rb"))
try:
    heart_model = pickle.load(open("heart_model.pkl", "rb"))
except Exception:
    heart_model = None

# Must match train_model.py: Male=1, Female=0
gender_map = {"Male": 1, "Female": 0}

# Maps (consistent with training)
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
    "Never": 0
}

# Test input: Healthy person
print("=" * 60)
print("TEST INPUT (Healthy Person)")
print("=" * 60)
print("Age: 25")
print("Gender: Male")
print("BMI: 22.5 (Normal)")
print("Blood Pressure: 120 (Normal)")
print("Glucose: 90 (Normal)")
print("Physical Activity: Moderate")
print("Smoking: Never")
print("Alcohol: Never")
print()

# Convert to model format
raw_gender = "Male"
age = 25.0
raw_activity = "Moderate"
glucose = 90.0
bp = 120.0
bmi = 22.5
raw_smoking = "Never"
raw_alcohol = "Never"

# Encode
gender = gender_map.get(raw_gender, 0)
activity = activity_map.get(raw_activity, 0)
smoking = smoking_map.get(raw_smoking, 0)
alcohol = alcohol_map.get(raw_alcohol, 0)

# Diabetes prediction
data = np.array([[gender, age, activity, glucose, bp, bmi, smoking, alcohol]])
print(f"Encoded features: {data}")
print()

try:
    diabetes_proba = model.predict_proba(data)[0]
    print("=" * 60)
    print("DIABETES PREDICTION")
    print("=" * 60)
    print(f"Probability (Low Risk):  {diabetes_proba[0]*100:.2f}%")
    print(f"Probability (High Risk): {diabetes_proba[1]*100:.2f}%")
    diabetes_risk_pct = diabetes_proba[1]*100
    diabetes_risk = f"{diabetes_risk_pct:.1f}%"
    result = "High Risk of Diabetes" if diabetes_proba[1] >= 0.5 else "Low Risk of Diabetes"
    print(f"Result: {result}")
    print()
except Exception as e:
    print(f"Error: {e}")
    diabetes_risk_pct = None

# Heart disease prediction
if heart_model is not None:
    print("=" * 60)
    print("HEART DISEASE PREDICTION")
    print("=" * 60)
    
    heart_smoking = 1 if smoking > 0 else 0
    heart_alcohol = 1 if alcohol != 0 else 0
    physical_health = 0.0
    
    # Age category mapping
    def age_to_category(a):
        a = int(a)
        if a < 25:
            return "18-24"
        if a < 30:
            return "25-29"
        if a < 35:
            return "30-34"
        if a < 40:
            return "35-39"
        if a < 45:
            return "40-44"
        if a < 50:
            return "45-49"
        if a < 55:
            return "50-54"
        if a < 60:
            return "55-59"
        if a < 65:
            return "60-64"
        if a < 70:
            return "65-69"
        if a < 75:
            return "70-74"
        if a < 80:
            return "75-79"
        return "80 or older"
    
    age_cat = age_to_category(age)
    print(f"Age Category: {age_cat}")
    
    age_categories = [
        "18-24","25-29","30-34","35-39","40-44","45-49",
        "50-54","55-59","60-64","65-69","70-74","75-79","80 or older"
    ]
    age_encoder = LabelEncoder()
    age_encoder.fit(age_categories)
    age_cat_encoded = age_encoder.transform([age_cat])[0]
    
    sex = gender
    
    heart_input = np.array([[bmi, heart_smoking, heart_alcohol, physical_health, sex, age_cat_encoded, activity]])
    print(f"Heart model input: {heart_input}")
    
    try:
        heart_proba = heart_model.predict_proba(heart_input)[0]
        print(f"Probability (No Heart Disease): {heart_proba[0]*100:.2f}%")
        print(f"Probability (Heart Disease):    {heart_proba[1]*100:.2f}%")
        heart_risk_pct = heart_proba[1]*100
        heart_risk = f"{heart_risk_pct:.1f}%"
        print(f"Heart Risk: {heart_risk}")
        print()
        
        # Overall risk
        if diabetes_risk_pct is not None:
            overall = (diabetes_proba[1] + heart_proba[1]) / 2
            overall_risk = f"{overall*100:.1f}%"
            print("=" * 60)
            print("OVERALL RISK (Average)")
            print("=" * 60)
            print(f"Overall Risk: {overall_risk}")
    except Exception as e:
        print(f"Error: {e}")

print()
print("=" * 60)
print("EXPECTED: LOW RISK (Healthy Person)")
print("=" * 60)
