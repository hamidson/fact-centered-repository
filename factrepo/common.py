import os, time
import numpy as np, pandas as pd
from .repo import Repo
from .evalgt import evaluate
DATA = os.environ.get('DATA_DIR', 'data')
RESULTS = os.environ.get('RESULTS_DIR', 'results')
os.makedirs(RESULTS, exist_ok=True)

def nyc():
    from .load import load_nyc
    return load_nyc([os.path.join(DATA, 'nyc_0.csv'), os.path.join(DATA, 'nyc_50000.csv')])

def run(s, **kw):
    """Stream the records of DataFrame s through Algorithm 3; return repo, fact labels, metrics."""
    R = Repo(**kw); t = time.time()
    for i, r in enumerate(s.itertuples()): R.process(i, r)
    el = time.time() - t
    lab = R.labels(len(s)); nf = len(set(lab))
    return R, lab, dict(facts=nf, reduction=100 * (1 - nf / len(s)), ops=dict(R.ops), secs=el,
                        rps=len(s) / el, late_after_close=R.late_after_close,
                        link_types=dict(R.link_types), stat=dict(R.stat))

def ev(s, lab):
    """Silver-standard pairwise P/R/F1 plus agency-confirmed duplicate recall (72 h warm-up)."""
    e = evaluate(s, lab)
    warm = (s.created >= s.created.min() + pd.Timedelta(hours=72)).values
    first = {}; merged = np.zeros(len(s), bool)
    for i, l in enumerate(lab):
        if l in first: merged[i] = True
        else: first[l] = i
    dup = s.agency_dup.values & warm
    e['agency_dup_warm_n'] = int(dup.sum())
    e['agency_dup_warm_recall'] = float(merged[dup].mean()) if dup.sum() else None
    other = (~s.agency_dup.values) & warm
    e['nondup_merge_rate_warm'] = float(merged[other].mean()) if other.sum() else None
    return e
