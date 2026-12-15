import numpy as np, pandas as pd
from collections import defaultdict
H72=np.timedelta64(72*3600,'s')
def pairs_from_labels(lab, idx_ok):
    """yield set of pairs (i<j) co-clustered, restricted to idx_ok mask"""
    g=defaultdict(list)
    for i,l in enumerate(lab):
        if idx_ok[i]: g[l].append(i)
    P=set()
    for m in g.values():
        if len(m)>1:
            for a in range(len(m)):
                for b in range(a+1,len(m)): P.add((m[a],m[b]))
    return P
def silver_pairs(d, idx_ok):
    """chained silver: same complaint_type and normalized address, consecutive reports <=72h apart"""
    t=d.created.values; key=list(zip(d.complaint_type,d.addr))
    g=defaultdict(list)
    for i,k in enumerate(key):
        if idx_ok[i]: g[k].append(i)
    P=set()
    for m in g.values():
        m=sorted(m,key=lambda i:t[i]); comp=[[m[0]]] if m else []
        for a,b in zip(m,m[1:]):
            if t[b]-t[a]<=H72: comp[-1].append(b)
            else: comp.append([b])
        for c in comp:
            for x in range(len(c)):
                for y in range(x+1,len(c)): P.add((min(c[x],c[y]),max(c[x],c[y])))
    return P
def silver_pairs_strict(d, idx_ok):
    t=d.created.values; key=list(zip(d.complaint_type,d.addr))
    g=defaultdict(list)
    for i,k in enumerate(key):
        if idx_ok[i]: g[k].append(i)
    P=set()
    for m in g.values():
        for a in range(len(m)):
            for b in range(a+1,len(m)):
                if abs(t[m[b]]-t[m[a]])<=H72: P.add((m[a],m[b]))
    return P
def evaluate(d, lab):
    n=len(d); ok=(d.addr!='').values
    M=pairs_from_labels(lab,ok); S=silver_pairs(d,ok)
    tp=len(M&S); p=tp/len(M) if M else float('nan'); r=tp/len(S) if S else float('nan')
    f=2*p*r/(p+r) if p+r>0 else 0
    # agency-confirmed duplicates: record merged with an earlier record?
    first={}
    merged_earlier=np.zeros(n,bool)
    for i,l in enumerate(lab):
        if l in first: merged_earlier[i]=True
        else: first[l]=i
    dup=d.agency_dup.values
    rec=merged_earlier[dup].mean()
    # also: among non-flagged, merged rate (for context)
    return dict(pairs_model=len(M),pairs_silver=len(S),P=p,R=r,F1=f,agency_dup_n=int(dup.sum()),agency_dup_recall=rec,
                merged_rate_nondup=merged_earlier[~dup].mean())
def groupby_labels(d):
    k=d.complaint_type+'|'+d.borough+'|'+d.created.dt.date.astype(str)
    return pd.factorize(k)[0]
