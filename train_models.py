"""
Train AI models for the Smart Home Diagnosis System.
Run this script once before starting the Flask app.
"""
import os
import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression, LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, classification_report
from sklearn.pipeline import Pipeline

# Ensure models directory exists
os.makedirs("models", exist_ok=True)

# ---------------------------------------------------------------------------
# Synthetic Training Data
# ---------------------------------------------------------------------------
plumbing_texts = [
    "water leaking from the pipe under the sink",
    "bathroom tap is dripping continuously",
    "toilet is overflowing and not flushing properly",
    "pipe burst in the kitchen causing flooding",
    "water pressure is very low in all taps",
    "sewer smell coming from the drain",
    "blocked drain in the shower",
    "water heater is not working, no hot water",
    "leaking faucet in the bathroom",
    "toilet cistern fills slowly and keeps running",
    "kitchen sink drains very slowly",
    "pipe is making loud banging noises",
    "outdoor tap is broken and leaking",
    "water meter showing high usage without any apparent leaks",
    "washing machine connection is leaking",
    "garbage disposal is clogged",
    "main water supply line has a visible crack",
    "shower head is dripping after being shut off",
    "bathroom floor drain is completely blocked",
    "water backing up in the bathtub when using other fixtures",
    "sewage is backing up into the basement",
    "pipes are frozen and no water is coming out",
    "dishwasher is leaking water onto the floor",
    "water pressure fluctuates throughout the day",
    "there is a hissing sound from behind the wall suggesting a pipe leak",
]

electrical_texts = [
    "power outlet is not working",
    "circuit breaker keeps tripping repeatedly",
    "lights flickering throughout the house",
    "electrical sparks coming from the socket",
    "fuse box is buzzing and makes noise",
    "no electricity in one room",
    "switch gets hot when touched",
    "electrical burning smell from the panel",
    "outdoor lights stopped working suddenly",
    "ceiling fan is not turning on",
    "TV and other electronics keep losing power",
    "power outage only in part of the house",
    "socket has burn marks and smells burnt",
    "extension cord sparked when plugged in",
    "light switch has to be wiggled to work",
    "breaker trips immediately when AC is turned on",
    "wiring exposed behind the wall socket",
    "security camera stopped working, no power",
    "doorbell system completely dead",
    "electric meter making unusual clicking sounds",
    "bathroom GFCI outlet is tripping constantly",
    "grounding issues causing small shocks when touching appliances",
    "new appliance will not turn on in any outlet",
    "smart home hub lost all power and won't restart",
    "outdoor circuit worked until recently, now completely dead",
]

civil_texts = [
    "large crack appearing on the wall",
    "ceiling is cracking and pieces are falling",
    "wall has water stains and dampness",
    "roof is leaking during rain",
    "floor tiles are cracking and lifting",
    "plaster falling off the wall",
    "crack in the foundation of the house",
    "door frame is misaligned and door won't close",
    "window sill is rotting and crumbling",
    "balcony railing is loose and dangerous",
    "mold growing on the bedroom wall",
    "water seeping through the basement walls",
    "external wall paint is peeling and bulging",
    "structural beam has visible cracks",
    "concrete step at entrance is broken",
    "retaining wall is beginning to collapse",
    "chimney brickwork is crumbling",
    "roof tiles are displaced after heavy wind",
    "damp patch on the ceiling is growing",
    "wall corner is chipping and breaking off",
    "sunken area forming in the garden near the house",
    "large stain appearing on the ceiling after rain",
    "newly plastered wall is developing cracks",
    "external wall has a visible hole",
    "window frame has rotted through",
]

appliance_texts = [
    "refrigerator is not cooling properly",
    "washing machine stopped mid-cycle",
    "microwave oven is sparking inside",
    "air conditioner not blowing cold air",
    "dryer takes too long to dry clothes",
    "dishwasher leaves dishes dirty",
    "oven does not heat up to the set temperature",
    "refrigerator making loud grinding noise",
    "TV screen has gone black suddenly",
    "water dispenser on fridge stopped working",
    "air conditioner is leaking water indoors",
    "washing machine is vibrating excessively",
    "stove burner will not ignite",
    "water cooler is not working",
    "exhaust fan in kitchen stopped functioning",
    "freezer is over-freezing and icing up",
    "AC remote control has stopped working",
    "dryer belt snapped and drum not spinning",
    "dishwasher has error code flashing on display",
    "coffee machine is leaking from the bottom",
    "induction cooktop showing E1 error",
    "microwave turntable stopped rotating",
    "room heater is not producing heat",
    "vacuum cleaner motor is making burning smell",
    "food processor blade is stuck and won't spin",
]

carpentry_texts = [
    "wooden door is swollen and won't open",
    "cabinet door hinge is broken",
    "wardrobe shelf collapsed under weight",
    "wooden floor is creaking loudly",
    "kitchen cabinet drawers not sliding properly",
    "bed frame joint is loose and wobbling",
    "fence panel blown down by wind",
    "wooden window frame is rotted",
    "staircase handrail is broken",
    "deck boards are splintering and unsafe",
    "chair leg has broken off",
    "wardrobe door will not close properly",
    "attic hatch is stuck completely shut",
    "wooden gate latch is broken",
    "bookshelf screws have stripped and it's unstable",
    "old wooden door has a large crack through it",
    "kitchen island is wobbling on its base",
    "bathroom vanity cabinet base is rotting",
    "garden shed door is off its hinges",
    "hardwood floor plank has come loose",
    "skirting board has come away from the wall",
    "door stopper has fallen off",
    "window shutters are hanging loose",
    "custom shelving unit collapsed",
    "wooden pergola post is rotting at the base",
]

