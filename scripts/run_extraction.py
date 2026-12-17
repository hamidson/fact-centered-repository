"""Table IV: three-way extraction comparison on NYC 311 (rule-based, TF-IDF + LR, proposed hybrid).

This is the protocol of the original experiment script (kept verbatim in
scripts/original/classification_experiment.py), run on the frozen labeled data set
that script produced, for the three seeds reported in the paper (42, 7, 123).

Protocol (Section VI-C of the paper):
  label    derived only from complaint_type through the fixed CLASS_RULES mapping;
           records matching zero or several classes are dropped
  input    resolution_description only (lower-cased); descriptor and complaint_type are
           never model inputs (descriptor has 173 values, 100% pure w.r.t. the label: leakage)
  split    stratified 80/20 with random_state = seed
  rule     fixed keyword lists, majority class of the training split when no keyword fires
           or when two classes tie
  TF-IDF   unigrams + bigrams, max_features 20,000, min_df 2; logistic regression, max_iter 2000
  hybrid   rule label when a keyword fires confidently, TF-IDF + LR label otherwise
The vectorizer and the keyword lists are fixed before any test-set evaluation.

Data: frozen/table4_labeled.csv.gz (72,607 rows), written by the original script from the
150,000 newest requests fetched in September 2026. Pass --refetch to rebuild it from the API
with the original query; a refetch returns newer requests and therefore different numbers.

Outputs: results/table4_extraction.json (per seed, mean, std, per class, confusion matrices,
McNemar test hybrid vs. LR), results/table4_extraction_summary.csv,
results/table4_predictions_seed42.csv (per-record predictions on the seed-42 test split).
"""
import argparse, gzip, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.environ.get('RESULTS_DIR', os.path.join(ROOT, 'results'))
FROZEN = os.path.join(ROOT, 'frozen', 'table4_labeled.csv.gz')
SEEDS = (42, 7, 123)

CLASS_RULES = {
    "noise":        [r"\bnoise\b"],
    "parking":      [r"\bparking\b", r"\bblocked driveway\b", r"\bderelict vehicle"],
    "street_water": [r"\bwater\b", r"\bsewer\b", r"\bstreet cond", r"\bhighway cond", r"\bsidewalk\b"],
    "sanitation":   [r"\bsanitation\b", r"\bdirty condit", r"\bmissed collection\b", r"\blitter\b", r"\brecycling\b"],
}
RULE_KEYWORDS = {
    "noise":        ["noise", "loud", "music", "party", "barking"],
    "parking":      ["parking", "vehicle", "car ", "driveway", "double park"],
    "street_water": ["water", "leak", "hydrant", "pothole", "street", "sewer", "highway", "sidewalk"],
    "sanitation":   ["sanitation", "trash", "garbage", "litter", "dirty", "collection", "recycl"],
}


def label_from_complaint_type(ct):
    ct = ct.lower()
    hits = [c for c, pats in CLASS_RULES.items() if any(re.search(p, ct) for p in pats)]
    return hits[0] if len(hits) == 1 else None


def refetch(limit=150000, days_back=400):
    """The original query: newest `limit` requests created in the last `days_back` days."""
    from datetime import datetime, timedelta
    start = (datetime.utcnow() - timedelta(days=days_back)).strftime("%Y-%m-%dT00:00:00.000")
    url = ("https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$select=unique_key,created_date,"
           "complaint_type,descriptor,resolution_description,borough"
           f"&$where=created_date%20%3E=%20%27{start}%27&$order=created_date%20DESC&$limit={limit}")
    df = pd.read_csv(url)
    n_fetched = len(df)
    for c in ("complaint_type", "descriptor", "resolution_description"):
        df[c] = df[c].fillna("").astype(str)
    df["label"] = df.complaint_type.apply(label_from_complaint_type)
    df = df[df.label.notna()].reset_index(drop=True)
    n_4class = len(df)
    df["text"] = df.resolution_description.str.strip().str.lower()
    df = df[df.text.str.len() > 0].reset_index(drop=True)
    return df, n_fetched, n_4class


def rule_one(text):
    scores = {c: sum(k in text for k in kws) for c, kws in RULE_KEYWORDS.items()}
    best = max(scores.values())
    if best == 0:
        return None
    win = [c for c, s in scores.items() if s == best]
    return win[0] if len(win) == 1 else None


def metrics(y, p, classes):
    out = {}
    for avg in ("macro", "micro"):
        P, R, F, _ = precision_recall_fscore_support(y, p, average=avg, zero_division=0)
        out.update({f"{avg}_precision": P, f"{avg}_recall": R, f"{avg}_f1": F})
    rep = classification_report(y, p, labels=classes, output_dict=True, zero_division=0)
    out["per_class"] = {c: {k: rep[c][k] for k in ("precision", "recall", "f1-score", "support")} for c in classes}
    out["confusion_matrix"] = confusion_matrix(y, p, labels=classes).tolist()
    return out


