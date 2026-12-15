"""Fig. 2: scalability figure from results/nyc_sweep_scalability.json."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from factrepo.common import RESULTS
import json, matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
r=json.load(open(os.path.join(RESULTS,'nyc_sweep_scalability.json')))['scalability']
plt.rcParams.update({'font.family':'serif','font.size':8,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.edgecolor':'#666666','xtick.color':'#666666','ytick.color':'#666666','axes.labelcolor':'#191919'})
C={'address_referent_reopen':('#257de0','o','address-level referent'),'category_referent':('#f47230','s','category-borough referent')}
fig,ax=plt.subplots(1,2,figsize=(3.45,1.55))
for cfg,(col,mk,lab) in C.items():
    pts=[x for x in r if x['config']==cfg]; N=[x['N']/1000 for x in pts]
    ax[0].plot(N,[x['reduction'] for x in pts],color=col,marker=mk,ms=3.2,lw=1.2,label=lab)
    ax[1].plot(N,[x['rps']/1000 for x in pts],color=col,marker=mk,ms=3.2,lw=1.2)
ax[0].set_ylabel('Volume reduction (%)'); ax[1].set_ylabel('Throughput (k rec/s)')
for a,t in zip(ax,'ab'):
    a.set_xlabel('Records N (thousands)'); a.set_xscale('log'); a.set_xticks([5,10,20,50,100]); a.set_xticklabels(['5','10','20','50','100'])
    a.grid(axis='y',color='#e6e6e6',lw=0.5); a.set_ylim(bottom=0); a.set_title(f'({t})',fontsize=8,loc='left')
fig.legend(loc='upper center',ncol=2,frameon=False,fontsize=6.5,bbox_to_anchor=(0.55,1.04))
fig.tight_layout(rect=(0,0,1,0.9),w_pad=1.0)
fig.savefig(os.path.join(RESULTS,'fig_scalability.png'),dpi=600); fig.savefig(os.path.join(RESULTS,'fig_scalability.pdf'))
