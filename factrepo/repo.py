"""Reference implementation of Algorithm 3 (incremental repository maintenance).

Paper <-> code map (see CONSISTENCY.md for the full table):
  state  Lambda_i = <F_i, L_i, U_i>      self.facts, self.links, self.hist
  st(f) in {active, closed}              fact['st']
  match(f, f'), Eq. (10)                 match(): same referent, gap <= theta_t, sigma >= theta_m
  Insert I, Eqs. (11)-(12)               _insert() followed by _closure()   (Algorithm 3, steps 3-4)
  Merge  M, Eqs. (13)-(14)               _merge(): older key, interval hull, evidence union
  Update U                               _update(): adds evidence e not in d(f'); reopens a closed fact
  Link   L                               _link(): typed relation appended to L_i
  Close  C                               _close(): fired at closing time in stream time
  history entry (o, k, tau_proc)         self.hist, written by _log()

Algorithm 3 for one record x (process()):
  0  Close every active fact whose closing evidence (closed_date) is due by tau(x)
  1  f <- Phi(x)                                   (fields of the record; see load.py)
  2  if a fact f' already holds the source record mu(x): Update(f', d(f)); g <- f'
     elif reopen and a closed f' in I_x matches f:    Update(f', d(f)) reopens f'; g <- f'
  3  else Insert(f); g <- f
  4  while some active f' in I_x(g), f' != g, matches g: g <- Merge(f', g)
  5  Link(g, x, evidence) if x carries an agency resolution;
     Link(g, f'', related) for the most recent f'' in I_x(g) with not match(g, f''), if g is new
  6  schedule Close(g) at the closing time carried by x
  7  every operator appends (o, k, tau_proc) to U_i

Constructor arguments:
  ref        referent key: 'ct_addr' (complaint type + normalized address, the paper's default),
             'ct_cell' (~100 m cell), 'ct_borough' (category level), 'ct' (single key column, logs)
  theta_m    similarity threshold; identical descriptors count as sigma = 1
  theta_t_h  temporal window in hours
  lookback   candidate-index size per referent bucket (0 = unbounded); I_x(g) = last `lookback`
             entries of the bucket of ref(g)
  close_mode 'event' = Close at closed_date in stream time; 'arrival' = on arrival; 'none' = never
  reopen     a report matching a closed fact reopens it via Update (mitigates a violation of A3)
  related_links  add the 'related' links of step 5 (they never change F_i, so results are unaffected)
  check      verify (I1)-(I4) and Lemma 1 after every transition (slower; see check_invariants.py)
Counters: ops (I, L, M, U, C), link_types, late_after_close (A3 violations),
          stat (candidate entries scanned, match evaluations, closure iterations), viol (check=True).
"""
import heapq
import numpy as np
from collections import defaultdict, deque, Counter
from .load import toks


