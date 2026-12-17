"""
Real, from-scratch three-way extraction/classification experiment for Paper A,
replacing the inherited, unverifiable Table 3 numbers.

Design, stated explicitly to rule out label leakage and enable reproduction:

- LABEL: derived solely from the raw NYC 311 `complaint_type` field, grouped
  into 4 classes via a fixed, documented keyword mapping (see CLASS_RULES
  below). Records whose complaint_type does not match exactly one of the 4
  groups are dropped (this is a 4-class task by construction, matching the
  classes stated in the paper's Table 1).
- FEATURES: the free-text `resolution_description` field ONLY. An earlier
  version of this script also included `descriptor`, but a diagnostic check
  found `descriptor` takes only 173 unique values across 78,000 rows with
  100% purity against the derived label (i.e., it is itself a controlled
  NYC 311 sub-category field, a near-duplicate of complaint_type rather than
  free text), so it was dropped as a second leakage channel. `complaint_type`
  and `descriptor` are never used as model inputs.
- SPLIT: single stratified train/test split, 80/20, fixed random_state=42.
  The TF-IDF vectorizer and the rule-based keyword lists are both fixed
  before looking at the test set; nothing is tuned on the test data.
- METRICS: both macro-averaged and micro-averaged precision/recall/F1 are
  reported explicitly (the ambiguity flagged by reviewers), plus a full
  per-class breakdown, to remove any aggregation ambiguity.
"""
import io
import json
import re
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_recall_fscore_support, classification_report, confusion_matrix

RANDOM_STATE = 42
N_FETCH = 150000
DAYS_BACK = 400

# ---------------------------------------------------------------------------
# 1. Fetch real NYC 311 data (same public endpoint used throughout the paper)
# ---------------------------------------------------------------------------
def fetch_nyc_311(limit, days_back):
    end = datetime.utcnow()
    start = end - timedelta(days=days_back)
    start_iso = start.strftime("%Y-%m-%dT00:00:00.000")
    base = "https://data.cityofnewyork.us/resource/erm2-nwe9.csv"
    select_cols = ",".join([
        "unique_key", "created_date", "complaint_type", "descriptor",
        "resolution_description", "borough",
    ])
    url = (f"{base}?$select={select_cols}"
           f"&$where=created_date%20%3E=%20%27{start_iso}%27"
           f"&$order=created_date%20DESC&$limit={limit}")
    print("Downloading:", url[:110] + "...")
    return pd.read_csv(url)

print("Fetching real NYC 311 data...")
df = fetch_nyc_311(N_FETCH, DAYS_BACK)
print("Raw fetched shape:", df.shape)

for col in ["complaint_type", "descriptor", "resolution_description"]:
    df[col] = df[col].fillna("").astype(str)

# ---------------------------------------------------------------------------
# 2. Label construction: fixed, documented complaint_type -> class mapping.
#    This mapping is the ONLY place complaint_type is used; it never enters
#    the feature matrix.
# ---------------------------------------------------------------------------
CLASS_RULES = {
    "noise":        [r"\bnoise\b"],
    "parking":      [r"\bparking\b", r"\bblocked driveway\b", r"\bderelict vehicle"],
    "street_water": [r"\bwater\b", r"\bsewer\b", r"\bstreet cond", r"\bhighway cond", r"\bsidewalk\b"],
    "sanitation":   [r"\bsanitation\b", r"\bdirty condit", r"\bmissed collection\b", r"\blitter\b", r"\brecycling\b"],
}

def label_from_complaint_type(ct):
    ct_l = ct.lower()
    hits = [cls for cls, pats in CLASS_RULES.items() if any(re.search(p, ct_l) for p in pats)]
    return hits[0] if len(hits) == 1 else None  # drop ambiguous / non-matching rows

df["label"] = df["complaint_type"].apply(label_from_complaint_type)
before_filter = len(df)
df = df[df["label"].notna()].reset_index(drop=True)
print(f"Rows after 4-class filtering: {len(df)} / {before_filter}")
print("Class distribution:\n", df["label"].value_counts())

# ---------------------------------------------------------------------------
# 3. Features: free text ONLY (descriptor + resolution_description).
#    complaint_type is intentionally excluded.
# ---------------------------------------------------------------------------
df["text"] = df["resolution_description"].str.strip().str.lower()
df = df[df["text"].str.len() > 0].reset_index(drop=True)
print("Rows after dropping empty text:", len(df))
df.to_csv("classification_labeled_data.csv", index=False)

