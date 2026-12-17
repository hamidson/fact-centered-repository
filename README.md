# Fact-Centered Repository Management for Heterogeneous Data Streams

Reference implementation and experiment scripts for the paper

> *A Fact-Centered Model for Semantic Normalization and Incremental Repository Management of Heterogeneous Digital Data Streams in Multi-Agent Systems*, IEEE BigComp 2027.

The code implements Algorithm 3 of the paper (incremental repository maintenance with the Insert, Link, Merge, Update, and Close operators) and every experiment of the paper: the two ground-truth evaluations on NYC 311 (Tables II and III), the assumption audit, the per-transition check of the invariants of Theorem 1, the threshold sensitivity study, the scalability study and complexity counters (Fig. 2, Proposition 1), the second stream type (six labeled Loghub log streams, Table VI), and the three-way extraction comparison (Table IV). All result files are included in `results/`.

`CONSISTENCY.md` maps the mathematical model and Algorithm 3 to the code, line by line, and lists what changed in v1.1.0.

## Repository layout

```
factrepo/
  load.py      NYC 311 loading, address normalization, agency duplicate marks
  repo.py      Algorithm 3: Insert, Link (typed L_i), Merge, Update (re-arriving record, reopen),
               Close in stream time; history U_i; per-transition checks of (I1)-(I4) and Lemma 1;
               counters for (A3) violations, residual (I1) violations and work (complexity)
  evalgt.py    silver standard (same type + address, chained within 72 h) and pairwise P/R/F1;
               GROUP BY (type, borough, day) baseline
  logs.py      Loghub stream preparation: online template miner (P_i), referents, ground truth
  common.py    run/evaluate helpers, DATA_DIR and RESULTS_DIR
scripts/
  fetch_data.sh               downloads all public data into data/
  use_frozen_data.py          unpacks the exact NYC 311 window of the paper from frozen/ (checksummed)
  run_nyc_main.py             Tables II and III
  run_nyc_sweep.py            theta_m x theta_t sensitivity, scalability prefixes, work counters
  run_loghub.py               Table VI (Loghub log streams)
  run_extraction.py           Table IV (three-way extraction comparison, seeds 42, 7, 123)
  check_invariants.py         Theorem 1 checked after every transition (Section VI-B)
  make_figure.py              Fig. 2 (scalability)
  export_csv.py               CSV copies of all tables
  make_annotation_sample.py   blind, stratified sample of 300 pairs for annotating Merge decisions
  score_annotation.py         Cohen's kappa and merge precision with Wilson intervals
  original/                   the original Table IV script and its September 2026 output, unchanged
frozen/                       exact input data of the paper (gzip) and SHA256SUMS
results/                      all result files (JSON and CSV) of the paper
annotation/                   annotation guidelines, blind sheet and (separate) key
tests/                        unit tests of Algorithm 3
run_all.sh                    runs everything above
```

## Setup

Python 3.10 or newer.

```
pip install -r requirements.txt
sh scripts/fetch_data.sh
```

`fetch_data.sh` downloads the 100,000 NYC 311 requests created from 4 March 2024 onward, in timestamp order, through the NYC Open Data API, and the 2,000-line labeled samples of six Loghub streams. NYC Open Data records can be edited after publication, so a later download may differ slightly from the one used in the paper. To use exactly the paper's records, run `python scripts/use_frozen_data.py` after `fetch_data.sh`: it replaces the NYC files in `data/` with the copies in `frozen/` (fetched 17 December 2026) and verifies their checksums.

Table IV uses a different sample: the 150,000 newest requests at the time of the original run (September 2026), of which 72,607 fall into the four classes and have a resolution text. That query cannot be repeated (it is relative to the current date), so the labeled data set written by the original script is frozen in `frozen/table4_labeled.csv.gz` and `run_extraction.py` reads it. `scripts/original/` holds the original script and its output unchanged.

## Reproducing the paper

Run from the repository root. Results are written to `results/`.

`sh run_all.sh` runs everything. Individually:

