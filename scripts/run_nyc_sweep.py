"""Threshold sensitivity (theta_m x theta_t) and scalability prefixes (Fig. 2), NYC 311.
The scalability entries also record the work counters behind the complexity analysis
(Section V-C): candidate-index entries scanned, match evaluations and merge-closure
iterations per record, and the largest referent bucket."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from factrepo.common import nyc, run, ev, RESULTS

d = nyc(); s = d.iloc[:100000].reset_index(drop=True)
sweep = []
for tm in (0.30, 0.45, 0.60, 0.75):
    for tt in (24, 72, 168):
        R, lab, m = run(s, ref='ct_addr', reopen=True, theta_m=tm, theta_t_h=tt); m.update(ev(s, lab))
        sweep.append(dict(theta_m=tm, theta_t_h=tt, **{k: m[k] for k in ('facts', 'reduction', 'P', 'R', 'F1',
                     'agency_dup_warm_recall', 'nondup_merge_rate_warm', 'late_after_close')}))
        print(sweep[-1], flush=True)
scal = []
for N in (5000, 10000, 20000, 50000, 100000):
    for name, kw in (('address_referent_reopen', dict(ref='ct_addr', reopen=True)), ('category_referent', dict(ref='ct_borough'))):
        best = None
        for _ in range(3):  # best of three timing runs
            R, lab, m = run(d.iloc[:N].reset_index(drop=True), **kw)
            best = m if best is None or m['secs'] < best['secs'] else best
        st = best['stat']
        scal.append(dict(N=N, config=name, reduction=best['reduction'], secs=best['secs'], rps=best['rps'],
                         scanned_per_record=st['scanned'] / N, match_per_record=st['match'] / N,
                         closure_iters_per_record=st.get('closure_iters', 0) / N, max_bucket=st['max_bucket']))
        print(scal[-1], flush=True)
json.dump(dict(sweep=sweep, scalability=scal), open(os.path.join(RESULTS, 'nyc_sweep_scalability.json'), 'w'), indent=1, default=float)
