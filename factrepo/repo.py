"""Reference implementation of Algorithm 3 (incremental repository maintenance).

Repo(ref, text, theta_m, theta_t_h, lookback, close_mode, reopen):
  ref        referent key: 'ct_addr' (complaint type + address), 'ct_cell' (~100 m cell),
             'ct_borough' (category level), 'ct' (single key column, used for logs)
  theta_m    similarity threshold; identical descriptors count as sigma = 1
  theta_t_h  temporal window in hours
  lookback   candidate-index size per referent bucket (0 = unbounded)
  close_mode 'event' = Close fires at closed_date in stream time; 'arrival' = on arrival; 'none' = never
  reopen     a report matching a closed fact reopens it via Update (mitigates A3)
Counters: ops (I, L, M, U, C), late_after_close (A3 violations), residual_I1() (A4/I1 check).
"""
import heapq, numpy as np
from collections import defaultdict, deque
from .load import toks

class Repo:
    def __init__(s, theta_m=0.45, theta_t_h=72, lookback=1200, ref='ct_borough', text='descriptor',
                 exact_rule=True, close_mode='event', reopen=False):
        s.tm=theta_m; s.tt=np.timedelta64(int(theta_t_h*3600),'s'); s.L=lookback
        s.reopen=reopen; s.refmode=ref; s.textmode=text; s.exact=exact_rule; s.close_mode=close_mode
        s.facts={}            # fid -> dict
        s.bucket=defaultdict(deque)   # ref -> deque of fids (insertion order) = candidate index Ix
        s.ops=dict(I=0,L=0,M=0,U=0,C=0); s.hist=[]; s.nextid=0
        s.pending=[]          # heap (close_time, fid, version)
        s.rec2fact={}         # record idx -> fid (union-find style via redirect)
        s.redirect={}
        s.late_after_close=0  # A3 proxy: record matching (oracle) a closed fact
        s.proc_clock=0
    def refkey(s,r):
        if s.refmode=='ct_borough': return (r.complaint_type, r.borough)
        if s.refmode=='ct': return (r.complaint_type,)
        if s.refmode=='ct_cell':
            try: return (r.complaint_type, round(float(r.latitude),3), round(float(r.longitude),3))
            except (TypeError,ValueError): return (r.complaint_type,'NOLOC',r.addr or r.incident_zip)
        if s.refmode=='ct_addr': return (r.complaint_type, r.addr if r.addr else ('ZIP',r.incident_zip, r.borough))
        raise ValueError
    def text(s,r):
        if s.textmode=='descriptor': return r.descriptor
        if s.textmode=='desc_res': return r.descriptor+' '+r.resolution_description
        if s.textmode=='ct_desc': return r.complaint_type+' '+r.descriptor
    def sigma(s,f,g):
        if s.exact and f['desc']==g['desc']: return 1.0
        a,b=f['tok'],g['tok']
        if not a and not b: return 1.0
        return len(a&b)/len(a|b)
    def dt(s,f,g):
        if f['t1']<g['t0']: return g['t0']-f['t1']
        if g['t1']<f['t0']: return f['t0']-g['t1']
        return np.timedelta64(0,'s')
    def match(s,f,g):
        return f['ref']==g['ref'] and s.dt(f,g)<=s.tt and s.sigma(f,g)>=s.tm
    def log(s,op,fid):
        s.proc_clock+=1; s.hist.append((op,fid,s.proc_clock)); s.ops[op]+=1
    def find(s,fid):
        while fid in s.redirect: fid=s.redirect[fid]
        return fid
    def apply_closes(s,now):
        while s.pending and s.pending[0][0]<=now:
            t,fid,ver=heapq.heappop(s.pending)
            f=s.facts.get(fid)
            if f is None or f['ver']!=ver or f['st']!='active': continue
            f['st']='closed'; s.log('C',fid)
            # Close removes g from F_act; it stays in Ix only as history
    def schedule(s,f):
        if f['close_t'] is not None:
            heapq.heappush(s.pending,(f['close_t'],f['id'],f['ver']))
    def candidates(s,g):
        dq=s.bucket[g['ref']]; out=[]; n=0
        for x in reversed(dq):
            n+=1
            if s.L and n>s.L: break
            f=s.facts.get(x)
            if f is not None and x!=g['id'] and f['st']=='active': out.append(f)
        out.reverse(); return out
    def process(s,i,r):
        now=np.datetime64(r.created)
        if s.close_mode=='event': s.apply_closes(now)
        txt=s.text(r)
        f=dict(id=s.nextid,ref=s.refkey(r),desc=r.descriptor,tok=toks(txt),t0=now,t1=now,
               ev={i},st='active',ver=0,close_t=(np.datetime64(r.closed) if r.closed==r.closed else None))
        s.nextid+=1
        if s.close_mode=='event':
            n=0
            for x in reversed(s.bucket[f['ref']]):
                n+=1
                if s.L and n>s.L: break
                c=s.facts.get(x)
                if c is not None and c['st']=='closed' and s.match(c,f):
                    s.late_after_close+=1
                    if s.reopen:
                        # Update with new evidence reopens the closed fact (I4 permits it: evidence grows)
                        c['ev']|={i}; c['st']='active'; c['t1']=max(c['t1'],now); c['ver']+=1
                        c['close_t']=f['close_t']; s.log('U',c['id'])
                        s.rec2fact[i]=c['id']; g=c
                        while True:
                            hit=None
                            for cc in reversed(s.candidates(g)):
                                if s.match(cc,g): hit=cc; break
                            if hit is None: break
                            g=s.merge(hit,g)
                        if r.resolution_description: s.log('L',g['id'])
                        s.schedule(g); return
                    break
        # step 3: Insert (upsert)
        s.facts[f['id']]=f; s.bucket[f['ref']].append(f['id']); s.log('I',f['id']); g=f
        # step 4: merge closure over candidate index
        while True:
            hit=None
            for c in reversed(s.candidates(g)):
                if s.match(c,g): hit=c; break
            if hit is None: break
            g=s.merge(hit,g)
        # step 5: evidentiary link if resolution text present
        if r.resolution_description: s.log('L',g['id'])
        # step 6: close
        if s.close_mode=='arrival' and f['close_t'] is not None:
            g['st']='closed'; s.log('C',g['id'])
        elif s.close_mode=='event':
            s.schedule(g)
        s.rec2fact[i]=f['id']
    def merge(s,p,q):
        # keep older key (p)
        ev_before=(set(p['ev']),set(q['ev']))
        p['ev']|=q['ev']; p['t0']=min(p['t0'],q['t0']); p['t1']=max(p['t1'],q['t1'])
        p['tok']=p['tok']|q['tok'] if s.textmode!='descriptor' else p['tok']
        ct=[x for x in (p['close_t'],q['close_t']) if x is not None]
        p['close_t']=max(ct) if len(ct)==2 else None  # fact closes when all reports closed
        p['ver']+=1
        del s.facts[q['id']]; s.redirect[q['id']]=p['id']
        s.log('M',p['id'])
        assert ev_before[0]|ev_before[1]<=p['ev']   # (I2)
        return p
    def finish(s,end=None):
        if s.close_mode=='event' and end is not None: s.apply_closes(end)
    def residual_I1(s):
        """count active pairs that match (violations of I1) - O(sum bucket^2) over active facts"""
        by=defaultdict(list)
        for f in s.facts.values():
            if f['st']=='active': by[f['ref']].append(f)
        v=0
        for L in by.values():
            L.sort(key=lambda f:f['t0'])
            for a in range(len(L)):
                for b in range(a+1,len(L)):
                    if L[b]['t0']-L[a]['t1']>s.tt: break
                    if s.match(L[a],L[b]): v+=1
        return v
    def labels(s,n):
        return np.array([s.find(s.rec2fact[i]) for i in range(n)])