| Paper item | Command | Output | Runtime (1 core) |
| --- | --- | --- | --- |
| Table II (operator counts), Table III (two ground truths) | `python scripts/run_nyc_main.py` | `nyc_main.json`, `table2_*.csv`, `table3_*.csv` | about 2 min |
| Sensitivity (VI-B), scalability and work counters (VI-D, Proposition 1) | `python scripts/run_nyc_sweep.py` | `nyc_sweep_scalability.json`, `sensitivity_theta.csv`, `scalability.csv` | about 5 min |
| Fig. 2 | `python scripts/make_figure.py` | `fig_scalability.pdf` | seconds |
| Table IV (extraction comparison) | `python scripts/run_extraction.py` | `table4_extraction.json`, `table4_extraction_summary.csv`, `table4_predictions_seed42.csv` | about 1 min |
| Table VI (Loghub) | `python scripts/run_loghub.py` | `loghub.json`, `table6_loghub.csv` | seconds |
| Invariant check of Theorem 1 (VI-B) | `python scripts/check_invariants.py` | `invariants.json`, `invariants.csv` | about 2 min |
| CSV copies of the tables | `python scripts/export_csv.py` | `*.csv` | seconds |
| Unit tests of Algorithm 3 | `python tests/test_algorithm3.py` (or `pytest tests`) | | seconds |
| Annotation sample | `python scripts/make_annotation_sample.py` | `annotation/merge_annotation_sheet.csv`, `..._key.csv` | about 30 s |

Key results with the proposed configuration (address-level referent with reopening), N = 100,000:

| Quantity | Value |
| --- | --- |
| Final facts / volume reduction | 74,400 / 25.6% |
| Operators I / M / U / L / C | 88,725 / 14,325 / 11,275 / 98,684 / 63,609 |
| Silver precision / recall / F1 | 1.000 / 0.891 / 0.942 |
| Agency-confirmed duplicates merged vs. other records merged | 0.731 vs. 0.258 |
| Records matching an already closed fact (A3 violations) | 11,275 |
| Residual (I1) violations at the end of the stream | 0 |
| (I1)-(I4) and Lemma 1 violations, checked after each of the 100,000 transitions | 0 |
| Index entries scanned / match evaluations per record | 6.7 / 0.28 (category referent: 902.6 / 6.7) |

Table IV, mean of seeds 42, 7, 123 (macro P / R / F1): rule-based 0.778 / 0.528 / 0.468, TF-IDF + logistic regression 0.862 / 0.870 / 0.862, proposed hybrid 0.835 / 0.860 / 0.843; McNemar test LR vs. hybrid p < 1e-29 for every seed.

Throughput depends on the machine; the paper reports a 2.1 GHz Xeon core. All other numbers are deterministic.

## Configurations

`Repo(...)` in `factrepo/repo.py` takes:

| Argument | Values |
| --- | --- |
| `ref` | `ct_addr` (complaint type + normalized address, the paper's default), `ct_cell` (~100 m lat/lon cell), `ct_borough` (category level), `ct` (single key, used for logs) |
| `theta_m`, `theta_t_h` | similarity threshold (identical descriptors count as 1) and temporal window in hours; defaults 0.45 and 72 |
| `lookback` | candidate-index size per referent bucket; default 1,200; 0 means unbounded |
| `close_mode` | `event` (Close at `closed_date` in stream time), `arrival`, or `none` |
| `reopen` | if true, a report matching a closed fact reopens it through Update |

## Ground truths

1. **Agency-confirmed duplicates.** NYC agencies mark some requests as duplicates in `resolution_description`. The text is used only for evaluation, never by the pipeline. Only marked records created after a 72-hour warm-up count, because their originals may predate the window.
2. **Silver standard.** Two requests are linked when they share complaint type and normalized address and follow each other within 72 h. It shares the address-level referent, so it measures the effect of the similarity, the time window, Close, and the candidate search, not the referent choice.

For the Loghub streams, the manually labeled event templates serve as ground truth; the pipeline mines its own templates and never sees the labels.

## Independent annotation of Merge decisions

The agency duplicate marks measure recall only, and the silver standard shares the referent, so merge precision needs independent judgment. `scripts/make_annotation_sample.py` draws a blind, stratified sample of 300 record pairs (150 proposed merges, 75 category-only merges, 75 unmerged same-address pairs within 7 days); annotators see neither the stratum nor the model decision. Follow `annotation/GUIDELINES.md`, then run `python scripts/score_annotation.py`.

## License

MIT, see `LICENSE`. NYC 311 data: NYC Open Data terms of use. Loghub data: see the [Loghub repository](https://github.com/logpai/loghub).
