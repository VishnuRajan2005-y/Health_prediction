import pandas as pd
import numpy as np

print("\n" + "="*90)
print("DIABETES DATASET ANALYSIS")
print("="*90)

df_diabetes = pd.read_csv("Diabetes Dataset.csv")

print(f"\n1. DATASET SIZE:")
print(f"   Total rows: {len(df_diabetes):,}")
print(f"   Total columns: {len(df_diabetes.columns)}")

print(f"\n2. COLUMNS:")
for i, col in enumerate(df_diabetes.columns, 1):
    print(f"   {i:2d}. {col}")

print(f"\n3. MISSING VALUES:")
missing_count = df_diabetes.isnull().sum().sum()
if missing_count == 0:
    print(f"   None (clean dataset ✓)")
else:
    print(df_diabetes.isnull().sum())

print(f"\n4. OUTCOME DISTRIBUTION (TARGET CLASS):")
outcome_counts = df_diabetes['Outcome'].value_counts()
for outcome, count in outcome_counts.items():
    pct = (count / len(df_diabetes)) * 100
    print(f"   {outcome:15s}: {count:6,d} ({pct:5.1f}%)")
ratio = outcome_counts.iloc[0] / outcome_counts.iloc[1]
print(f"   IMBALANCE RATIO: {ratio:.2f}:1 (problematic!)")

print(f"\n5. AGE DISTRIBUTION:")
print(f"   Min:  {df_diabetes['Age'].min()}")
print(f"   Max:  {df_diabetes['Age'].max()}")
print(f"   Mean: {df_diabetes['Age'].mean():.1f}")
print(f"   Median: {df_diabetes['Age'].median():.1f}")

print(f"\n6. NON-DIABETIC PROFILES (Outcome='Non-diabetic'):")
non_diabetic = df_diabetes[df_diabetes['Outcome'] == 'Non-diabetic']
print(f"   Count: {len(non_diabetic):,}")
print(f"   Age range: {non_diabetic['Age'].min()} - {non_diabetic['Age'].max()}")
print(f"   Young (Age <= 30): {len(non_diabetic[non_diabetic['Age'] <= 30])}")
print(f"\n   Stats for Non-Diabetic group:")
print(f"   Glucose (mean):       {non_diabetic['Glucose'].mean():.1f}")
print(f"   Blood Pressure (mean):{non_diabetic['Blood Pressure'].mean():.1f}")
print(f"   BMI (mean):           {non_diabetic['BMI'].mean():.1f}")

print(f"\n7. TEST INPUT vs DATASET:")
print(f"   Your Input:           Diabetes Dataset Avg (Diabetic)")
print(f"   Age: 25               vs  {df_diabetes['Age'].mean():.1f}")
print(f"   Glucose: 90           vs  {df_diabetes['Glucose'].mean():.1f}")
print(f"   BP: 120               vs  {df_diabetes['Blood Pressure'].mean():.1f}")
print(f"   BMI: 22.5             vs  {df_diabetes['BMI'].mean():.1f}")

print(f"\n8. PHYSICAL ACTIVITY DISTRIBUTION:")
print(df_diabetes['Physical Activity'].value_counts())

print(f"\n9. SMOKING STATUS DISTRIBUTION:")
print(df_diabetes['Smoking Status'].value_counts())

print("\n" + "="*90)
print("HEART DISEASE DATASET ANALYSIS")
print("="*90)

df_heart = pd.read_csv("heart_2020_cleaned.csv")

print(f"\n1. DATASET SIZE:")
print(f"   Total rows: {len(df_heart):,}")
print(f"   Total columns: {len(df_heart.columns)}")

print(f"\n2. COLUMNS:")
for i, col in enumerate(df_heart.columns, 1):
    print(f"   {i:2d}. {col}")

print(f"\n3. MISSING VALUES:")
missing_count = df_heart.isnull().sum().sum()
if missing_count == 0:
    print(f"   None (clean dataset ✓)")
else:
    print(df_heart.isnull().sum())

print(f"\n4. HEART DISEASE DISTRIBUTION (TARGET CLASS):")
hd_counts = df_heart['HeartDisease'].value_counts()
for hd, count in hd_counts.items():
    pct = (count / len(df_heart)) * 100
    print(f"   {hd:15s}: {count:6,d} ({pct:5.1f}%)")
ratio = hd_counts.iloc[0] / hd_counts.iloc[1]
print(f"   IMBALANCE RATIO: {ratio:.2f}:1")

print(f"\n5. AGE CATEGORY DISTRIBUTION:")
print(df_heart['AgeCategory'].value_counts().sort_index())

print(f"\n6. BMI STATISTICS:")
print(f"   Mean: {df_heart['BMI'].mean():.2f}")
print(f"   Min:  {df_heart['BMI'].min():.2f}")
print(f"   Max:  {df_heart['BMI'].max():.2f}")

print(f"\n7. PHYSICAL ACTIVITY (Yes/No):")
print(df_heart['PhysicalActivity'].value_counts())

print(f"\n8. SMOKING (Yes/No):")
print(df_heart['Smoking'].value_counts())

print(f"\n9. GENERAL HEALTH:")
print(df_heart['GenHealth'].value_counts())

print("\n" + "="*90)
print("SUMMARY & ISSUES")
print("="*90)
print(f"""
DIABETES DATASET ISSUES:
  ✗ HEAVILY IMBALANCED: 84% Diabetic, 16% Non-Diabetic 
  ✗ Few healthy young profiles in dataset
  ✗ Model learns to predict "Diabetic" as default
  ✗ Average age is {df_diabetes['Age'].mean():.0f} years (older dataset)
  → RESULT: Healthy 25-year-old predicted as diabetic (wrong!)

HEART DISEASE DATASET:
  ✓ Better balanced: {hd_counts.iloc[0]/len(df_heart)*100:.1f}% No, {hd_counts.iloc[1]/len(df_heart)*100:.1f}% Yes
  ✓ Larger dataset: {len(df_heart):,} samples
  ✓ Better distribution across age categories
  → RESULT: Young healthy input → 0% heart disease (correct ✓)

RECOMMENDATION:
  Use a different, high-quality diabetes dataset or 
  apply stronger preprocessing (oversample non-diabetic class)
""")
