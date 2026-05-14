# Script to help you find and evaluate different diabetes datasets

import pandas as pd
import os

print("="*80)
print("DIABETES DATASET COMPARISON & DOWNLOAD GUIDE")
print("="*80)

print("""
RECOMMENDED KAGGLE DATASETS TO TRY:
(You need free Kaggle account - takes 2 minutes to sign up)

1. Kaggle - Diabetes Health Indicators Dataset
   - URL: https://www.kaggle.com/datasets/alexteboul/diabetes-health-indicators-dataset
   - Size: 253,680 rows
   - Balance: Better balanced than current
   - Features: Binary health indicators
   - Download: Click "Download" button
   - File: diabetes_binary_5050split_health_indicators_BRFSS_2015.csv

2. UCI Machine Learning - Diabetes Dataset
   - URL: https://archive.ics.uci.edu/ml/datasets/diabetes
   - Size: Classic dataset with medical records
   - Features: 7-9 features (clean)
   - Download: Direct CSV download
   - Note: Clinical data from Pima Indian population

3. Google Dataset Search - Medical Datasets
   - Search: "diabetes prediction dataset balanced"
   - Filter by: CSV format, > 5K rows
   - Many options from universities and hospitals

HOW TO USE A NEW DATASET:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Step 1: Download CSV file
   - Save to: c:\\Users\\vishn\\OneDrive\\Documents\\prg files\\health_prediction\\

Step 2: Check the structure
   - Open in Excel or run analysis_script below

Step 3: Update train_model.py
   - Change: df = pd.read_csv("Diabetes Dataset.csv")
   - To:     df = pd.read_csv("YOUR_NEW_FILE.csv")
   - Update column names to match new dataset

Step 4: Map columns
   - Make sure new dataset has similar columns:
     * Age, Gender, BMI, Glucose, Blood Pressure
     * Activity Level, Smoking Status, Alcohol Intake
     * Target column (Outcome/Diagnosis/Diabetic)

Step 5: Retrain
   - Run: python train_model.py
   - Test predictions: python test_prediction.py

ANALYSIS TEMPLATE FOR NEW DATASET:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""")

# You can paste a new CSV file name here to analyze it
new_dataset_name = "Diabetes Dataset.csv"  # CHANGE THIS to your new file

if os.path.exists(new_dataset_name):
    df = pd.read_csv(new_dataset_name)
    
    print(f"\n✓ FOUND: {new_dataset_name}")
    print(f"\n  Rows: {len(df):,}")
    print(f"  Columns: {df.shape[1]}")
    print(f"  Missing values: {df.isnull().sum().sum():,}")
    print(f"\n  Class distribution:")
    
    # Try to find outcome/target column
    for col in df.columns:
        if col.lower() in ['outcome', 'diabetic', 'diagnosis', 'target', 'class', 'label']:
            print(f"    Found target column: '{col}'")
            print(df[col].value_counts())
            ratios = df[col].value_counts()
            if len(ratios) == 2:
                ratio = ratios.iloc[0] / ratios.iloc[1]
                print(f"    Balance ratio: {ratio:.2f}:1")
                if ratio < 2.0:
                    print(f"    ✓ GOOD BALANCE!")
                else:
                    print(f"    ✗ Still imbalanced (need < 2.0)")
            break
else:
    print(f"\n✗ File not found: {new_dataset_name}")

print("""

QUICK KAGGLE DOWNLOAD (No Coding Required):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. Visit: https://www.kaggle.com (create free account if needed)
2. Search: "diabetes"
3. Sort by: Downloads (Most Popular)
4. Pick one with good reviews
5. Click "Download" button
6. Unzip to: c:\\Users\\vishn\\OneDrive\\Documents\\prg files\\health_prediction\\
7. Update train_model.py with new CSV filename

""")
