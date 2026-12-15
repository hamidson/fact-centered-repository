# Fact-Centered Repository Management for Heterogeneous Data Streams

Reference implementation and experiment scripts for the paper

> *A Fact-Centered Model for Semantic Normalization and Incremental Repository Management of Heterogeneous Digital Data Streams in Multi-Agent Systems*, IEEE BigComp 2027.

The code implements Algorithm 3 of the paper (incremental repository maintenance with the Insert, Link, Merge, Update, and Close operators), the two ground-truth evaluations on NYC 311, the assumption audit, the threshold sensitivity study, the scalability study, and the second stream type (six labeled Loghub log streams).

## Repository layout

```
factrepo/
  load.py      NYC 311 loading, address normalization, agency duplicate marks
  repo.py      Algorithm 3: operators, merge closure, Close at closed_date, reopen via Update,
               counters for (A3) violations and residual (I1) violations
  evalgt.py    silver standard (same type + address, chained within 72 h) and pairwise P/R/F1;
               GROUP BY (type, borough, day) baseline
  common.py    run/evaluate helpers, DATA_DIR and RESULTS_DIR
scripts/
  fetch_data.sh               downloads all public data into data/
  run_nyc_main.py             Tables II and III
  run_nyc_sweep.py            theta_m x theta_t sensitivity and scalability prefixes
  run_loghub.py               Table VI (Loghub log streams)
  make_figure.py              Fig. 2 (scalability)
  make_annotation_sample.py   300 merge pairs for optional manual annotation
```

## Setup

Python 3.10 or newer.

```
pip install -r requirements.txt
sh scripts/fetch_data.sh
```

`fetch_data.sh` downloads the 100,000 NYC 311 requests created from 4 March 2024 onward, in timestamp order, through the NYC Open Data API, and the 2,000-line labeled samples of six Loghub streams. Raw data is not stored in this repository. NYC Open Data records can be updated after publication, so a later download may differ slightly from the one used in the paper (fetched in December 2026).

## Reproducing the paper

Run from the repository root. Results are written to `results/`.

| Paper item | Command | Output | Runtime (1 core) |
| --- | --- | --- | --- |
| Table II (operator counts), Table III (two ground truths) | `python scripts/run_nyc_main.py` | `nyc_main.json` | about 2 min |
| Sensitivity (Section VI-B), scalability (Section VI-D) | `python scripts/run_nyc_sweep.py` | `nyc_sweep_scalability.json` | about 4 min |
| Fig. 2 | `python scripts/make_figure.py` | `fig_scalability.pdf` | seconds |
| Table VI (Loghub) | `python scripts/run_loghub.py` | `loghub.json` | seconds |
| Annotation sample (optional) | `python scripts/make_annotation_sample.py` | `merge_annotation_sample.csv` | about 30 s |

Key results with the proposed configuration (address-level referent with reopening), N = 100,000:

| Quantity | Value |
| --- | --- |
| Final facts / volume reduction | 74,400 / 25.6% |
| Operators I / M / U / L / C | 88,725 / 14,325 / 11,275 / 98,684 / 63,609 |
| Silver precision / recall / F1 | 1.000 / 0.891 / 0.942 |
| Agency-confirmed duplicates merged vs. other records merged | 0.731 vs. 0.258 |
| Records matching an already closed fact (A3 violations) | 11,275 |
| Residual (I1) violations at the end of the stream | 0 |

Throughput depends on the machine; the paper reports a 2.1 GHz Xeon core.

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

## Not included

The four-class extraction comparison (Table IV of the paper) was run with separate scripts and is not part of this repository.

## License

MIT, see `LICENSE`. NYC 311 data: NYC Open Data terms of use. Loghub data: see the [Loghub repository](https://github.com/logpai/loghub).