# Severity keywords patterns for augmentation
minor_phrases = ["slightly", "small", "minor", "little bit", "occasionally", "sometimes", "slow", "dripping"]
moderate_phrases = ["not working", "clogged", "blocked", "faulty", "broken", "keep", "repeatedly"]
critical_phrases = ["burst", "sparking", "flooding", "collapse", "dangerous", "emergency", "no power", "on fire", "overflowing", "structural", "falling", "burning smell", "exposed wiring", "sewage"]


def assign_severity_and_cost(text, category):
    text_lower = text.lower()
    if any(p in text_lower for p in critical_phrases):
        severity = "Critical"
    elif any(p in text_lower for p in moderate_phrases):
        severity = "Moderate"
    else:
        severity = "Minor"

    base_costs = {
        "Plumbing": (50, 150, 400),
        "Electrical": (60, 200, 600),
        "Civil": (100, 350, 1200),
        "Appliance": (40, 120, 350),
        "Carpentry": (30, 100, 300),
    }
    min_c, mod_c, crit_c = base_costs[category]
    noise = np.random.randint(-15, 15)
    if severity == "Minor":
        cost = min_c + noise
    elif severity == "Moderate":
        cost = mod_c + noise
    else:
        cost = crit_c + noise

    return severity, max(20, cost)


data = []
cat_map = {
    "Plumbing": plumbing_texts,
    "Electrical": electrical_texts,
    "Civil": civil_texts,
    "Appliance": appliance_texts,
    "Carpentry": carpentry_texts,
}

np.random.seed(42)
for category, texts in cat_map.items():
    for text in texts:
        severity, cost = assign_severity_and_cost(text, category)
        data.append({"text": text, "category": category, "severity": severity, "cost": cost})

# Augment with variations
augmented = []
for row in data:
    for _ in range(3):
        words = row["text"].split()
        # randomly drop 1-2 words to create variation
        n_drop = np.random.randint(0, 2)
        for _ in range(n_drop):
            if len(words) > 4:
                words.pop(np.random.randint(0, len(words)))
        augmented.append({
            "text": " ".join(words),
            "category": row["category"],
            "severity": row["severity"],
            "cost": row["cost"] + np.random.randint(-10, 10),
        })

data.extend(augmented)
df = pd.DataFrame(data)
df["cost"] = df["cost"].clip(lower=20)

print(f"Total training samples: {len(df)}")
print(df["category"].value_counts())
print(df["severity"].value_counts())

# ---------------------------------------------------------------------------
# Train TF-IDF Vectorizer
# ---------------------------------------------------------------------------
vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=3000, sublinear_tf=True)
X = vectorizer.fit_transform(df["text"])

# ---------------------------------------------------------------------------
# Train Category Classifier
# ---------------------------------------------------------------------------
X_train, X_test, y_cat_train, y_cat_test = train_test_split(
    X, df["category"], test_size=0.2, random_state=42, stratify=df["category"]
)
cat_model = LogisticRegression(max_iter=1000, C=5, random_state=42)
cat_model.fit(X_train, y_cat_train)
y_cat_pred = cat_model.predict(X_test)

print("\n=== Category Classification Report ===")
print(classification_report(y_cat_test, y_cat_pred))
print(f"Accuracy: {accuracy_score(y_cat_test, y_cat_pred):.4f}")

# ---------------------------------------------------------------------------
# Train Severity Classifier
# ---------------------------------------------------------------------------
X_train_s, X_test_s, y_sev_train, y_sev_test = train_test_split(
    X, df["severity"], test_size=0.2, random_state=42, stratify=df["severity"]
)
sev_model = LogisticRegression(max_iter=1000, C=3, random_state=42)
sev_model.fit(X_train_s, y_sev_train)
y_sev_pred = sev_model.predict(X_test_s)

print("\n=== Severity Classification Report ===")
print(classification_report(y_sev_test, y_sev_pred))
print(f"Accuracy: {accuracy_score(y_sev_test, y_sev_pred):.4f}")

# ---------------------------------------------------------------------------
# Train Cost Regressor
# ---------------------------------------------------------------------------
X_train_c, X_test_c, y_cost_train, y_cost_test = train_test_split(
    X, df["cost"], test_size=0.2, random_state=42
)
cost_model = LinearRegression()
cost_model.fit(X_train_c, y_cost_train)
y_cost_pred = cost_model.predict(X_test_c)
cost_mae = np.mean(np.abs(y_cost_test - y_cost_pred))
print(f"\n=== Cost Regression ===")
print(f"Mean Absolute Error: ${cost_mae:.2f}")

# ---------------------------------------------------------------------------
# Save models
# ---------------------------------------------------------------------------
joblib.dump(vectorizer, "models/vectorizer.pkl")
joblib.dump(cat_model, "models/category_model.pkl")
joblib.dump(sev_model, "models/severity_model.pkl")
joblib.dump(cost_model, "models/cost_model.pkl")
print("\n[OK] All models saved to models/ directory.")