def mcnemar(y, a, b):
    """Continuity-corrected McNemar test on paired correctness of a and b (chi-square, 1 df)."""
    from math import erfc, sqrt
    ca, cb = (np.asarray(a) == y), (np.asarray(b) == y)
    n01, n10 = int((ca & ~cb).sum()), int((~ca & cb).sum())
    stat = (abs(n01 - n10) - 1) ** 2 / (n01 + n10) if n01 + n10 else 0.0
    return dict(a_correct_b_wrong=n01, a_wrong_b_correct=n10, chi2=stat, p_value=erfc(sqrt(stat / 2)))


def run_seed(df, seed, classes):
    Xtr, Xte, ytr, yte = train_test_split(df.text, df.label, test_size=0.2, random_state=seed, stratify=df.label)
    yte = yte.values
    majority = ytr.value_counts().idxmax()
    raw = [rule_one(t) for t in Xte]
    fired = np.array([r is not None for r in raw])
    rule = np.array([r if r is not None else majority for r in raw])
    vec = TfidfVectorizer(max_features=20000, ngram_range=(1, 2), min_df=2)
    clf = LogisticRegression(max_iter=2000, random_state=seed, n_jobs=-1)
    clf.fit(vec.fit_transform(Xtr), ytr)
    lr = clf.predict(vec.transform(Xte))
    hyb = np.where(fired, rule, lr)
    res = dict(seed=seed, n_train=len(Xtr), n_test=len(Xte), majority_class_train=majority,
               rule_fire_rate_test=float(fired.mean()),
               # where the rule fires, how often is each component right?
               on_fired=dict(n=int(fired.sum()), rule_acc=float((rule[fired] == yte[fired]).mean()),
                             lr_acc=float((lr[fired] == yte[fired]).mean())),
               methods={"Rule-based": metrics(yte, rule, classes),
                        "TF-IDF + logistic regression": metrics(yte, lr, classes),
                        "Proposed hybrid": metrics(yte, hyb, classes)},
               mcnemar_lr_vs_hybrid=mcnemar(yte, lr, hyb))
    preds = pd.DataFrame(dict(unique_key=df.loc[Xte.index, "unique_key"].values, label=yte, rule=rule,
                              rule_fired=fired, tfidf_lr=lr, hybrid=hyb))
    return res, preds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refetch", action="store_true", help="rebuild the data set from the API (newer data)")
    a = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    if a.refetch:
        df, n_fetched, n_4class = refetch()
    else:
        df = pd.read_csv(FROZEN, dtype={"unique_key": str}, keep_default_na=False)
        # the original run fetched 150,000 records; its JSON overwrote the 4-class count with the
        # post-text-filter count, so the 4-class count (78,000 in the paper) is not machine-recorded
        n_fetched, n_4class = 150000, None
    classes = sorted(df.label.unique())
    runs, preds42 = [], None
    for seed in SEEDS:
        r, p = run_seed(df, seed, classes)
        runs.append(r)
        if seed == 42:
            preds42 = p
        print(seed, {m: round(v["macro_f1"], 4) for m, v in r["methods"].items()},
              "fire", round(r["rule_fire_rate_test"], 4), flush=True)
    summary = []
    for m in runs[0]["methods"]:
        row = {"method": m}
        for k in ("macro_precision", "macro_recall", "macro_f1", "micro_f1"):
            v = np.array([r["methods"][m][k] for r in runs])
            row[k + "_mean"], row[k + "_std"] = float(v.mean()), float(v.std(ddof=1))
            for r, x in zip(runs, v):
                row[f"{k}_seed{r['seed']}"] = float(x)
        summary.append(row)
    out = dict(data="refetched" if a.refetch else "frozen/table4_labeled.csv.gz", n_fetched=n_fetched,
               n_4class=n_4class, n_with_text=len(df), class_distribution=df.label.value_counts().to_dict(),
               created_range=[df.created_date.min(), df.created_date.max()], seeds=list(SEEDS),
               summary=summary, runs=runs)
    json.dump(out, open(os.path.join(RESULTS, "table4_extraction.json"), "w"), indent=1, default=str)
    pd.DataFrame(summary).to_csv(os.path.join(RESULTS, "table4_extraction_summary.csv"), index=False, float_format="%.4f")
    preds42.to_csv(os.path.join(RESULTS, "table4_predictions_seed42.csv"), index=False)
    for row in summary:
        print(f"{row['method']:30s} P {row['macro_precision_mean']:.3f}  R {row['macro_recall_mean']:.3f}  "
              f"F1 {row['macro_f1_mean']:.3f}  (std F1 {row['macro_f1_std']:.4f})")


if __name__ == "__main__":
    main()
