"""Tables II and III: operator counts and consolidation quality vs. two ground truths (NYC 311)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from factrepo.common import nyc, run, ev, RESULTS
from factrepo.evalgt import groupby_labels

CONFIGS = [('category_referent', dict(ref='ct_borough')),
           ('address_referent', dict(ref='ct_addr')),
           ('address_referent_reopen', dict(ref='ct_addr', reopen=True)),   # proposed configuration
           ('location_cell_reopen', dict(ref='ct_cell', reopen=True))]
KEYS = ('facts', 'reduction', 'ops', 'link_types', 'P', 'R', 'F1', 'agency_dup_warm_recall', 'nondup_merge_rate_warm',
        'late_after_close', 'residual_I1')

d = nyc(); print('records', len(d), d.created.min(), d.created.max())
res = {}
for N in (20000, 100000):
    s = d.iloc[:N].reset_index(drop=True)
    lab = groupby_labels(s)
    res[f'{N}_groupby_type_borough_day'] = dict(facts=len(set(lab)), reduction=100 * (1 - len(set(lab)) / N), **ev(s, lab))
    for name, kw in CONFIGS:
        R, lab, m = run(s, **kw)
        m['residual_I1'] = R.residual_I1() if name != 'category_referent' else None
        m.update(ev(s, lab)); res[f'{N}_{name}'] = m
        print(N, name, {k: m.get(k) for k in KEYS}, flush=True)
json.dump(res, open(os.path.join(RESULTS, 'nyc_main.json'), 'w'), indent=1, default=float)
