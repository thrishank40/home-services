"""
AI Prediction Module - loaded once at server startup for performance.
Enhanced with repair time estimation, technician prediction, maintenance tips,
and alternative suggestions.
"""
import os
import re
import random
import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer

MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

# Load models at module import time (singleton pattern)
_vectorizer = None
_cat_model = None
_sev_model = None
_cost_model = None


def _load_models():
    global _vectorizer, _cat_model, _sev_model, _cost_model
    _vectorizer = joblib.load(os.path.join(MODEL_DIR, "vectorizer.pkl"))
    _cat_model = joblib.load(os.path.join(MODEL_DIR, "category_model.pkl"))
    _sev_model = joblib.load(os.path.join(MODEL_DIR, "severity_model.pkl"))
    _cost_model = joblib.load(os.path.join(MODEL_DIR, "cost_model.pkl"))


_load_models()

# Category-specific advice
SAFETY_ADVICE = {
    "Plumbing": {
        "Critical": "🚨 EMERGENCY: Shut off the main water supply valve immediately! Avoid contact with water if electrical appliances are nearby. Call a professional plumber right away.",
        "Moderate": "⚠️ CAUTION: Avoid using the affected fixtures. Place buckets to contain water and turn off water supply to the affected area. Book a plumber soon.",
        "Minor": "💡 TIP: Monitor the issue regularly. You may use plumber's tape as a temporary fix. Schedule maintenance within the next few days.",
    },
    "Electrical": {
        "Critical": "🚨 EMERGENCY: Turn off the main circuit breaker immediately! Do NOT touch any exposed wires. Evacuate if there is a burning smell or smoke. Call an emergency electrician NOW.",
        "Moderate": "⚠️ CAUTION: Stop using the affected outlet/switch. Do not overload circuits. Avoid DIY electrical repairs. Book a licensed electrician promptly.",
        "Minor": "💡 TIP: Reduce load on the circuit. Use a surge protector. Schedule an electrical inspection at your earliest convenience.",
    },
    "Civil": {
        "Critical": "🚨 EMERGENCY: Evacuate the affected area immediately if the structure appears unstable! Do not attempt repairs yourself. Contact a structural engineer and local authorities.",
        "Moderate": "⚠️ CAUTION: Avoid putting weight or stress on the affected area. Keep the area dry. Book a civil contractor for assessment.",
        "Minor": "💡 TIP: Monitor the crack/damage for growth. Apply sealant for minor surface cracks. Schedule a professional inspection.",
    },
    "Appliance": {
        "Critical": "🚨 EMERGENCY: Unplug the appliance immediately! If sparking or burning, move away and call emergency services if needed. Do not attempt to repair live appliances.",
        "Moderate": "⚠️ CAUTION: Stop using the appliance. Unplug from the power source. Check warranty status before booking a repair.",
        "Minor": "💡 TIP: Clean filters and check power connections. Refer to the manual for troubleshooting. Book a service check if issue persists.",
    },
    "Carpentry": {
        "Critical": "🚨 EMERGENCY: Cordon off the damaged structure (e.g., railing, beam) to prevent accidents. Do not use until repaired. Book a carpenter immediately.",
        "Moderate": "⚠️ CAUTION: Avoid putting load or stress on damaged woodwork. Secure loose parts temporarily with rope or tape.",
        "Minor": "💡 TIP: Tighten screws and apply wood adhesive for minor repairs. Schedule professional servicing to prevent further damage.",
    },
}

# Keywords that are important per category for explainability
CATEGORY_KEYWORDS = {
    "Plumbing": ["leak", "pipe", "water", "drain", "flush", "tap", "sewage", "faucet", "clog", "burst", "overflow", "toilet", "sink", "shower", "valve"],
    "Electrical": ["power", "outlet", "circuit", "breaker", "switch", "light", "spark", "wire", "electric", "fuse", "voltage", "socket", "current", "panel", "tripping"],
    "Civil": ["crack", "wall", "ceiling", "roof", "foundation", "damp", "mold", "plaster", "structural", "leak", "moisture", "tile", "floor", "concrete"],
    "Appliance": ["refrigerator", "washing", "machine", "microwave", "oven", "dryer", "dishwasher", "AC", "air", "conditioner", "fan", "heater", "cooler", "appliance"],
    "Carpentry": ["door", "wood", "cabinet", "hinge", "drawer", "shelf", "floor", "creak", "fence", "wardrobe", "furniture", "broken", "loose", "stuck"],
}

# Estimated repair times (hours) by category and severity
REPAIR_TIMES = {
    "Plumbing": {"Minor": "1-2 hours", "Moderate": "2-4 hours", "Critical": "4-8 hours"},
    "Electrical": {"Minor": "1-2 hours", "Moderate": "2-5 hours", "Critical": "4-10 hours"},
    "Civil": {"Minor": "2-4 hours", "Moderate": "1-3 days", "Critical": "3-7 days"},
    "Appliance": {"Minor": "30 min-1 hour", "Moderate": "1-3 hours", "Critical": "2-6 hours"},
    "Carpentry": {"Minor": "1-2 hours", "Moderate": "2-5 hours", "Critical": "1-3 days"},
}

