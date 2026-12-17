"""Check every experimental number stated in the camera-ready paper against results/ (rounded as printed).
Throughput and run time (Section VI-D: 17,200-26,900 records/s, 5.8 s, 4,000 records/s) depend on the
machine (paper: one 2.1 GHz Xeon core) and are not checked. Output: results/paper_numbers_check.csv"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from factrepo.common import RESULTS

J = lambda n: json.load(open(os.path.join(RESULTS, n)))
m, sw, lg, t4, inv = J('nyc_main.json'), J('nyc_sweep_scalability.json'), J('loghub.json'), J('table4_extraction.json'), J('invariants.json')
A = m['100000_address_referent_reopen']; A2 = m['20000_address_referent_reopen']
from decimal import Decimal, ROUND_HALF_UP
hu = lambda x, d: float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))
pct = lambda x: hu(x, 1); r3 = lambda x: hu(x, 3)   # rounded half up, as printed in the paper
rows = []


def chk(where, claim, paper, value):
    rows.append(dict(where=where, claim=claim, paper=paper, computed=value, ok=str(paper) == str(value)))


# Table II
for N, r in ((20000, A2), (100000, A)):
    chk('Table II', f'facts N={N}', {20000: 16052, 100000: 74400}[N], r['facts'])
    for op, v20, v100 in (('I', 18526, 88725), ('M', 2474, 14325), ('U', 1474, 11275), ('C', 10070, 63609)):
        chk('Table II', f'{op} N={N}', v20 if N == 20000 else v100, r['ops'][op])
    chk('Table II', f'evidentiary links N={N}', 19762 if N == 20000 else 98684, r['link_types']['evidence'])
    chk('Table II', f'reduction N={N}', 19.74 if N == 20000 else 25.60, round(r['reduction'], 2))
chk('VI-B text', 'related links N=100000', 10200, A['link_types']['related'])
chk('VI-B text', 'I + U = N', 100000, A['ops']['I'] + A['ops']['U'])
# Table III
T3 = [('groupby_type_borough_day', 94.8, 0.022, 0.977, 0.947), ('category_referent', 88.8, 0.019, 0.980, 0.897),
      ('address_referent', 14.3, 0.264, 0.683, 0.133), ('address_referent_reopen', 25.6, 0.942, 0.731, 0.258),
      ('location_cell_reopen', 27.7, 0.871, 0.675, 0.285)]
for k, red, f1, dup, oth in T3:
    r = m[f'100000_{k}']
    chk('Table III', f'{k} reduction', red, pct(r['reduction'])); chk('Table III', f'{k} silver F1', f1, r3(r['F1']))
    chk('Table III', f'{k} confirmed dup merged', dup, r3(r['agency_dup_warm_recall']))
    chk('Table III', f'{k} other merged', oth, r3(r['nondup_merge_rate_warm']))
chk('VI-B', 'agency duplicate marks', 2855, A['agency_dup_n']); chk('VI-B', 'marks after warm-up', 2164, A['agency_dup_warm_n'])
chk('VI-B', 'silver precision / recall (address+reopen)', (1.0, 0.891), (r3(A['P']), r3(A['R'])))
chk('VI-B', 'silver recall without reopen', 0.152, r3(m['100000_address_referent']['R']))
chk('VI-B', 'A3 violations (late after close)', 11275, A['late_after_close'])
chk('VI-B', 'cell precision cost vs address (0.14)', 0.14, round(A['P'] - m['100000_location_cell_reopen']['P'], 2))
chk('VI-B', 'residual I1 address+reopen', 0, A['residual_I1'])
# sensitivity
sw_ = pd.DataFrame(sw['sweep'])
chk('VI-B', 'max reduction change over theta_m < 0.7', True, bool(sw_.groupby('theta_t_h').reduction.agg(lambda x: x.max() - x.min()).max() < 0.7))
for tt, red, f1 in ((24, 19.8, 0.799), (72, 25.6, 0.942), (168, 29.3, 0.920)):
    r = sw_[(sw_.theta_m == 0.45) & (sw_.theta_t_h == tt)].iloc[0]
    chk('VI-B', f'theta_t={tt} reduction / F1', (red, f1), (pct(r.reduction), r3(r.F1)))
chk('VI-B', 'precision at 168 h', 0.949, r3(sw_[(sw_.theta_m == 0.45) & (sw_.theta_t_h == 168)].iloc[0].P))
# invariants
a = inv['nyc_100000_address_referent_reopen']; c = inv['nyc_20000_category_referent']
chk('VI-B', 'address: violations in 100,000 transitions', 0, sum(a['violations_per_transition'].values()))
chk('VI-B', 'address: unbounded lookback identical', True, a['unbounded_lookback_identical_partition'])
chk('VI-B', 'category: I1 failures in 20,000 transitions', 23, c['violations_per_transition'].get('I1', 0))
chk('VI-B', 'category: I2-I4 failures', 0, sum(v for k, v in c['violations_per_transition'].items() if k != 'I1'))
chk('VI-E', 'Loghub: invariant violations', 0, sum(sum(v['violations_per_transition'].values()) for k, v in inv.items() if k.startswith('loghub')))
# scalability and complexity
sc = {(x['N'], x['config']): x for x in sw['scalability']}
chk('VI-D', 'reduction N=5,000 -> 100,000', (11.7, 25.6), (pct(sc[(5000, 'address_referent_reopen')]['reduction']), pct(sc[(100000, 'address_referent_reopen')]['reduction'])))
chk('VI-D', 'address: entries / matches per record', (6.7, 0.28), (round(sc[(100000, 'address_referent_reopen')]['scanned_per_record'], 1), round(sc[(100000, 'address_referent_reopen')]['match_per_record'], 2)))
chk('VI-D', 'category: entries / matches per record', (903, 6.7), (round(sc[(100000, 'category_referent')]['scanned_per_record']), round(sc[(100000, 'category_referent')]['match_per_record'], 1)))
# Table IV
S = {x['method']: x for x in t4['summary']}
for meth, vals in (('Rule-based', (0.778, 0.528, 0.468)), ('TF-IDF + logistic regression', (0.862, 0.870, 0.862)), ('Proposed hybrid', (0.835, 0.860, 0.843))):
    chk('Table IV', meth, vals, tuple(r3(S[meth][f'macro_{k}_mean']) for k in ('precision', 'recall', 'f1')))
chk('Table IV', 'std <= 0.003 every cell', True, all(S[mm][f'macro_{k}_std'] <= 0.003 for mm in S for k in ('precision', 'recall', 'f1')))
chk('VI-C', 'F1 std across seeds <= 0.002', True, all(S[mm]['macro_f1_std'] <= 0.002 for mm in S))
R = t4['runs']
chk('VI-C', 'n train / test', (58085, 14522), (R[0]['n_train'], R[0]['n_test'])); chk('VI-C', 'records with text', 72607, t4['n_with_text'])
chk('VI-C', 'rule fire rate range %', (10.3, 10.6), (round(min(r['rule_fire_rate_test'] for r in R) * 100, 1), round(max(r['rule_fire_rate_test'] for r in R) * 100, 1)))
chk('VI-C', 'rule accuracy where fired %', (89, 90), (int(min(r['on_fired']['rule_acc'] for r in R) * 100), round(max(r['on_fired']['rule_acc'] for r in R) * 100)))
chk('VI-C', 'LR accuracy where fired %', (99.6, 99.9), (round(min(r['on_fired']['lr_acc'] for r in R) * 100, 1), round(max(r['on_fired']['lr_acc'] for r in R) * 100, 1)))
chk('VI-C', 'hybrid loses / gains', ((149, 168), (2, 6)), ((min(r['mcnemar_lr_vs_hybrid']['a_correct_b_wrong'] for r in R), max(r['mcnemar_lr_vs_hybrid']['a_correct_b_wrong'] for r in R)), (min(r['mcnemar_lr_vs_hybrid']['a_wrong_b_correct'] for r in R), max(r['mcnemar_lr_vs_hybrid']['a_wrong_b_correct'] for r in R))))
chk('VI-C', 'McNemar p < 1e-29 all seeds', True, all(r['mcnemar_lr_vs_hybrid']['p_value'] < 1e-29 for r in R))
pc = R[0]['methods']['Rule-based']['per_class']
chk('VI-C', 'rule street/water P R F1', (1.0, 0.102, 0.184), tuple(r3(pc['street_water'][k]) for k in ('precision', 'recall', 'f1-score')))
chk('VI-C', 'rule noise P R F1', (0.687, 0.03, 0.058), tuple(r3(pc['noise'][k]) for k in ('precision', 'recall', 'f1-score')))
# Table VI
T6 = {'BGL': (0.854, 2.1, 1.0, 1.0), 'HPC': (0.932, 1.8, 0.975, 0.987), 'Thunderbird': (0.944, 62.2, 0.967, 0.983),
      'HDFS': (1.0, 40.8, 0.996, 0.998), 'Spark': (0.922, 98.6, 0.979, 0.989), 'Zookeeper': (0.967, 75.6, 1.0, 1.0)}
def tie_ok(paper, raw, d):
    """paper value equals raw rounded half up, or raw is an exact tie and the paper rounded it the other way"""
    if paper == hu(raw, d): return True
    k = raw * 10 ** d
    return abs(k - (int(k) + 0.5)) < 1e-6 and paper in (int(k) / 10 ** d, (int(k) + 1) / 10 ** d)


for x in lg:
    if x['theta_t_s'] == 60:
        raw = (x['GA'], x['reduction'], x['P'], x['F1']); P = T6[x['dataset']]
        ok = all(tie_ok(p, r, d) for p, r, d in zip(P, raw, (3, 1, 3, 3)))
        rows.append(dict(where='Table VI', claim=x['dataset'] + ' (GA, reduction, P, F1)', paper=P,
                         computed=tuple(round(r, 5) for r in raw), ok=ok))
        chk('VI-E', f"{x['dataset']} recall (3 decimals)", 1.0, r3(x['R']))
chk('VI-E', 'HDFS precision at 600 s', 0.718, r3([x for x in lg if x['dataset'] == 'HDFS' and x['theta_t_s'] == 600][0]['P']))

df = pd.DataFrame(rows); df.to_csv(os.path.join(RESULTS, 'paper_numbers_check.csv'), index=False)
print(df.to_string(max_colwidth=60)); print(f'\n{df.ok.sum()} of {len(df)} paper numbers reproduced')
sys.exit(0 if df.ok.all() else 1)
