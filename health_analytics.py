"""
Advanced Health Analytics Module
Comprehensive health assessment with biological age, risk acceleration, and lifestyle reversibility
"""

import math
from typing import Dict, List, Tuple

class HealthAnalytics:
    """
    Comprehensive health analytics engine for personalized risk assessment
    """
    
    # ===================== HEALTH AGE CALCULATION =====================
    @staticmethod
    def calculate_health_age(age, bmi, bp, glucose, smoking, alcohol, activity):
        """
        Calculate biological health age based on risk factors.
        
        Formula: Health Age = Actual Age + Risk Factor Adjustments
        
        Risk Factor Weights:
        - BMI: 0-8 years added
        - Blood Pressure: 0-10 years added
        - Glucose: 0-8 years added
        - Smoking: 10-15 years added
        - Alcohol: 0-5 years added
        - Activity: -3 to 0 years (activity reduces)
        
        Academic Basis: Biological age follows Klemera-Doubal method concept
        where multiple biomarkers are weighted against actual chronological age.
        
        Args:
            age (int): Chronological age
            bmi (float): Body Mass Index
            bp (float): Systolic Blood Pressure
            glucose (float): Fasting glucose level
            smoking (str): Current/Former/Never
            alcohol (str): Regular/Occasional/Never
            activity (str): Low/Moderate/High
        
        Returns:
            dict: {health_age, age_difference, status, explanation}
        """
        health_age_adjustment = 0
        details = {}
        
        # BMI Risk (normal=18.5-24.9, overweight=25-29.9, obese≥30)
        if bmi < 18.5:
            bmi_risk = 2  # Underweight risk
            details['bmi'] = "Underweight - may indicate nutritional deficiency"
        elif bmi < 25:
            bmi_risk = 0
            details['bmi'] = "Ideal weight range"
        elif bmi < 30:
            bmi_risk = 3
            details['bmi'] = "Overweight - increased metabolic stress"
        elif bmi < 35:
            bmi_risk = 6
            details['bmi'] = "Obese Class I - significant health risk"
        else:
            bmi_risk = 8
            details['bmi'] = "Obese Class II+ - severe health risk"
        
        health_age_adjustment += bmi_risk
        
        # Blood Pressure Risk (normal <120, elevated 120-129, stage1 130-139, stage2 ≥140)
        if bp < 120:
            bp_risk = 0
            details['bp'] = "Normal blood pressure"
        elif bp < 130:
            bp_risk = 2
            details['bp'] = "Elevated - early hypertension risk"
        elif bp < 140:
            bp_risk = 5
            details['bp'] = "Stage 1 Hypertension - increased cardiovascular risk"
        else:
            bp_risk = 10
            details['bp'] = "Stage 2 Hypertension - critical cardiovascular threat"
        
        health_age_adjustment += bp_risk
        
        # Glucose Risk (normal <100, prediabetic 100-125, diabetic ≥126)
        if glucose < 100:
            glucose_risk = 0
            details['glucose'] = "Normal fasting glucose"
        elif glucose < 126:
            glucose_risk = 3
            details['glucose'] = "Prediabetic range - metabolic dysfunction"
        elif glucose < 140:
            glucose_risk = 5
            details['glucose'] = "Elevated diabetic markers"
        else:
            glucose_risk = 8
            details['glucose'] = "High diabetic risk - immediate intervention needed"
        
        health_age_adjustment += glucose_risk
        
        # Smoking Risk (most significant)
        if smoking == "Current":
            smoking_risk = 15
            details['smoking'] = "Current smoking - accelerates aging by ~15 years"
        elif smoking == "Former":
            smoking_risk = 5
            details['smoking'] = "Former smoker - partial recovery"
        else:
            smoking_risk = 0
            details['smoking'] = "Never smoked - excellent for longevity"
        
        health_age_adjustment += smoking_risk
        
        # Alcohol Risk
        if alcohol == "Regular":
            alcohol_risk = 5
            details['alcohol'] = "Regular alcohol consumption - liver and cardiovascular stress"
        elif alcohol == "Occasional":
            alcohol_risk = 1
            details['alcohol'] = "Moderate alcohol - minimal impact"
        else:
            alcohol_risk = 0
            details['alcohol'] = "No alcohol - healthier choice"
        
        health_age_adjustment += alcohol_risk
        
        # Physical Activity (negative adjustment = youth factor)
        if activity == "High":
            activity_risk = -3
            details['activity'] = "High activity - reduces biological age by 3 years"
        elif activity == "Moderate":
            activity_risk = -1
            details['activity'] = "Moderate activity - slight biological age reduction"
        else:
            activity_risk = 0
            details['activity'] = "Low activity - no age reduction benefit"
        
        health_age_adjustment += activity_risk
        
        # Calculate final health age
        calculated_health_age = age + health_age_adjustment
        age_difference = calculated_health_age - age
        
        # Status classification
        if age_difference < -5:
            status = "Exceptional"
            explanation = "Your lifestyle is making you biologically younger than your chronological age."
        elif age_difference < 0:
            status = "Excellent"
            explanation = "You're aging slower than average for your age. Excellent health practices!"
        elif age_difference < 5:
            status = "Good"
            explanation = "Your biological age is close to your actual age. Continue healthy habits."
        elif age_difference < 10:
            status = "Moderate"
            explanation = "Your biological age exceeds actual age. Lifestyle improvements needed."
        else:
            status = "Critical"
            explanation = "Significant biological aging detected. Urgent lifestyle intervention required."
        
        return {
            'health_age': round(calculated_health_age, 1),
            'actual_age': age,
            'age_difference': round(age_difference, 1),
            'status': status,
            'explanation': explanation,
            'details': details
        }
    
    # ===================== RISK ACCELERATION INDEX =====================
    @staticmethod
    def calculate_risk_acceleration(current_diabetes_risk, current_heart_risk, age, bmi, bp, glucose, 
                                   smoking, alcohol, activity, health_history=None):
        """
        Calculate annual risk acceleration based on health indicators.
        
        Formula: Annual Risk Growth = 
            (BMI Slope × BMI Multiplier) + (BP Slope × BP Multiplier) + ... (weighted sum)
        
        Thresholds:
        - Stable: < 2% annual growth
        - Moderate Growth: 2-5% annual growth
        - Rapid Acceleration: > 5% annual growth
        
        Academic Basis: Risk acceleration modeling uses exponential growth curves
        derived from longitudinal epidemiological studies.
        
        Args:
            current_diabetes_risk (float): Current diabetes risk percentage
            current_heart_risk (float): Current heart disease risk percentage
            age, bmi, bp, glucose, smoking, alcohol, activity: Health metrics
            health_history: None or dict with 'previous_bmi', etc.
        
        Returns:
            dict: {annual_growth, classification, contributing_factors}
        """
        risk_components = {}
        total_growth = 0
        max_growth = 0
        
        # BMI Component (rapid change indicates rapid acceleration)
        if health_history and 'previous_bmi' in health_history:
            bmi_change = bmi - health_history['previous_bmi']
            bmi_slope = bmi_change  # Assume this is annual change
        else:
            bmi_slope = 0
        
        if bmi < 25:
            bmi_multiplier = 0
        elif bmi < 30:
            bmi_multiplier = 1.0
        else:
            bmi_multiplier = 2.0
        
        bmi_contribution = bmi_slope * bmi_multiplier
        risk_components['bmi'] = bmi_contribution
        total_growth += max(0, bmi_contribution)
        max_growth = max(max_growth, abs(bmi_contribution))
        
        # Blood Pressure Component
        if health_history and 'previous_bp' in health_history:
            bp_change = bp - health_history['previous_bp']
            bp_slope = bp_change
        else:
            bp_slope = 0
        
        if bp < 120:
            bp_multiplier = 0.5
        elif bp < 140:
            bp_multiplier = 1.5
        else:
            bp_multiplier = 2.5
        
        bp_contribution = bp_slope * bp_multiplier
        risk_components['bp'] = bp_contribution
        total_growth += max(0, bp_contribution)
        max_growth = max(max_growth, abs(bp_contribution))
        
        # Glucose Component
        if health_history and 'previous_glucose' in health_history:
            glucose_change = glucose - health_history['previous_glucose']
            glucose_slope = glucose_change
        else:
            glucose_slope = 0
        
        glucose_multiplier = 1.2
        glucose_contribution = glucose_slope * glucose_multiplier
        risk_components['glucose'] = glucose_contribution
        total_growth += max(0, glucose_contribution)
        max_growth = max(max_growth, abs(glucose_contribution))
        
        # Lifestyle Component (static indicator of risk trajectory)
        lifestyle_score = 0
        if smoking == "Current":
            lifestyle_score += 3
        elif smoking == "Former":
            lifestyle_score += 1
        
        if alcohol == "Regular":
            lifestyle_score += 2
        elif alcohol == "Occasional":
            lifestyle_score += 0.5
        
        if activity == "Low":
            lifestyle_score += 2
        elif activity == "Moderate":
            lifestyle_score += 0.5
        
        lifestyle_acceleration = lifestyle_score * 0.3
        risk_components['lifestyle'] = lifestyle_acceleration
        total_growth += lifestyle_acceleration
        
        # Age amplification (acceleration increases with age)
        age_amplifier = 1.0 + (age - 40) / 100  # Increases after 40
        if age_amplifier > 0:
            total_growth *= age_amplifier
        
        # Normalize to percentage scale
        annual_growth = min(15, total_growth)  # Cap at 15% annual growth
        
        # Classification
        if annual_growth < 2:
            classification = "Stable"
            classification_desc = "Your risk levels are stable. Maintain current healthy habits."
            risk_color = "green"
        elif annual_growth < 5:
            classification = "Moderate Growth"
            classification_desc = "Your risk is gradually increasing. Lifestyle changes recommended."
            risk_color = "orange"
        else:
            classification = "Rapid Acceleration"
            classification_desc = "Your risk is rising quickly. Immediate intervention required."
            risk_color = "red"
        
        # Contributing factors (sorted by impact)
        contributing = sorted(
            [(k, round(v, 2)) for k, v in risk_components.items()],
            key=lambda x: abs(x[1]),
            reverse=True
        )
        
        return {
            'annual_growth_percent': round(annual_growth, 1),
            'classification': classification,
            'classification_description': classification_desc,
            'risk_color': risk_color,
            'contributing_factors': contributing,
            'projected_risk_1yr': round(min(100, (current_diabetes_risk + current_heart_risk)/2 + annual_growth), 1),
            'projected_risk_3yr': round(min(100, (current_diabetes_risk + current_heart_risk)/2 + (annual_growth * 3)), 1),
            'projected_risk_5yr': round(min(100, (current_diabetes_risk + current_heart_risk)/2 + (annual_growth * 5)), 1),
        }
    
    # ===================== HEALTH REVERSIBILITY SCORE =====================
    @staticmethod
    def calculate_reversibility_score(current_diabetes_risk, current_heart_risk, bmi, bp, glucose, 
                                     smoking, alcohol, activity):
        """
        Estimate what percentage of current risk can be reversed through lifestyle changes.
        
        Formula: Reversibility = Sum of (Individual Factor Reversibility × Current Factor Impact)
        
        Reversibility percentages by factor:
        - Smoking: 80% reversible (quit now, significant gains within 1-3 years)
        - BMI: 70% reversible (weight loss is highly effective)
        - Activity: 60% reversible (exercise benefits realized in weeks-months)
        - BP: 50% reversible (medication + lifestyle changes moderate effect)
        - Alcohol: 40% reversible (chronic damage less reversible)
        - Glucose: 35% reversible (diabetes difficult to reverse, can manage)
        
        Academic Basis: Based on cardiovascular risk reduction studies (Framingham, INTERHEART)
        
        Args:
            current_diabetes_risk, current_heart_risk: Risk percentages
            health metrics (bmi, bp, glucose, smoking, alcohol, activity): Current values
        
        Returns:
            dict: {reversibility_percent, difficulty_level, priority_actions}
        """
        overall_risk = (current_diabetes_risk + current_heart_risk) / 2
        
        reversible_points = 0
        total_potential = 0
        actions = []
        
        # Smoking Impact & Reversibility
        if smoking == "Current":
            smoking_impact = min(overall_risk * 0.30, 30)  # Up to 30% of risk from smoking
            smoking_reversibility = 0.80
            reversible_points += smoking_impact * smoking_reversibility
            total_potential += smoking_impact
            actions.append({
                'action': 'Quit Smoking',
                'potential_reduction': round(smoking_impact * smoking_reversibility, 1),
                'timeframe': '1-3 months for immediate benefits, 1 year for significant improvement',
                'difficulty': 'Hard',
                'priority': 1
            })
        elif smoking == "Former":
            # Former smokers get credit for already reversing smoking risk
            reversible_points += min(overall_risk * 0.15, 15)
            total_potential += min(overall_risk * 0.15, 15)
        
        # BMI Impact & Reversibility
        if bmi > 25:
            if bmi > 30:
                bmi_impact = min(overall_risk * 0.25, 25)
            else:
                bmi_impact = min(overall_risk * 0.15, 15)
            
            bmi_reversibility = 0.70
            reversible_points += bmi_impact * bmi_reversibility
            total_potential += bmi_impact
            weight_loss_target = bmi - 25 if bmi > 25 else 0
            actions.append({
                'action': f'Reduce BMI to <25 (lose ~{int(weight_loss_target * 2.5)}+ lbs)',
                'potential_reduction': round(bmi_impact * bmi_reversibility, 1),
                'timeframe': '6-12 months with consistent exercise and diet',
                'difficulty': 'Moderate',
                'priority': 2
            })
        
        # Activity Impact & Reversibility
        if activity == "Low":
            activity_impact = min(overall_risk * 0.20, 20)
            activity_reversibility = 0.60
            reversible_points += activity_impact * activity_reversibility
            total_potential += activity_impact
            actions.append({
                'action': 'Increase Physical Activity to Moderate (150 min/week)',
                'potential_reduction': round(activity_impact * activity_reversibility, 1),
                'timeframe': '2-4 weeks for noticeable improvement',
                'difficulty': 'Easy',
                'priority': 2 if smoking == "Never" else 3
            })
        elif activity == "Moderate":
            activity_impact = min(overall_risk * 0.10, 10)
            activity_reversibility = 0.40
            reversible_points += activity_impact * activity_reversibility
            total_potential += activity_impact
            actions.append({
                'action': 'Increase to High Physical Activity (300 min/week)',
                'potential_reduction': round(activity_impact * activity_reversibility, 1),
                'timeframe': '4-8 weeks for sustained benefits',
                'difficulty': 'Easy',
                'priority': 3
            })
        
        # Blood Pressure Impact & Reversibility
        if bp > 130:
            if bp > 140:
                bp_impact = min(overall_risk * 0.20, 20)
            else:
                bp_impact = min(overall_risk * 0.12, 12)
            
            bp_reversibility = 0.50
            reversible_points += bp_impact * bp_reversibility
            total_potential += bp_impact
            actions.append({
                'action': 'Lower BP to <130 (reduce salt, stress management)',
                'potential_reduction': round(bp_impact * bp_reversibility, 1),
                'timeframe': '2-3 months with lifestyle, may need medication',
                'difficulty': 'Moderate',
                'priority': 2
            })
        
        # Alcohol Impact & Reversibility
        if alcohol == "Regular":
            alcohol_impact = min(overall_risk * 0.12, 12)
            alcohol_reversibility = 0.40
            reversible_points += alcohol_impact * alcohol_reversibility
            total_potential += alcohol_impact
            actions.append({
                'action': 'Reduce Alcohol to Occasional or None',
                'potential_reduction': round(alcohol_impact * alcohol_reversibility, 1),
                'timeframe': '1-3 months for liver recovery',
                'difficulty': 'Moderate',
                'priority': 3 if smoking == "Current" else 2
            })
        
        # Glucose Impact & Reversibility
        if glucose > 126:
            glucose_impact = min(overall_risk * 0.15, 15)
            glucose_reversibility = 0.35
            reversible_points += glucose_impact * glucose_reversibility
            total_potential += glucose_impact
            actions.append({
                'action': 'Manage Glucose (diet, exercise, medication if needed)',
                'potential_reduction': round(glucose_impact * glucose_reversibility, 1),
                'timeframe': 'Ongoing; 2-3 months to see improvements',
                'difficulty': 'Moderate',
                'priority': 2
            })
        
        # Calculate reversibility percentage
        if total_potential > 0:
            reversibility_percent = round((reversible_points / total_potential) * 100, 1)
        else:
            reversibility_percent = 0
        
        # Overall difficulty level
        high_priority_count = sum(1 for a in actions if a['priority'] == 1)
        if high_priority_count >= 2:
            difficulty_level = "Hard"
            difficulty_desc = "Requires significant lifestyle changes. Consider professional support."
        elif high_priority_count >= 1:
            difficulty_level = "Moderate"
            difficulty_desc = "Some major changes needed. Achievable with commitment."
        else:
            difficulty_level = "Easy"
            difficulty_desc = "Minor adjustments needed. Should be achievable independently."
        
        # Sort actions by priority
        actions.sort(key=lambda x: x['priority'])
        
        return {
            'reversibility_percent': reversibility_percent,
            'difficulty_level': difficulty_level,
            'difficulty_description': difficulty_desc,
            'potential_risk_reduction': round(reversible_points, 1),
            'actions': actions[:5]  # Top 5 priority actions
        }
    
    # ===================== CRITICAL THRESHOLD DETECTION =====================
    @staticmethod
    def detect_critical_thresholds(bmi, bp, glucose, smoking, diabetes_risk, heart_risk):
        """
        Detect when health indicators cross dangerous tipping points.
        
        Critical Thresholds:
        - BMI > 35: Severe obesity (morbidity risk)
        - BP > 160: Hypertensive crisis (stroke/MI risk)
        - Glucose > 180: Severe hyperglycemia (ketoacidosis risk)
        - Combined Risk > 70%: Multi-system failure risk
        
        Alert Levels:
        - Warning: Single threshold crossed
        - High Risk: Multiple thresholds or combined risk 50-70%
        - Critical: 2+ thresholds or combined risk >70%
        
        Academic Basis: Based on clinical guidelines (ACC/AHA, ADA, etc.)
        
        Returns:
            dict: {overall_alert_level, crossed_thresholds, recommendations, disclaimer}
        """
        alerts = []
        crossed_count = 0
        overall_risk = (diabetes_risk + heart_risk) / 2
        
        # BMI Critical Threshold
        if bmi > 40:
            alerts.append({
                'indicator': 'BMI',
                'value': bmi,
                'threshold': 40,
                'status': 'Critical',
                'message': f'BMI {bmi} indicates extreme obesity. Immediate medical consultation required.',
                'risk': 'Severe mobility impairment, sleep apnea, joint damage, reduced life expectancy'
            })
            crossed_count += 1
        elif bmi > 35:
            alerts.append({
                'indicator': 'BMI',
                'value': bmi,
                'threshold': 35,
                'status': 'Warning',
                'message': f'BMI {bmi} indicates severe obesity. Medical consultation recommended.',
                'risk': 'Increased risk of diabetes, heart disease, stroke'
            })
            crossed_count += 1
        
        # Blood Pressure Critical Threshold
        if bp > 180:
            alerts.append({
                'indicator': 'Blood Pressure',
                'value': bp,
                'threshold': 180,
                'status': 'Critical',
                'message': f'BP {bp} mmHg is dangerously high. SEEK IMMEDIATE MEDICAL ATTENTION.',
                'risk': 'Hypertensive crisis, stroke, MI, organ damage'
            })
            crossed_count += 2  # Severe weight
        elif bp > 160:
            alerts.append({
                'indicator': 'Blood Pressure',
                'value': bp,
                'threshold': 160,
                'status': 'Warning',
                'message': f'BP {bp} mmHg indicates Stage 2 Hypertension. Medical evaluation needed.',
                'risk': 'High stroke and heart attack risk'
            })
            crossed_count += 1
        
        # Glucose Critical Threshold
        if glucose > 300:
            alerts.append({
                'indicator': 'Glucose',
                'value': glucose,
                'threshold': 300,
                'status': 'Critical',
                'message': f'Glucose {glucose} mg/dL is critically high. SEEK IMMEDIATE MEDICAL ATTENTION.',
                'risk': 'Diabetic ketoacidosis, coma, organ failure'
            })
            crossed_count += 2  # Severe weight
        elif glucose > 180:
            alerts.append({
                'indicator': 'Glucose',
                'value': glucose,
                'threshold': 180,
                'status': 'Warning',
                'message': f'Glucose {glucose} mg/dL indicates severe hyperglycemia. Medical evaluation needed.',
                'risk': 'Rapid diabetes progression, complications'
            })
            crossed_count += 1
        
        # Smoking as Critical Risk Factor
        if smoking == "Current":
            alerts.append({
                'indicator': 'Smoking Status',
                'value': 'Current',
                'threshold': 'Never',
                'status': 'Warning',
                'message': 'Active smoking is a major modifiable risk factor. Smoking cessation is critical.',
                'risk': 'Increased risk of heart disease, stroke, cancer, COPD'
            })
            crossed_count += 1
        
        # Combined Risk Critical Threshold
        if overall_risk > 70:
            alerts.append({
                'indicator': 'Combined Risk Score',
                'value': round(overall_risk, 1),
                'threshold': 70,
                'status': 'Critical',
                'message': f'Overall health risk is {round(overall_risk, 1)}% - critically elevated.',
                'risk': 'Multi-system health threat. Comprehensive medical evaluation urgently needed.'
            })
            crossed_count += 2
        elif overall_risk > 50:
            alerts.append({
                'indicator': 'Combined Risk Score',
                'value': round(overall_risk, 1),
                'threshold': 50,
                'status': 'Warning',
                'message': f'Overall health risk is {round(overall_risk, 1)}% - significantly elevated.',
                'risk': 'Increased disease risk. Professional medical guidance recommended.'
            })
            crossed_count += 1
        
        # Determine overall alert level
        if crossed_count >= 4 or any(a['status'] == 'Critical' for a in alerts):
            overall_alert = "Critical"
            overall_message = "⚠️ CRITICAL HEALTH ALERT - Seek immediate medical attention"
            background_color = "#fee"
            border_color = "#c33"
        elif crossed_count >= 2 or sum(1 for a in alerts if a['status'] == 'Warning') >= 2:
            overall_alert = "High Risk"
            overall_message = "⚠️ HIGH RISK - Medical evaluation recommended"
            background_color = "#ffe8cc"
            border_color = "#f39c12"
        elif alerts:
            overall_alert = "Warning"
            overall_message = "⚠️ WARNING - Monitor closely and consult healthcare provider"
            background_color = "#fff4d6"
            border_color = "#f39c12"
        else:
            overall_alert = "Normal"
            overall_message = "✓ All health indicators within normal ranges"
            background_color = "#d5f5e3"
            border_color = "#27ae60"
        
        ethical_disclaimer = """
        IMPORTANT DISCLAIMER: This health assessment tool provides educational information only and should NOT be used for self-diagnosis 
        or as a substitute for professional medical advice. Health indicators and risk assessments are estimates based on population data. 
        Always consult with qualified healthcare professionals (physician, nurse practitioner, or registered dietitian) for:
        
        - Diagnosis of any medical conditions
        - Treatment recommendations
        - Medication changes
        - Medical emergencies (call 911 or your local emergency number immediately)
        
        Personal factors, medical history, genetics, and other individual circumstances may significantly impact your actual health risk. 
        This tool does not account for all relevant medical information. Seek immediate medical attention for any emergency symptoms.
        """
        
        return {
            'overall_alert_level': overall_alert,
            'overall_message': overall_message,
            'background_color': background_color,
            'border_color': border_color,
            'crossed_thresholds': alerts,
            'crossed_count': crossed_count,
            'ethical_disclaimer': ethical_disclaimer
        }
    
    # ===================== RISK PERSONALITY CLASSIFICATION =====================
    @staticmethod
    def classify_risk_personality(age, bmi, bp, glucose, smoking, alcohol, activity, 
                                 diabetes_risk, heart_risk):
        """
        Classify users into behavioral health risk categories based on their profile.
        
        Categories:
        1. Lifestyle Dominated: Risk primarily from controllable factors (smoking, activity, alcohol)
        2. Metabolic Sensitive: Risk primarily from metabolic factors (BMI, glucose, BP)
        3. Rapid Accelerator: Young but showing rapid risk increase across multiple factors
        4. Reversible Risk Type: High risk but mostly reversible through lifestyle changes
        
        Academic Basis: Risk phenotyping based on INTERHEART study categories
        
        Returns:
            dict: {personality_type, description, risk_profile, recommendations}
        """
        # Calculate factor contributions
        lifestyle_score = 0
        metabolic_score = 0
        age_score = (age - 40) / 10  # Normalized age contribution
        
        # Lifestyle factors
        if smoking == "Current":
            lifestyle_score += 3
        elif smoking == "Former":
            lifestyle_score += 1
        
        if alcohol == "Regular":
            lifestyle_score += 2
        
        if activity == "Low":
            lifestyle_score += 2
        elif activity == "Moderate":
            lifestyle_score += 0.5
        
        # Metabolic factors
        if bmi > 30:
            metabolic_score += (bmi - 30) / 5
        
        if bp > 130:
            metabolic_score += (bp - 130) / 10
        
        if glucose > 100:
            metabolic_score += (glucose - 100) / 20
        
        # Overall risk
        overall_risk = (diabetes_risk + heart_risk) / 2
        
        # Classify personality type
        if lifestyle_score > metabolic_score and lifestyle_score > 3:
            personality_type = "Lifestyle Dominated"
            description = """
            Your health risk is primarily driven by modifiable lifestyle choices 
            (smoking, alcohol use, sedentary behavior). The good news: these are entirely within your control.
            """
            personality_color = "#3498db"
            risk_profile = {
                'key_factors': ['Smoking Status', 'Physical Activity', 'Alcohol Consumption'],
                'controllability': 'Very High (95%+ reversible)',
                'timeline': '2-6 months to see significant improvement'
            }
            recommendations = [
                'Smoking cessation should be immediate priority #1',
                'Increase physical activity to 150+ min/week moderate exercise',
                'Reduce alcohol consumption to occasional or none',
                'Consider joining a smoking cessation or fitness program'
            ]
        
        elif metabolic_score > lifestyle_score and metabolic_score > 3:
            personality_type = "Metabolic Sensitive"
            description = """
            Your body shows heightened sensitivity to metabolic stress. 
            This type benefits from structured medical management combined 
            with consistent lifestyle modifications.
            """
            personality_color = "#e67e22"
            risk_profile = {
                'key_factors': ['BMI/Weight', 'Blood Pressure', 'Glucose Levels'],
                'controllability': 'High (60-70% reversible)',
                'timeline': '3-6 months to see medical improvement'
            }
            recommendations = [
                'Weight management program (aim for BMI <25 ideally)',
                'Regular glucose and BP monitoring',
                'May benefit from medication + lifestyle changes',
                'Consider working with dietitian for personalized nutrition'
            ]
        
        elif age < 45 and (lifestyle_score + metabolic_score) > 4:
            personality_type = "Rapid Accelerator"
            description = """
            You're young but showing concerning risk factors across multiple categories. 
            This pattern suggests fast disease progression if trends continue. 
            Early intervention is critical to change trajectory.
            """
            personality_color = "#e74c3c"
            risk_profile = {
                'key_factors': ['Age-Risk Mismatch', 'Multiple Risk Factors', 'Rapid Progression'],
                'controllability': 'Very High if acted upon now',
                'timeline': '3-12 months window for impactful change'
            }
            recommendations = [
                'Immediate comprehensive health assessment by physician',
                'Aggressive lifestyle intervention program needed',
                'Address ALL modifiable factors simultaneously',
                'Regular follow-up (every 3 months) to track progress'
            ]
        
        else:
            personality_type = "Reversible Risk Type"
            description = """
            Despite elevated risk, your health profile suggests most of the risk is 
            reversible through lifestyle improvements. You have significant power to change your health outcomes.
            """
            personality_color = "#27ae60"
            risk_profile = {
                'key_factors': ['Current Risk Level', 'Reversibility Potential', 'Lifestyle Readiness'],
                'controllability': 'High (50-70% reversible)',
                'timeline': '2-4 months for noticeable improvement'
            }
            recommendations = [
                'Start with one major lifestyle change this month',
                'Build gradually rather than trying to change everything at once',
                'Monitor progress and celebrate small wins',
                'Professional support (coach, doctor) recommended for motivation'
            ]
        
        return {
            'personality_type': personality_type,
            'description': description.strip(),
            'personality_color': personality_color,
            'risk_profile': risk_profile,
            'recommendations': recommendations,
            'lifestyle_score': round(lifestyle_score, 1),
            'metabolic_score': round(metabolic_score, 1),
            'overall_risk_percent': round(overall_risk, 1)
        }
    
    # ===================== HABIT IMPACT RANKING ENGINE =====================
    @staticmethod
    def rank_habit_impact(diabetes_risk, heart_risk, bmi, bp, glucose, smoking, alcohol, 
                         activity, age):
        """
        Rank user lifestyle factors based on their contribution to total risk.
        
        Impact Calculation:
        Each habit's impact = (Factor's Risk Weight) × (Current Deviation from Healthy)
        
        Example:
        - Smoking addiction: 15-30% of total risk
        - Obesity (BMI>30): 10-20% of total risk
        - Inactivity: 10-15% of total risk
        - Alcohol (Regular): 5-10% of total risk
        
        Academic Basis: Population attributable risk (PAR) from major epidemiological studies
        
        Returns:
            dict: {ranked_habits, total_contribution, primary_driver}
        """
        overall_risk = (diabetes_risk + heart_risk) / 2
        habits = {}
        
        # Smoking Impact
        if smoking == "Current":
            smoking_impact = min(overall_risk * 0.30, 30)
            smoking_contribution = (smoking_impact / overall_risk * 100) if overall_risk > 0 else 0
            habits['Smoking (Current)'] = {
                'contribution_percent': smoking_contribution,
                'impact_points': smoking_impact,
                'severity': 'Critical',
                'reversibility': '80% reversible within 1 year',
                'timeline': '3 months for initial benefits',
                'action': 'Quit smoking immediately'
            }
        elif smoking == "Former":
            smoking_impact = min(overall_risk * 0.08, 8)
            smoking_contribution = (smoking_impact / overall_risk * 100) if overall_risk > 0 else 0
            habits['Smoking (Former)'] = {
                'contribution_percent': smoking_contribution,
                'impact_points': smoking_impact,
                'severity': 'Moderate',
                'reversibility': 'Already reversing (improving)',
                'timeline': 'Continuous improvement over years',
                'action': 'Maintain abstinence from smoking'
            }
        else:
            habits['Smoking (None)'] = {
                'contribution_percent': 0,
                'impact_points': 0,
                'severity': 'None',
                'reversibility': 'N/A - Healthy',
                'timeline': 'N/A',
                'action': 'Maintain non-smoking status'
            }
        
        # BMI/Weight Impact
        if bmi > 30:
            obesity_level = (bmi - 30) / 5
            bmi_impact = min(overall_risk * (0.15 + obesity_level * 0.05), 25)
            severity = 'Critical' if bmi > 35 else 'High'
            bmi_contribution = (bmi_impact / overall_risk * 100) if overall_risk > 0 else 0
        elif bmi > 25:
            bmi_impact = min(overall_risk * 0.10, 10)
            severity = 'Moderate'
            bmi_contribution = (bmi_impact / overall_risk * 100) if overall_risk > 0 else 0
        else:
            bmi_impact = 0
            severity = 'None'
            bmi_contribution = 0
        
        habits['Obesity (BMI)'] = {
            'contribution_percent': bmi_contribution,
            'impact_points': bmi_impact,
            'severity': severity,
            'reversibility': '70% reversible through weight loss',
            'timeline': '6-12 months for 5-10% weight loss',
            'action': f'Lose {max(5, int((bmi-25)*2.5))}+ lbs to reach healthy BMI'
        }
        
        # Inactivity Impact
        if activity == "Low":
            activity_impact = min(overall_risk * 0.20, 20)
            severity = 'High'
            activity_contribution = (activity_impact / overall_risk * 100) if overall_risk > 0 else 0
            action = 'Increase to 150 min/week moderate activity'
        elif activity == "Moderate":
            activity_impact = min(overall_risk * 0.08, 8)
            severity = 'Moderate'
            activity_contribution = (activity_impact / overall_risk * 100) if overall_risk > 0 else 0
            action = 'Increase to 300 min/week vigorous activity'
        else:
            activity_impact = 0
            severity = 'None'
            activity_contribution = 0
            action = 'Maintain high activity level'
        
        habits['Physical Inactivity'] = {
            'contribution_percent': activity_contribution,
            'impact_points': activity_impact,
            'severity': severity,
            'reversibility': '60% reversible within weeks',
            'timeline': '2-4 weeks for noticeable improvement',
            'action': action
        }
        
        # Alcohol Impact
        if alcohol == "Regular":
            alcohol_impact = min(overall_risk * 0.12, 12)
            severity = 'High'
            alcohol_contribution = (alcohol_impact / overall_risk * 100) if overall_risk > 0 else 0
        elif alcohol == "Occasional":
            alcohol_impact = min(overall_risk * 0.04, 4)
            severity = 'Low'
            alcohol_contribution = (alcohol_impact / overall_risk * 100) if overall_risk > 0 else 0
        else:
            alcohol_impact = 0
            severity = 'None'
            alcohol_contribution = 0
        
        habits['Alcohol Consumption'] = {
            'contribution_percent': alcohol_contribution,
            'impact_points': alcohol_impact,
            'severity': severity,
            'reversibility': '40% reversible through reduction/abstinence',
            'timeline': '1-3 months for liver recovery',
            'action': 'Reduce to occasional or eliminate alcohol'
        }
        
        # Blood Pressure & Glucose as diagnostic indicators (not directly changeable habits)
        if bp > 140:
            bp_impact = min(overall_risk * 0.15, 15)
            bp_contribution = (bp_impact / overall_risk * 100) if overall_risk > 0 else 0
            habits['High Blood Pressure'] = {
                'contribution_percent': bp_contribution,
                'impact_points': bp_impact,
                'severity': 'High',
                'reversibility': '50% reversible through lifestyle/medication',
                'timeline': '2-3 months',
                'action': 'BP monitoring and medical management required'
            }
        
        if glucose > 126:
            glucose_impact = min(overall_risk * 0.12, 12)
            glucose_contribution = (glucose_impact / overall_risk * 100) if overall_risk > 0 else 0
            habits['High Blood Glucose'] = {
                'contribution_percent': glucose_contribution,
                'impact_points': glucose_impact,
                'severity': 'High',
                'reversibility': '35% reversible through lifestyle/medication',
                'timeline': '2-3 months',
                'action': 'Glucose monitoring and medical management required'
            }
        
        # Sort by impact
        sorted_habits = sorted(
            habits.items(),
            key=lambda x: x[1]['contribution_percent'],
            reverse=True
        )
        
        # Identify primary driver
        if sorted_habits:
            primary_driver = sorted_habits[0][0]
            primary_impact = sorted_habits[0][1]['contribution_percent']
        else:
            primary_driver = "Multiple factors"
            primary_impact = 0
        
        return {
            'ranked_habits': sorted_habits,
            'total_impact': sum(h[1]['impact_points'] for h in sorted_habits),
            'primary_driver': primary_driver,
            'primary_impact_percent': round(primary_impact, 1),
            'recommendations': [h[1]['action'] for h in sorted_habits[:3]]
        }
    
    # ===================== HEALTH DIGITAL TWIN SIMULATION =====================
    @staticmethod
    def simulate_health_scenarios(age, bmi, bp, glucose, smoking, alcohol, activity,
                                 current_diabetes_risk, current_heart_risk):
        """
        Simulate future health outcomes under different lifestyle scenarios.
        
        Scenarios:
        1. Baseline (No Change): Current trajectory
        2. Improved: Moderate lifestyle changes
        3. Optimized: Aggressive healthy lifestyle
        
        Projections: 1, 3, and 5 years
        
        Academic Basis: Risk extrapolation using Framingham Heart Study coefficients
        
        Returns:
            dict: {baseline, improved, optimized scenarios with projections}
        """
        
        def project_risk(current_diabetes, current_heart, annual_change, years):
            """Project risk forward by years with annual change"""
            projected_diabetes = min(100, current_diabetes + (annual_change * years))
            projected_heart = min(100, current_heart + (annual_change * years))
            overall = (projected_diabetes + projected_heart) / 2
            return {
                'diabetes_risk': round(projected_diabetes, 1),
                'heart_risk': round(projected_heart, 1),
                'overall_risk': round(overall, 1)
            }
        
        overall_risk = (current_diabetes_risk + current_heart_risk) / 2
        
        # Baseline Scenario (No Change)
        if smoking == "Current":
            baseline_annual_change = 4.5
        else:
            baseline_annual_change = 2.0
        
        baseline_scenario = {
            'name': 'Baseline (No Change)',
            'description': 'Continue current lifestyle habits',
            'annual_change': baseline_annual_change,
            'year_1': project_risk(current_diabetes_risk, current_heart_risk, baseline_annual_change, 1),
            'year_3': project_risk(current_diabetes_risk, current_heart_risk, baseline_annual_change, 3),
            'year_5': project_risk(current_diabetes_risk, current_heart_risk, baseline_annual_change, 5),
            'health_age_change': round(baseline_annual_change * 1.2, 1),  # Health age usually worsens faster
            'color': '#e74c3c'
        }
        
        # Improved Scenario (Moderate Changes)
        improved_changes = {
            'smoking': -2.0 if smoking == "Current" else 0,
            'activity': -1.5 if activity == "Low" else -0.5 if activity == "Moderate" else 0,
            'bmi': -0.8 if bmi > 25 else 0,
            'alcohol': -0.8 if alcohol == "Regular" else -0.2 if alcohol == "Occasional" else 0
        }
        improved_annual_change = baseline_annual_change + sum(improved_changes.values())
        improved_annual_change = max(-3, improved_annual_change)  # Cap improvement
        
        improved_scenario = {
            'name': 'Improved (Moderate Changes)',
            'description': 'Make 2-3 key lifestyle improvements (e.g., reduce smoking, increase activity)',
            'changes': [f"{k.replace('_', ' ').title()}: {v:+.1f}%" for k, v in improved_changes.items() if v != 0],
            'annual_change': improved_annual_change,
            'year_1': project_risk(current_diabetes_risk, current_heart_risk, improved_annual_change, 1),
            'year_3': project_risk(current_diabetes_risk, current_heart_risk, improved_annual_change, 3),
            'year_5': project_risk(current_diabetes_risk, current_heart_risk, improved_annual_change, 5),
            'health_age_change': round(improved_annual_change * 1.2, 1),
            'color': '#f39c12'
        }
        
        # Optimized Scenario (Aggressive Healthy Changes)
        optimized_changes = {
            'smoking': -3.5 if smoking == "Current" else -1.0 if smoking == "Former" else 0,
            'activity': -2.5 if activity == "Low" else -1.5 if activity == "Moderate" else 0,
            'bmi': -1.5 if bmi > 30 else -0.8 if bmi > 25 else 0,
            'alcohol': -1.5 if alcohol == "Regular" else -0.5 if alcohol == "Occasional" else 0,
            'glucose_management': -1.0 if glucose > 126 else -0.3,
            'bp_management': -0.8 if bp > 130 else 0
        }
        optimized_annual_change = baseline_annual_change + sum(optimized_changes.values())
        optimized_annual_change = max(-5, optimized_annual_change)  # Cap improvement at -5%/year
        
        optimized_scenario = {
            'name': 'Optimized (Aggressive Healthy Lifestyle)',
            'description': 'Complete lifestyle overhaul: quit smoking, exercise regularly, lose weight, manage diet',
            'changes': [f"{k.replace('_', ' ').title()}: {v:+.1f}%" for k, v in optimized_changes.items() if v != 0],
            'annual_change': optimized_annual_change,
            'year_1': project_risk(current_diabetes_risk, current_heart_risk, optimized_annual_change, 1),
            'year_3': project_risk(current_diabetes_risk, current_heart_risk, optimized_annual_change, 3),
            'year_5': project_risk(current_diabetes_risk, current_heart_risk, optimized_annual_change, 5),
            'health_age_change': round(optimized_annual_change * 1.2, 1),
            'color': '#27ae60'
        }
        
        # Calculate potential savings
        baseline_5yr = baseline_scenario['year_5']['overall_risk']
        improved_5yr = improved_scenario['year_5']['overall_risk']
        optimized_5yr = optimized_scenario['year_5']['overall_risk']
        
        improved_savings = round(baseline_5yr - improved_5yr, 1)
        optimized_savings = round(baseline_5yr - optimized_5yr, 1)
        
        return {
            'baseline': baseline_scenario,
            'improved': improved_scenario,
            'optimized': optimized_scenario,
            'potential_risk_reduction_improved_5yr': improved_savings,
            'potential_risk_reduction_optimized_5yr': optimized_savings,
            'current_overall_risk': round(overall_risk, 1)
        }