# Technician type predictions
TECHNICIAN_TYPES = {
    "Plumbing": {"Minor": "Junior Plumber", "Moderate": "Licensed Plumber", "Critical": "Master Plumber + Assistant"},
    "Electrical": {"Minor": "Electrician", "Moderate": "Licensed Electrician", "Critical": "Master Electrician + Safety Inspector"},
    "Civil": {"Minor": "Mason", "Moderate": "Civil Contractor", "Critical": "Structural Engineer + Contractor Team"},
    "Appliance": {"Minor": "Service Technician", "Moderate": "Certified Technician", "Critical": "Brand Specialist + Electrician"},
    "Carpentry": {"Minor": "Carpenter", "Moderate": "Skilled Carpenter", "Critical": "Master Carpenter + Structural Specialist"},
}

# Preventive maintenance tips
MAINTENANCE_TIPS = {
    "Plumbing": [
        "Check for leaks under sinks monthly",
        "Clean drain strainers weekly to prevent clogs",
        "Inspect water heater annually for sediment buildup",
        "Test shut-off valves every 6 months to prevent seizing",
        "Insulate exposed pipes before winter to prevent freezing",
    ],
    "Electrical": [
        "Test GFCI outlets monthly using the test/reset buttons",
        "Replace flickering bulbs promptly to prevent fixture damage",
        "Schedule an electrical panel inspection every 3-5 years",
        "Avoid daisy-chaining power strips and extension cords",
        "Replace old aluminium wiring with copper for safety",
    ],
    "Civil": [
        "Inspect the roof and gutters before and after monsoon season",
        "Seal minor cracks immediately to prevent moisture intrusion",
        "Apply waterproof coating to external walls every 2-3 years",
        "Check for damp spots around windows and bathrooms regularly",
        "Maintain proper drainage around the foundation perimeter",
    ],
    "Appliance": [
        "Clean refrigerator condenser coils every 6 months",
        "Descale washing machine monthly with vinegar",
        "Replace AC filters every 1-2 months during heavy use",
        "Clean microwave interior weekly to prevent buildup",
        "Schedule annual servicing for all major appliances",
    ],
    "Carpentry": [
        "Oil door hinges every 3 months to prevent squeaking",
        "Check and tighten loose screws on furniture seasonally",
        "Apply wood polish or varnish annually to prevent drying",
        "Keep wooden surfaces away from prolonged moisture exposure",
        "Inspect termite-prone areas annually and treat preventively",
    ],
}

# Seasonal care tips
SEASONAL_TIPS = {
    "Summer": [
        "Service your air conditioner before peak summer",
        "Check ceiling fans for wobble and clean blades",
        "Inspect and clean exhaust fans in kitchen and bathrooms",
        "Apply UV-protective coating to external wooden structures",
    ],
    "Monsoon": [
        "Check roof and terrace for leaks before rain season",
        "Ensure proper drainage and clean all drain covers",
        "Apply waterproofing sealant to vulnerable walls",
        "Inspect electrical panels for moisture damage",
    ],
    "Winter": [
        "Insulate exposed water pipes to prevent freezing",
        "Service water heaters and geysers before cold season",
        "Check window seals for drafts and apply weatherstripping",
        "Test all heating appliances before use",
    ],
    "General": [
        "Schedule annual home maintenance inspection",
        "Keep a home maintenance calendar and stick to it",
        "Build an emergency repair kit with basic tools",
        "Maintain contact details of trusted service professionals",
    ],
}

# Alternative repair suggestions
ALTERNATIVE_SUGGESTIONS = {
    "Plumbing": {
        "Minor": ["Apply plumber's tape as a temporary seal", "Use a plunger for minor drain clogs", "Try a baking soda + vinegar drain cleaner"],
        "Moderate": ["Replace the affected washer or O-ring", "Use a pipe clamp as a temporary fix", "Consider upgrading to PVC pipes"],
        "Critical": ["Shut off main water valve immediately", "Call emergency plumber within 1 hour", "Consider complete pipe replacement"],
    },
    "Electrical": {
        "Minor": ["Replace the light switch or outlet yourself (if qualified)", "Try a different circuit to isolate the issue", "Install a surge protector"],
        "Moderate": ["Reset the circuit breaker and monitor", "Replace the damaged outlet or switch", "Consider upgrading the electrical panel"],
        "Critical": ["Evacuate immediately if sparking or fire", "Call emergency electrician", "Consider full rewiring if system is old"],
    },
    "Civil": {
        "Minor": ["Apply crack filler or sealant", "Repaint the affected area after sealing", "Monitor the crack over the next month"],
        "Moderate": ["Apply waterproof membrane coating", "Install proper drainage if dampness related", "Consider re-plastering the affected area"],
        "Critical": ["Evacuate the room if structural concern", "Get a structural engineer assessment", "Consider temporary shoring for safety"],
    },
    "Appliance": {
        "Minor": ["Clean filters and vents thoroughly", "Reset the appliance to factory settings", "Check the user manual for troubleshooting"],
        "Moderate": ["Check warranty and contact manufacturer", "Replace the most commonly failing part", "Consider a professional diagnostic check"],
        "Critical": ["Stop using the appliance immediately", "Check if replacement is more cost-effective", "Contact brand service center directly"],
    },
    "Carpentry": {
        "Minor": ["Apply wood glue and clamp overnight", "Tighten screws and add wood filler", "Sand and re-varnish the surface"],
        "Moderate": ["Replace the damaged section of wood", "Reinforce with metal brackets", "Consider a replacement part from the manufacturer"],
        "Critical": ["Do not use the structure until repaired", "Get a professional assessment", "Consider complete replacement of the unit"],
    },
}


