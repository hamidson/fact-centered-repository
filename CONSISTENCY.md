# Consistency of the mathematical model, Algorithm 3, and the implementation

This file maps every element of Section V of the paper to `factrepo/repo.py` and records what was
checked for release v1.1.0. Equation, step, and invariant numbers refer to the camera-ready paper.

## 1. State and operators

| Paper | Code (`factrepo/repo.py`) | Notes |
| --- | --- | --- |
| Λ_i = ⟨F_i, L_i, U_i⟩, Eq. (9) | `facts`, `links`, `hist` | v1.0.0 kept no L_i (Link was a counter only); v1.1.0 stores every link as `(fid, target, type)`. |
| st(f) ∈ {active, closed}; F_i^act | `fact['st']` | |
| f = ⟨k, s, r, h, t, d, w⟩, Eq. (3) | `id`, agent = one `Repo`, `ref`, `desc`/`tok`, `t0`/`t1`, `ev`, (w) | d is the set of record indices; w = 1 for every record in all experiments, so max(w_p, w_q) is trivially kept. |
| match(f, f′), Eq. (10) | `match()` = `ref` equal ∧ `dt() ≤ θ_t` ∧ `sigma() ≥ θ_m` | `dt` is the gap between the interval markers, 0 for overlap; σ = token Jaccard, 1 for identical descriptors. |
| Insert I, Eqs. (11)–(12) | `_insert()` followed by `_closure()` | Realized as insertion + merge closure in one transition (paper, text before Algorithm 3). |
| Merge M, Eqs. (13)–(14), f*_pq | `_merge(p, q)` | Keeps k_p, r_p, h_p of the fact already in the repository; t_p ⊔ t_q as `[min t0, max t1]`; d_p ∪ d_q. The run-time counter `merge_kept_newer_key` is 0 in every run, i.e. the **older** key is always kept. |
| Link L | `_link()` | Two types: `evidence` (record carrying an agency resolution; Table II "Evidentiary Link") and `related` (a new fact and the latest non-matching fact of its referent, Algorithm 3 step 5). Links never change F_i. |
| Update U | `_update()` | Adds the new record to d(f′) (e ⊄ d(f′) holds because records are new), widens t(f′), reopens a closed fact, and takes the new record's closing time. |
| Close C | `_close()`, `apply_closes()`, `schedule()` | Guarded by closing evidence (closed_date). Fires in stream time: due Closes are applied when the first record with τ ≥ closing time arrives (step 1). A merged fact closes when all of its reports are closed. |
| U_i entries (o, k, τ_proc) | `hist` via `_log()` | τ_proc is a per-agent monotone counter. |

## 2. Algorithm 3, step by step

| Step (paper) | Code (`process()`) |
| --- | --- |
| 1 apply due Closes; f ← Φ_i(x) | `apply_closes(now)`; build `f` from the record |
| 2 same source record μ → Update | `src[mu]` lookup → `_update()` (exercised by `tests/test_algorithm3.py`; never triggered on NYC 311 because `load_nyc` keeps one row per `unique_key`) |
| 2 closed f′ ∈ Ix(f) with match → Update (reopen) | backward scan of the referent bucket → `_update()`; counted in `late_after_close` (A3 violations); disabled in the "no reopen" ablation |
| 3 Insert | `_insert()` |
| 4 merge closure | `_closure()` |
| 5 evidence link; related link for a new fact | `_link(..., 'evidence')`, `_related()` |
| 6 schedule Close at the closing time | `schedule()` (`close_mode='event'`) |
| 7 history | `_log()` in every operator |

## 3. Discrepancies found in v1.0.0 and how they were resolved

| # | Discrepancy | Resolution | Effect on reported numbers |
| --- | --- | --- | --- |
| 1 | Link was only a counter; L_i was not stored and no fact-to-fact links existed, although Eq. (9), the Link definition, and step 5 describe typed relations. | L_i stored; evidence and related links implemented. | None. Evidentiary links unchanged (98,684 at N = 100,000); 10,200 related links added. |
| 2 | Reopening a closed fact by a matching report (used for Tables II–III) was not part of Algorithm 3, which only reopened on a re-arriving source record. | Algorithm 3 step 2 now has both cases; text of Section V-A updated. | None. |
| 3 | Algorithm 3 step 6 said Close fires when x carries closing evidence; the code closes at closed_date in stream time. | Algorithm 3 steps 1 and 6 now say so. | None. |
| 4 | Step 2 (re-arriving source record) was not implemented. | Implemented and unit-tested. | None (not triggered on NYC 311 or Loghub). |
| 5 | Update also extends the temporal marker, which the paper did not state. | Paper: "widens t(f′) to cover it". | None. |
| 6 | (I1) was only checked at the end of the stream, although Theorem 1 is about every transition. | `Repo(check=True)` checks (I1)–(I4) and Lemma 1 after every transition; `scripts/check_invariants.py`. | New result, Section VI-B. |
| 7 | Evidence union copied q into p regardless of size (quadratic worst case) and copied both sets for an assertion on every merge. | Union smaller into larger; the assertion runs only with `check=True`. | None (same sets, same partition); required for the O(N log N) term of Proposition 1. |

Regression check: on the 100,000-record window, v1.0.0 and v1.1.0 give identical per-record fact labels
and identical Insert/Merge/Update/Close counts for all four configurations of Table III
(`address_referent_reopen`, `address_referent`, `location_cell_reopen`, `category_referent`).

## 4. Invariants (Theorem 1) checked at run time

`results/invariants.json`, 16 runs, 344,000 transitions:

| Run | (I1) | (I2) | (I3) | (I4) | Lemma 1 | Unbounded lookback gives the same partition |
| --- | --- | --- | --- | --- | --- | --- |
| NYC address + reopen (100,000) | 0 | 0 | 0 | 0 | 0 | yes |
| NYC address, no reopen (100,000) | 0 | 0 | 0 | 0 | 0 | yes |
| NYC ~100 m cell + reopen (100,000) | 0 | 0 | 0 | 0 | 0 | yes |
| NYC category referent (20,000) | **23** | 0 | 0 | 0 | 0 | n/a (lookback binds) |
| Loghub, 6 streams × θ_t ∈ {60 s, 600 s} | 0 | 0 | 0 | 0 | 0 | n/a |

The category-level run is the case Theorem 1 excludes: its 1,200-entry lookback is smaller than the
referent buckets (up to 5,920 entries), so (A4) fails and (I1) can fail, while (I2)–(I4) still hold, as
part (a) of the theorem states. End-of-stream checks pass in every run: the evidence sets partition the
records, every record lies in the evidence of its successor fact, n_I + n_U = N, and U_i is monotone.

## 5. Complexity (Section V-C, Proposition 1)

Per record, Algorithm 3 scans b_x ≤ L index entries in steps 2, 4, and 5 and rescans after each merge;
match costs O(ℓ). Measured counters (`results/scalability.csv`):

| N | address: entries scanned / record | address: matches / record | category: entries / record | category: matches / record |
| --- | --- | --- | --- | --- |
| 5,000 | 1.5 | 0.14 | 67.5 | 3.8 |
| 20,000 | 2.5 | 0.20 | 283.6 | 5.2 |
| 100,000 | 6.7 | 0.28 | 902.6 | 6.7 |

The scan grows with N because buckets keep closed and merged-away entries until the lookback of
1,200 cuts them off, which explains the throughput decline in Fig. 2(b) and the 4.3× slowdown of the
category referent.