class Repo:
    def __init__(s, theta_m=0.45, theta_t_h=72, lookback=1200, ref='ct_borough', text='descriptor',
                 exact_rule=True, close_mode='event', reopen=False, related_links=True, check=False):
        s.tm = theta_m; s.tt = np.timedelta64(int(theta_t_h * 3600), 's'); s.L = lookback
        s.reopen = reopen; s.refmode = ref; s.textmode = text; s.exact = exact_rule; s.close_mode = close_mode
        s.related_links = related_links; s.check = check
        s.facts = {}                   # F_i: fid -> fact
        s.links = []                   # L_i: (fid, target, type); target ('rec', i) or ('fact', fid)
        s.hist = []                    # U_i: (operator, fid, tau_proc)
        s.bucket = defaultdict(deque)  # referent -> fids in insertion order; candidate index I_x
        s.ops = dict(I=0, L=0, M=0, U=0, C=0); s.link_types = Counter()
        s.nextid = 0; s.proc_clock = 0
        s.pending = []                 # heap (close_time, fid, version) of scheduled Close operations
        s.rec2fact = {}                # record index -> fid that first absorbed it (resolved by find())
        s.redirect = {}                # fid of a merged-away fact -> fid of the fact that absorbed it
        s.src = {}                     # source identifier mu -> record index (step 2)
        s.late_after_close = 0         # A3 violations: arriving report matches an already closed fact
        s.stat = Counter()             # scanned, match, closure_iters, transitions, max_bucket
        s.viol = Counter()             # runtime invariant violations (check=True)
        s.n = 0

    # ---------------------------------------------------------------- predicates
    def refkey(s, r):
        if s.refmode == 'ct_borough': return (r.complaint_type, r.borough)
        if s.refmode == 'ct': return (r.complaint_type,)
        if s.refmode == 'ct_cell':
            try: return (r.complaint_type, round(float(r.latitude), 3), round(float(r.longitude), 3))
            except (TypeError, ValueError): return (r.complaint_type, 'NOLOC', r.addr or r.incident_zip)
        if s.refmode == 'ct_addr': return (r.complaint_type, r.addr if r.addr else ('ZIP', r.incident_zip, r.borough))
        raise ValueError(s.refmode)

    def text(s, r):
        if s.textmode == 'descriptor': return r.descriptor
        if s.textmode == 'desc_res': return r.descriptor + ' ' + r.resolution_description
        if s.textmode == 'ct_desc': return r.complaint_type + ' ' + r.descriptor

    def sigma(s, f, g):
        """token-Jaccard similarity of the event semantics h; identical descriptors give 1"""
        if s.exact and f['desc'] == g['desc']: return 1.0
        a, b = f['tok'], g['tok']
        if not a and not b: return 1.0
        return len(a & b) / len(a | b)

    def dt(s, f, g):
        """gap between temporal markers; zero for overlapping intervals"""
        if f['t1'] < g['t0']: return g['t0'] - f['t1']
        if g['t1'] < f['t0']: return f['t0'] - g['t1']
        return np.timedelta64(0, 's')

    def match(s, f, g):
        """Eq. (10): ref(f) = ref(g) and sigma >= theta_m and gap <= theta_t"""
        return f['ref'] == g['ref'] and s.dt(f, g) <= s.tt and s.sigma(f, g) >= s.tm

    def find(s, fid):
        while fid in s.redirect: fid = s.redirect[fid]
        return fid

    def candidates(s, g):
        """active facts of I_x(g) other than g, oldest first"""
        dq = s.bucket[g['ref']]; out = []; n = 0
        for x in reversed(dq):
            n += 1
            if s.L and n > s.L: break
            f = s.facts.get(x)
            if f is not None and x != g['id'] and f['st'] == 'active': out.append(f)
        s.stat['scanned'] += min(len(dq), s.L) if s.L else len(dq)
        out.reverse(); return out

    # ---------------------------------------------------------------- operators
    def _log(s, op, fid):
        s.proc_clock += 1; s.hist.append((op, fid, s.proc_clock)); s.ops[op] += 1

    def _touch(s, f):
        if s.check and f['id'] not in s._before:
            s._before[f['id']] = (f['st'], frozenset(f['ev']))

    def _insert(s, f):
        s.facts[f['id']] = f; s.bucket[f['ref']].append(f['id']); s._log('I', f['id'])
        s.stat['max_bucket'] = max(s.stat['max_bucket'], len(s.bucket[f['ref']]))

    def _update(s, c, f, i, now):
        """Update: add the new evidence {i} (not yet in d(c)); a closed fact is reopened"""
        s._touch(c)
        c['ev'] |= {i}; c['st'] = 'active'; c['t1'] = max(c['t1'], now); c['ver'] += 1
        c['close_t'] = f['close_t']; s._log('U', c['id'])

    def _merge(s, p, q):
        """Merge q into p: key, referent and event semantics of p (the fact already in the
        repository), interval hull of the temporal markers, union of the evidence."""
        s._touch(p); s._touch(q)
        ev_before = (set(p['ev']), set(q['ev'])) if s.check else None
        if len(p['ev']) < len(q['ev']): p['ev'], q['ev'] = q['ev'], p['ev']   # union smaller into larger
        p['ev'] |= q['ev']; p['t0'] = min(p['t0'], q['t0']); p['t1'] = max(p['t1'], q['t1'])
        p['tok'] = p['tok'] | q['tok'] if s.textmode != 'descriptor' else p['tok']
        ct = [x for x in (p['close_t'], q['close_t']) if x is not None]
        p['close_t'] = max(ct) if len(ct) == 2 else None   # the fact closes when all its reports are closed
        p['ver'] += 1
        if p['id'] > q['id']: s.stat['merge_kept_newer_key'] += 1
        del s.facts[q['id']]; s.redirect[q['id']] = p['id']
        s._log('M', p['id'])
        if s.check and not ev_before[0] | ev_before[1] <= p['ev']: s.viol['I2'] += 1
        return p

    def _link(s, fid, target, typ):
        s.links.append((fid, target, typ)); s.link_types[typ] += 1; s._log('L', fid)

    def _close(s, f):
        s._touch(f); f['st'] = 'closed'; s._log('C', f['id'])

    def _closure(s, g):
        """Algorithm 3, step 4: merge closure over the candidate index (Lemma 2)"""
        while True:
            hit = None
            for c in reversed(s.candidates(g)):
                s.stat['match'] += 1
                if s.match(c, g): hit = c; break
            if hit is None: return g
            s.stat['closure_iters'] += 1
            g = s._merge(hit, g)

    def apply_closes(s, now):
        """Algorithm 3, step 0: Close operations whose closing time is due in stream time"""
        while s.pending and s.pending[0][0] <= now:
            t, fid, ver = heapq.heappop(s.pending)
            f = s.facts.get(fid)
            if f is None or f['ver'] != ver or f['st'] != 'active': continue
            s._close(f)   # Close removes the fact from F_act; it stays in I_x only as history

    def schedule(s, f):
        if f['close_t'] is not None:
            heapq.heappush(s.pending, (f['close_t'], f['id'], f['ver']))

    def _related(s, g):
        """step 5: link a new fact to the most recent fact of its referent that it does not match"""
        n = 0
        for x in reversed(s.bucket[g['ref']]):
            n += 1
            if s.L and n > s.L: break
            f = s.facts.get(x)
            if f is None or x == g['id']: continue
            if not s.match(f, g):
                s._link(g['id'], ('fact', x), 'related')
            return

    # ---------------------------------------------------------------- Algorithm 3
    def process(s, i, r):
        now = np.datetime64(r.created)
        if s.check: s._begin()
        if s.close_mode == 'event': s.apply_closes(now)                        # step 0
        f = dict(id=s.nextid, ref=s.refkey(r), desc=r.descriptor, tok=toks(s.text(r)), t0=now, t1=now,
                 ev={i}, st='active', ver=0,
                 close_t=(np.datetime64(r.closed) if r.closed == r.closed else None))  # step 1
        s.nextid += 1; s.n += 1; s.stat['transitions'] += 1
        g = None; new = False
        mu = getattr(r, 'unique_key', None)
        if mu is not None and mu == mu and mu in s.src:                         # step 2: same source record
            g = s.facts[s.find(s.rec2fact[s.src[mu]])]
            s._update(g, f, i, now); s.rec2fact[i] = g['id']
        elif s.close_mode == 'event':                                           # step 2: matching closed fact
            n = 0
            for x in reversed(s.bucket[f['ref']]):
                n += 1
                if s.L and n > s.L: break
                c = s.facts.get(x)
                if c is not None and c['st'] == 'closed' and s.match(c, f):
                    s.late_after_close += 1
                    if s.reopen:
                        s._update(c, f, i, now); s.rec2fact[i] = c['id']; g = c
                    break
        if mu is not None and mu == mu: s.src.setdefault(mu, i)
        if g is None:                                                           # step 3: Insert
            s._insert(f); s.rec2fact[i] = f['id']; g = f; new = True
        g = s._closure(g)                                                       # step 4
        if r.resolution_description: s._link(g['id'], ('rec', i), 'evidence')  # step 5
        if new and g is f and s.related_links: s._related(g)
        if s.close_mode == 'arrival' and f['close_t'] is not None:              # step 6
            if g['st'] == 'active': s._close(g)
        elif s.close_mode == 'event':
            s.schedule(g)
        if s.check: s._end(g)
        return g['id']

    def finish(s, end=None):
        if s.close_mode == 'event' and end is not None: s.apply_closes(end)

    # ---------------------------------------------------------------- runtime verification
    def _begin(s):
        s._before = {}; s._h0 = len(s.hist)

    def _end(s, g):
        # apply_closes ran inside this transition, so touched facts include closed ones
        # (I1) only facts changed in this transition can newly match; Close only shrinks F_act.
        #      g is checked against its whole bucket (no lookback), which also detects A4 failures.
        if g['st'] == 'active':
            for x in s.bucket[g['ref']]:
                f = s.facts.get(x)
                if f is not None and x != g['id'] and f['st'] == 'active' and s.match(f, g):
                    s.viol['I1'] += 1; break
        # (I2) the evidence of every fact touched in the transition is kept by its successor
        for fid, (st, ev) in s._before.items():
            succ = s.facts[s.find(fid)]
            if not ev <= succ['ev']: s.viol['I2'] += 1
            # (I4) a closed fact becomes active only if its evidence grew
            if st == 'closed' and s.find(fid) == fid and succ['st'] == 'active' and len(succ['ev']) <= len(ev):
                s.viol['I4'] += 1
        # (I3) history timestamps are non-decreasing
        prev = s.hist[s._h0 - 1][2] if s._h0 else 0
        for op, fid, t in s.hist[s._h0:]:
            if t < prev: s.viol['I3'] += 1
            prev = t
        # Lemma 1: |F_i| = n_I - m
        if len(s.facts) != s.ops['I'] - s.ops['M']: s.viol['Lemma1'] += 1

    def audit(s):
        """end-of-stream checks: evidence partition, (I1) residual, (I3) over the whole history"""
        allev = [i for f in s.facts.values() for i in f['ev']]
        out = dict(records=s.n, facts=len(s.facts), active=sum(f['st'] == 'active' for f in s.facts.values()),
                   evidence_is_partition=(len(allev) == len(set(allev)) == s.n),
                   every_record_in_successor=all(i in s.facts[s.find(s.rec2fact[i])]['ev'] for i in range(s.n)),
                   history_monotone=all(a[2] < b[2] for a, b in zip(s.hist, s.hist[1:])),
                   lemma1=(len(s.facts) == s.ops['I'] - s.ops['M']),
                   inserts_plus_updates_eq_records=(s.ops['I'] + s.ops['U'] == s.n),
                   links_stored=len(s.links) == s.ops['L'],
                   residual_I1=s.residual_I1())
        out['violations_per_transition'] = dict(s.viol)
        return out

    def residual_I1(s):
        """count active pairs that match (violations of I1); O(sum of bucket^2) over active facts"""
        by = defaultdict(list)
        for f in s.facts.values():
            if f['st'] == 'active': by[f['ref']].append(f)
        v = 0
        for L in by.values():
            L.sort(key=lambda f: f['t0'])
            for a in range(len(L)):
                for b in range(a + 1, len(L)):
                    if L[b]['t0'] - L[a]['t1'] > s.tt: break
                    if s.match(L[a], L[b]): v += 1
        return v

    def labels(s, n):
        return np.array([s.find(s.rec2fact[i]) for i in range(n)])
