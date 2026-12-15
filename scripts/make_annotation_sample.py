"""Draw 300 merge pairs (200 address-level, 100 category-level) for blind manual annotation."""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from factrepo.common import nyc, RESULTS
from factrepo.repo import Repo
d=nyc(); s=d.iloc[:20000].reset_index(drop=True)
rows=[]
for cfg,kw,n in (('address',dict(ref='ct_addr',reopen=True),200),('category',dict(ref='ct_borough'),100)):
    R=Repo(**kw)
    for i,r in enumerate(s.itertuples()): R.process(i,r)
    lab=R.labels(len(s)); first={}; pairs=[]
    for i,l in enumerate(lab):
        if l in first: pairs.append((first[l],i))
        else: first[l]=i
    random.Random(42).shuffle(pairs)
    for a,b in pairs[:n]:
        A,B=s.iloc[a],s.iloc[b]
        rows.append(dict(config=cfg,key_a=A.unique_key,key_b=B.unique_key,complaint_type=B.complaint_type,
            created_a=A.created,created_b=B.created,descriptor_a=A.descriptor,descriptor_b=B.descriptor,
            address_a=A.addr,address_b=B.addr,borough=B.borough,resolution_b=B.resolution_description,
            same_event_annotator1='',same_event_annotator2=''))
out=pd.DataFrame(rows).sample(frac=1,random_state=1)  # blind the config order
out.to_csv(os.path.join(RESULTS,'merge_annotation_sample.csv'),index=False); print(len(out))
