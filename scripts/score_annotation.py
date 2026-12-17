"""Score the independent annotation of Merge decisions.

Input : annotation/merge_annotation_key.csv and two or more completed copies of the sheet,
        e.g. annotation/merge_annotation_sheet_A1.csv, annotation/merge_annotation_sheet_A2.csv,
        each with same_event in {1, 0, ?}. An optional adjudication file with columns pair_id and
        same_event (annotation/merge_annotation_adjudicated.csv) resolves disagreements.
Output: results/merge_annotation_scores.json and a sentence for the paper on stdout.

Reported: Cohen's kappa between the first two annotators (pairs both labelled 0/1), and per
stratum the share of pairs judged the same event under the final label (agreement, else
adjudication), with Wilson 95% intervals. Stratum A gives the precision of the proposed Merge,
B the precision of category-level merges, C the share of same-event pairs the proposed
configuration left unmerged.
"""
import glob, json, math, os, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, 'annotation'); RES = os.environ.get('RESULTS_DIR', os.path.join(ROOT, 'results'))


def wilson(k, n, z=1.96):
    if n == 0: return (float('nan'),) * 3
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h


def kappa(a, b):
    n = len(a); po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n; pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def lab(v):
    v = str(v).strip()
    return 1 if v in ('1', '1.0') else 0 if v in ('0', '0.0') else None


key = pd.read_csv(os.path.join(A, 'merge_annotation_key.csv'))
files = sorted(f for f in glob.glob(os.path.join(A, 'merge_annotation_sheet_*.csv')))
if len(files) < 2: sys.exit(f'need two completed sheets merge_annotation_sheet_<annotator>.csv in {A}')
ann = {os.path.basename(f)[len('merge_annotation_sheet_'):-4]: pd.read_csv(f, dtype=str).set_index('pair_id').same_event.map(lab)
       for f in files}
names = list(ann); a1, a2 = ann[names[0]], ann[names[1]]
both = [p for p in key.pair_id if a1.get(p) is not None and a2.get(p) is not None]
k = kappa([a1[p] for p in both], [a2[p] for p in both])
adj_f = os.path.join(A, 'merge_annotation_adjudicated.csv')
adj = pd.read_csv(adj_f, dtype=str).set_index('pair_id').same_event.map(lab) if os.path.exists(adj_f) else {}
final = {}
for p in key.pair_id:
    if a1.get(p) is not None and a1.get(p) == a2.get(p): final[p] = a1[p]
    elif p in adj and adj[p] is not None: final[p] = adj[p]
key['final'] = key.pair_id.map(final)
out = dict(annotators=names, n_pairs=len(key), n_both_labelled=len(both), cohen_kappa=k,
           agreement=sum(a1[p] == a2[p] for p in both) / len(both),
           unresolved=int(key.final.isna().sum()), strata={})
for st, g in key.groupby('stratum'):
    g = g[g.final.notna()]; kk = int(g.final.sum()); n = len(g)
    p, lo, hi = wilson(kk, n)
    out['strata'][st] = dict(n=n, same_event=kk, share=p, ci95=[lo, hi])
os.makedirs(RES, exist_ok=True)
json.dump(out, open(os.path.join(RES, 'merge_annotation_scores.json'), 'w'), indent=1)
print(json.dumps(out, indent=1))
S = out['strata']
if {'A', 'B', 'C'} <= set(S):
    print(f"\nPaper: Two annotators, blind to the model decision, labeled {len(key)} record pairs "
          f"(Cohen's kappa = {k:.2f}). {S['A']['share']:.1%} of the proposed merges join reports of the same event "
          f"(95% CI {S['A']['ci95'][0]:.1%}-{S['A']['ci95'][1]:.1%}, n = {S['A']['n']}), against "
          f"{S['B']['share']:.1%} of category-level merges (n = {S['B']['n']}); {S['C']['share']:.1%} of unmerged "
          f"same-address pairs within 7 days were judged the same event (n = {S['C']['n']}).")
