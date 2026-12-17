"""Table VI: consolidation of six labeled Loghub log streams (second stream type)."""
import sys, json, time, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from factrepo.repo import Repo
from factrepo.common import RESULTS
from factrepo.evalgt import pairs_from_labels
from factrepo.logs import REF, load_stream, ga, silver
out=[]
for name,refcol in REF.items():
    d=load_stream(name)
    g=ga(list(d.descriptor),list(d.gtev))
    for tt_s in (60,600):
        R=Repo(ref='ct',text='descriptor',theta_t_h=tt_s/3600,close_mode='none'); t=time.time()
        for i,r in enumerate(d.itertuples()): R.process(i,r)
        el=time.time()-t; lab=R.labels(len(d)); nf=len(set(lab))
        M=pairs_from_labels(lab,np.ones(len(d),bool)); S=silver(d,np.timedelta64(tt_s,'s'))
        tp=len(M&S); p=tp/len(M) if M else float('nan'); rc=tp/len(S) if S else float('nan')
        out.append(dict(dataset=name,ref=refcol,theta_t_s=tt_s,lines=len(d),gt_events=d.gtev.nunique(),refs=d.complaint_type.nunique(),
                        GA=g,facts=nf,reduction=100*(1-nf/len(d)),P=p,R=rc,F1=2*p*rc/(p+rc) if p+rc else 0,merges=R.ops['M'],residual_I1=R.residual_I1(),secs=el))
        print({k:(round(v,3) if isinstance(v,float) else v) for k,v in out[-1].items()},flush=True)
json.dump(out,open(os.path.join(RESULTS,'loghub.json'),'w'),indent=1,default=float)