def extract_keywords(text, predicted_category):
    """Extract keywords from user text that match predicted category vocabulary."""
    words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
    category_kws = set(CATEGORY_KEYWORDS.get(predicted_category, []))

    # Also check top TF-IDF features for the predicted category
    feature_names = np.array(_vectorizer.get_feature_names_out())
    cat_idx = list(_cat_model.classes_).index(predicted_category)
    top_feature_indices = np.argsort(_cat_model.coef_[cat_idx])[-20:]
    top_features = set(feature_names[top_feature_indices])

    all_important = category_kws | top_features
    matched = [w for w in words if w in all_important]

    # Deduplicate while preserving order
    seen = set()
    unique_matched = []
    for w in matched:
        if w not in seen:
            seen.add(w)
            unique_matched.append(w)
    return unique_matched[:8]


def _get_current_season():
    """Determine the current season based on month."""
    import datetime
    month = datetime.datetime.now().month
    if month in (3, 4, 5):
        return "Summer"
    elif month in (6, 7, 8, 9):
        return "Monsoon"
    elif month in (10, 11, 12, 1, 2):
        return "Winter"
    return "General"


def predict(text):
    """
    Run the full AI prediction pipeline on a user's issue description.
    Returns a dict with category, severity, cost, confidence, keywords, advice,
    repair time, technician type, maintenance tips, seasonal tips, and alternatives.
    """
    if not text or len(text.strip()) < 5:
        raise ValueError("Input text is too short.")

    text = text.strip()
    X = _vectorizer.transform([text])

    # Category prediction + confidence
    cat_probs = _cat_model.predict_proba(X)[0]
    cat_idx = int(np.argmax(cat_probs))
    category = _cat_model.classes_[cat_idx]
    confidence = round(float(cat_probs[cat_idx]) * 100, 1)

    # Severity prediction
    severity = _sev_model.predict(X)[0]
    sev_probs = _sev_model.predict_proba(X)[0]
    sev_confidence = round(float(np.max(sev_probs)) * 100, 1)

    # Cost estimation (clamp to realistic range)
    raw_cost = float(_cost_model.predict(X)[0])
    estimated_cost = round(max(20.0, min(raw_cost, 3000.0)), 2)

    # Keyword extraction (explainability)
    keywords = extract_keywords(text, category)

    # Safety advice
    advice = SAFETY_ADVICE.get(category, {}).get(severity, "Please consult a professional for assistance.")

    # All category probabilities for display
    cat_distribution = {
        cls: round(float(prob) * 100, 1)
        for cls, prob in zip(_cat_model.classes_, cat_probs)
    }

    # Enhanced features
    repair_time = REPAIR_TIMES.get(category, {}).get(severity, "2-4 hours")
    technician_type = TECHNICIAN_TYPES.get(category, {}).get(severity, "General Technician")
    maintenance_tips = random.sample(MAINTENANCE_TIPS.get(category, []), min(3, len(MAINTENANCE_TIPS.get(category, []))))

    current_season = _get_current_season()
    seasonal_tips = random.sample(SEASONAL_TIPS.get(current_season, SEASONAL_TIPS["General"]), min(2, len(SEASONAL_TIPS.get(current_season, SEASONAL_TIPS["General"]))))

    alternatives = ALTERNATIVE_SUGGESTIONS.get(category, {}).get(severity, [])

    return {
        "category": category,
        "severity": severity,
        "estimated_cost": estimated_cost,
        "confidence": confidence,
        "sev_confidence": sev_confidence,
        "keywords": keywords,
        "advice": advice,
        "cat_distribution": cat_distribution,
        # Enhanced fields
        "repair_time": repair_time,
        "technician_type": technician_type,
        "maintenance_tips": maintenance_tips,
        "seasonal_tips": seasonal_tips,
        "alternative_suggestions": alternatives,
    }
