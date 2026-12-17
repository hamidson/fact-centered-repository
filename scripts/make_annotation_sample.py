"""Blind sample of record pairs for the independent annotation of Merge correctness.

Three strata are drawn from the 100,000-record NYC 311 window (seed 42):
  A  150 pairs merged by the proposed configuration (address-level referent + reopening):
     a record and the closest earlier record of the fact it joined.        -> merge precision
  B   75 pairs merged by the category-level referent but NOT by the proposed
     configuration (apparent consolidation).                                -> precision of category merges
  C   75 pairs with the same complaint type and address within 7 days that the
     proposed configuration did NOT merge (near misses).                    -> missed same-event pairs
Annotators see neither the stratum nor the model decision: the pairs are shuffled and the key is
written to a separate file. See annotation/GUIDELINES.md.

Outputs: annotation/merge_annotation_sheet.csv  (give to annotators; one copy each)
         annotation/merge_annotation_key.csv    (keep away from annotators until scoring)
"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from factrepo.common import nyc, run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'annotation'); os.makedirs(OUT, exist_ok=True)
SIZES = dict(A=150, B=75, C=75)
rng = random.Random(42)

d = nyc(); s = d.iloc[:100000].reset_index(drop=True)
_, lab_addr, _ = run(s, ref='ct_addr', reopen=True)
_, lab_cat, _ = run(s, ref='ct_borough')


def merge_pairs(lab):
    """(closest earlier member of the same fact, record) for every record that joined a fact"""
    last = {}; out = []
    for i, l in enumerate(lab):
        if l in last: out.append((last[l], i))
        last[l] = i
    return out


A = merge_pairs(lab_addr)
B = [(a, b) for a, b in merge_pairs(lab_cat) if lab_addr[a] != lab_addr[b]]
t = s.created.values; C = []
for _, g in s[s.addr != ''].groupby(['complaint_type', 'addr']):
    idx = list(g.index)
    for a, b in zip(idx, idx[1:]):
        if lab_addr[a] != lab_addr[b] and t[b] - t[a] <= pd.Timedelta(days=7).to_timedelta64():
            C.append((a, b))
rows = []
for stratum, pairs in (('A', A), ('B', B), ('C', C)):
    pairs = sorted(pairs); rng.shuffle(pairs)
    for a, b in pairs[:SIZES[stratum]]:
        rows.append(dict(stratum=stratum, idx_a=a, idx_b=b, model_merged=stratum != 'C'))
key = pd.DataFrame(rows).sample(frac=1, random_state=7).reset_index(drop=True)
key.insert(0, 'pair_id', [f'P{i + 1:03d}' for i in range(len(key))])
sheet = []
for k in key.itertuples():
    A_, B_ = s.iloc[k.idx_a], s.iloc[k.idx_b]
    hours = (B_.created - A_.created).total_seconds() / 3600
    sheet.append(dict(pair_id=k.pair_id, complaint_type_a=A_.complaint_type, complaint_type_b=B_.complaint_type,
                      descriptor_a=A_.descriptor, descriptor_b=B_.descriptor,
                      address_a=A_.incident_address, address_b=B_.incident_address,
                      borough_a=A_.borough, borough_b=B_.borough,
                      created_a=A_.created, created_b=B_.created, hours_apart=round(hours, 1),
                      resolution_a=A_.resolution_description, resolution_b=B_.resolution_description,
                      same_event='', note=''))
    key.loc[k.Index, 'key_a'] = A_.unique_key; key.loc[k.Index, 'key_b'] = B_.unique_key
    key.loc[k.Index, 'agency_dup_b'] = bool(B_.agency_dup)
pd.DataFrame(sheet).to_csv(os.path.join(OUT, 'merge_annotation_sheet.csv'), index=False)
key.to_csv(os.path.join(OUT, 'merge_annotation_key.csv'), index=False)
print({k: len(v) for k, v in dict(A=A, B=B, C=C).items()}, '->', key.stratum.value_counts().to_dict())
