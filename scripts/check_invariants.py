"""Runtime verification of Theorem 1 and Lemmas 1-2 on the real streams (Section V-B of the paper).

For every configuration the stream is processed with Repo(check=True), which after EVERY
transition checks
  (I1) the fact changed by the transition matches no other active fact of its referent; the
       whole referent bucket is scanned, ignoring the lookback, so a failure of (A4) shows up here
  (I2) the evidence of every fact touched by the transition is contained in its successor
  (I3) the history timestamps appended by the transition are non-decreasing
  (I4) a fact that was closed becomes active only with strictly more evidence
  Lemma 1  |F_i| = n_I - m
and at the end of the stream (Repo.audit) that the evidence sets partition the records, that every
record lies in the evidence of its successor fact, that n_I + n_U equals the number of records, and
that no active pair matches (residual I1). It also compares the bounded candidate index (lookback
1,200) with an unbounded one.

Output: results/invariants.json
"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from factrepo.common import nyc, RESULTS
from factrepo.repo import Repo


def go(s, **kw):
    R = Repo(check=True, **kw); t = time.time()
    for i, r in enumerate(s.itertuples()): R.process(i, r)
    a = R.audit(); a['secs'] = time.time() - t; a['ops'] = dict(R.ops); a['link_types'] = dict(R.link_types)
    return R, a


out = {}
d = nyc()
CFG = [('address_referent_reopen', dict(ref='ct_addr', reopen=True), 100000),
       ('address_referent', dict(ref='ct_addr'), 100000),
       ('location_cell_reopen', dict(ref='ct_cell', reopen=True), 100000),
       ('category_referent', dict(ref='ct_borough'), 20000)]   # per-transition I1 scan of 6k-entry buckets is slow
for name, kw, N in CFG:
    s = d.iloc[:N].reset_index(drop=True)
    R, a = go(s, **kw)
    lab = R.labels(N)
    if name.startswith('address') or name.startswith('location'):
        R0 = Repo(lookback=0, **kw)
        for i, r in enumerate(s.itertuples()): R0.process(i, r)
        a['unbounded_lookback_identical_partition'] = bool(np.array_equal(lab, R0.labels(N)))
    out[f'nyc_{N}_{name}'] = a
    print(name, N, a, flush=True)

# Loghub streams (second stream type), same settings as Table VI
from factrepo.logs import REF, load_stream
for name in REF:
    s = load_stream(name)
    for tt_s in (60, 600):
        R, a = go(s, ref='ct', text='descriptor', theta_t_h=tt_s / 3600, close_mode='none')
        out[f'loghub_{name}_{tt_s}s'] = a
        print(name, tt_s, a, flush=True)

tot = dict(configurations=len(out), transitions=sum(a['records'] for a in out.values()),
           violations=sum(sum(a['violations_per_transition'].values()) for a in out.values()),
           residual_I1=sum(a['residual_I1'] for a in out.values()),
           all_end_checks_pass=all(a['evidence_is_partition'] and a['every_record_in_successor'] and a['history_monotone']
                                   and a['lemma1'] and a['inserts_plus_updates_eq_records'] and a['links_stored']
                                   for a in out.values()))
out['total'] = tot
print('TOTAL', tot)
json.dump(out, open(os.path.join(RESULTS, 'invariants.json'), 'w'), indent=1, default=float)
