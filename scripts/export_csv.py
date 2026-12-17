"""Write CSV copies of the paper's tables from the JSON results (results/*.json -> results/*.csv)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from factrepo.common import RESULTS

J = lambda n: json.load(open(os.path.join(RESULTS, n)))
W = lambda df, n: (df.to_csv(os.path.join(RESULTS, n), index=False, float_format='%.4f'), print(n, len(df)))

m = J('nyc_main.json')
rows = []
for N in (20000, 100000):
    r = m[f'{N}_address_referent_reopen']; o = r['ops']; lt = r.get('link_types', {})
    rows.append(dict(N=N, final_facts=r['facts'], insert=o['I'], merge=o['M'], update_reopen=o['U'],
                     link_evidence=lt.get('evidence', o['L']), link_related=lt.get('related', 0), close=o['C'],
                     volume_reduction_pct=r['reduction']))
W(pd.DataFrame(rows), 'table2_operator_counts.csv')

names = [('groupby_type_borough_day', 'GROUP BY (type, borough, day)'), ('category_referent', 'Category referent (type, borough)'),
         ('address_referent', 'Address referent, no reopen'), ('address_referent_reopen', 'Address referent + reopen'),
         ('location_cell_reopen', '~100 m location cell + reopen')]
rows = []
for k, lab in names:
    r = m[f'100000_{k}']
    rows.append(dict(configuration=lab, facts=r['facts'], reduction_pct=r['reduction'], silver_P=r['P'], silver_R=r['R'],
                     silver_F1=r['F1'], confirmed_duplicates_merged=r['agency_dup_warm_recall'],
                     other_records_merged=r['nondup_merge_rate_warm'], confirmed_duplicates_n=r['agency_dup_warm_n'],
                     late_after_close=r.get('late_after_close'), residual_I1=r.get('residual_I1')))
W(pd.DataFrame(rows), 'table3_consolidation.csv')

sw = J('nyc_sweep_scalability.json')
W(pd.DataFrame(sw['sweep']), 'sensitivity_theta.csv')
W(pd.DataFrame(sw['scalability']), 'scalability.csv')

lg = pd.DataFrame(J('loghub.json'))
W(lg, 'table6_loghub.csv')

inv = J('invariants.json')
rows = [dict(run=k, records=v['records'], facts=v['facts'], I1_violations=v['violations_per_transition'].get('I1', 0),
             I2_violations=v['violations_per_transition'].get('I2', 0), I3_violations=v['violations_per_transition'].get('I3', 0),
             I4_violations=v['violations_per_transition'].get('I4', 0), lemma1_violations=v['violations_per_transition'].get('Lemma1', 0),
             residual_I1=v['residual_I1'], evidence_is_partition=v['evidence_is_partition'],
             unbounded_lookback_identical=v.get('unbounded_lookback_identical_partition'))
        for k, v in inv.items() if k != 'total']
W(pd.DataFrame(rows), 'invariants.csv')
