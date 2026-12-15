"""Table VI: consolidation of six labeled Loghub log streams (second stream type)."""
import sys,re,json,time
import numpy as np,pandas as pd
from collections import defaultdict
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from factrepo.repo import Repo
from factrepo.common import DATA, RESULTS
from factrepo.evalgt import pairs_from_labels
D=os.path.join(DATA,'loghub')
MASK=[(re.compile(r'blk_-?\d+'),'<B>'),(re.compile(r'(/[\w.\-]+)+'),'<P>'),(re.compile(r'\b\d{1,3}(\.\d{1,3}){3}(:\d+)?\b'),'<IP>'),
      (re.compile(r'\b0x[0-9a-fA-F]+\b'),'<H>'),(re.compile(r'\b[0-9a-fA-F]{8,}\b'),'<H>'),
      (re.compile(r'[-+]?\d+(\.\d+)?'),'<N>')]
def premask(c):
    for rx,t in MASK: c=rx.sub(t,c)
    c=re.sub(r'(<\w+>)( \1)+',r'\1',re.sub(r'\s+',' ',c).strip())
    return c
class DrainLite:
    """online template miner in the spirit of Drain [23]: groups by (length, first token),
    then by positional token similarity >= st; differing positions become <*>"""
    def __init__(s,st=0.5): s.st=st; s.groups={}
    def add(s,msg):
        toks=premask(msg).split(); key=(len(toks),toks[0] if toks else '')
        best=None;bs=-1
        for cl in s.groups.setdefault(key,[]):
            sim=sum(a==b or a=='<*>' for a,b in zip(cl['t'],toks))/max(1,len(toks))
            if sim>bs: best,bs=cl,sim
        if best is not None and bs>=s.st:
            best['t']=[a if a==b else '<*>' for a,b in zip(best['t'],toks)]; return best['id']
        cl=dict(id=sum(len(v) for v in s.groups.values()),t=toks); s.groups[key].append(cl); return cl['id']
    def tmpl(s,i):
        for v in s.groups.values():
            for cl in v:
                if cl['id']==i: return ' '.join(cl['t'])
def ts(name,d):
    if name=='BGL': return pd.to_datetime(d.Time,format='%Y-%m-%d-%H.%M.%S.%f')
    if name=='HPC': return pd.to_datetime(d.Time.astype(int),unit='s')
    if name=='Thunderbird': return pd.to_datetime(d.Timestamp.astype(int),unit='s')
    if name=='HDFS': return pd.to_datetime(d.Date.astype(str).str.zfill(6)+d.Time.astype(str).str.zfill(6),format='%y%m%d%H%M%S')
    if name=='Spark': return pd.to_datetime(d.Date+' '+d.Time,format='%y/%m/%d %H:%M:%S')
    if name=='Zookeeper': return pd.to_datetime(d.Date+' '+d.Time,format='%Y-%m-%d %H:%M:%S,%f')
REF={'BGL':'Node','HPC':'Node','Thunderbird':'Location','HDFS':'Component','Spark':'Component','Zookeeper':'Node'}
def ga(pred,gt):
    # grouping accuracy (Zhu et al. 2019): line correct if its predicted group == its GT group
    P=defaultdict(set);G=defaultdict(set)
    for i,(p,g) in enumerate(zip(pred,gt)): P[p].add(i);G[g].add(i)
    ok=sum(len(P[p]) for p in P if P[p]==G[gt[next(iter(P[p]))]])
    return ok/len(pred)
def silver(d,tt):
    g=defaultdict(list)
    for i,(k,e) in enumerate(zip(d.complaint_type,d.gtev)): g[(k,e)].append(i)
    t=d.created.values; P=set()
    for m in g.values():
        m=sorted(m,key=lambda i:t[i]); comp=[[m[0]]]
        for a,b in zip(m,m[1:]):
            (comp[-1].append(b) if t[b]-t[a]<=tt else comp.append([b]))
        for c in comp:
            for x in range(len(c)):
                for y in range(x+1,len(c)): P.add((min(c[x],c[y]),max(c[x],c[y])))
    return P
out=[]
for name,refcol in REF.items():
    raw=pd.read_csv(f'{D}/{name}.csv',dtype=str)
    d=pd.DataFrame({'created':ts(name,raw)})
    d['complaint_type']=raw[refcol].fillna('?'); dl=DrainLite(); ids=[dl.add(c) for c in raw.Content.fillna('')]
    tm={i:dl.tmpl(i) for i in set(ids)}; d['descriptor']=[tm[i] for i in ids]
    d['gtev']=raw.EventId; d['closed']=pd.NaT; d['resolution_description']=''; d['borough']=''; d['addr']=''
    d=d.sort_values('created',kind='mergesort').reset_index(drop=True)
    g=ga(list(d.descriptor),list(d.gtev))
    for tt_s in (60,600):
        R=Repo(ref='ct',text='descriptor',theta_t_h=tt_s/3600,close_mode='none'); t=time.time()
        for i,r in enumerate(d.itertuples()): R.process(i,r)
        el=time.time()-t; lab=R.labels(len(d)); nf=len(set(lab))
        M=pairs_from_labels(lab,np.ones(len(d),bool)); S=silver(d,np.timedelta64(tt_s,'s'))
        tp=len(M&S); p=tp/len(M) if M else float('nan'); rc=tp/len(S) if S else float('nan')
        out.append(dict(dataset=name,ref=refcol,theta_t_s=tt_s,lines=len(d),gt_events=d.gtev.nunique(),refs=d.complaint_type.nunique(),
                        GA=g,facts=nf,reduction=100*(1-nf/len(d)),P=p,R=rc,F1=2*p*rc/(p+rc) if p+rc else 0,merges=R.ops['M'],residual_I1=R.residual_I1()))
        print({k:(round(v,3) if isinstance(v,float) else v) for k,v in out[-1].items()},flush=True)
json.dump(out,open(os.path.join(RESULTS,'loghub.json'),'w'),indent=1,default=float)