X_train, X_test, y_train, y_test = train_test_split(
    df["text"], df["label"], test_size=0.2, random_state=RANDOM_STATE, stratify=df["label"]
)
print(f"Train: {len(X_train)}  Test: {len(X_test)}")

CLASSES = sorted(df["label"].unique())

# ---------------------------------------------------------------------------
# 4a. Rule-based baseline: keyword lists checked against the SAME free text
#     used as features (never against complaint_type). Ties/no-hits fall
#     back to the majority class computed from the TRAIN split only.
# ---------------------------------------------------------------------------
RULE_KEYWORDS = {
    "noise":        ["noise", "loud", "music", "party", "barking"],
    "parking":      ["parking", "vehicle", "car ", "driveway", "double park"],
    "street_water": ["water", "leak", "hydrant", "pothole", "street", "sewer", "highway", "sidewalk"],
    "sanitation":   ["sanitation", "trash", "garbage", "litter", "dirty", "collection", "recycl"],
}
majority_class_train = y_train.value_counts().idxmax()

def rule_predict_one(text):
    scores = {cls: sum(kw in text for kw in kws) for cls, kws in RULE_KEYWORDS.items()}
    best = max(scores.values())
    if best == 0:
        return None  # no keyword fired
    winners = [c for c, s in scores.items() if s == best]
    return winners[0] if len(winners) == 1 else None  # tie -> no confident rule prediction

def rule_predict(texts):
    preds = [rule_predict_one(t) for t in texts]
    return [p if p is not None else majority_class_train for p in preds], [p is not None for p in preds]

rule_preds_test, _ = rule_predict(X_test)

# ---------------------------------------------------------------------------
# 4b. TF-IDF + Logistic Regression, fit on train only.
# ---------------------------------------------------------------------------
vectorizer = TfidfVectorizer(max_features=20000, ngram_range=(1, 2), min_df=2)
Xtr = vectorizer.fit_transform(X_train)
Xte = vectorizer.transform(X_test)
clf = LogisticRegression(max_iter=2000, random_state=RANDOM_STATE, n_jobs=-1)
clf.fit(Xtr, y_train)
lr_preds_test = clf.predict(Xte)

# ---------------------------------------------------------------------------
# 4c. Hybrid: rule-based fast path when a keyword confidently fires,
#     TF-IDF+LR fallback otherwise. Documented, deterministic, reproducible.
# ---------------------------------------------------------------------------
rule_preds_raw_test, rule_fired_test = rule_predict(X_test)
hybrid_preds_test = [
    rule_preds_raw_test[i] if rule_fired_test[i] else lr_preds_test[i]
    for i in range(len(X_test))
]
rule_fire_rate = float(np.mean(rule_fired_test))
print(f"Rule fired (confident keyword match) on {rule_fire_rate*100:.1f}% of test set")

# ---------------------------------------------------------------------------
# 5. Metrics: macro AND micro, plus per-class, for all three methods.
# ---------------------------------------------------------------------------
def eval_method(name, preds):
    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(y_test, preds, average="macro", zero_division=0)
    micro_p, micro_r, micro_f1, _ = precision_recall_fscore_support(y_test, preds, average="micro", zero_division=0)
    per_class = classification_report(y_test, preds, labels=CLASSES, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_test, preds, labels=CLASSES).tolist()
    return {
        "method": name,
        "macro_precision": round(macro_p, 4), "macro_recall": round(macro_r, 4), "macro_f1": round(macro_f1, 4),
        "micro_precision": round(micro_p, 4), "micro_recall": round(micro_r, 4), "micro_f1": round(micro_f1, 4),
        "per_class": {c: {k: round(v, 4) for k, v in per_class[c].items()} for c in CLASSES},
        "confusion_matrix": cm,
    }

results = [
    eval_method("Rule-based", rule_preds_test),
    eval_method("TF-IDF + Logistic Regression", lr_preds_test),
    eval_method("Proposed hybrid", hybrid_preds_test),
]

for r in results:
    print(f"\n{r['method']}: macro P/R/F1 = {r['macro_precision']}/{r['macro_recall']}/{r['macro_f1']}  "
          f"micro P/R/F1 = {r['micro_precision']}/{r['micro_recall']}/{r['micro_f1']}")

with open("classification_results.json", "w") as fh:
    json.dump({
        "random_state": RANDOM_STATE,
        "n_fetched": int(before_filter),
        "n_after_4class_filter": int(len(df)),
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "classes": CLASSES,
        "class_distribution": df["label"].value_counts().to_dict(),
        "rule_fire_rate_test": round(rule_fire_rate, 4),
        "results": results,
    }, fh, indent=2)

print("\nSaved classification_results.json")
