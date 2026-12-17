#!/bin/sh
# Reproduce every table, figure and check of the paper from the repository root.
# Data: sh scripts/fetch_data.sh   (or: python scripts/use_frozen_data.py for the exact NYC window)
set -e
python tests/test_algorithm3.py            # unit tests of Algorithm 3
python scripts/run_nyc_main.py             # Tables II and III            -> results/nyc_main.json
python scripts/run_nyc_sweep.py            # sensitivity, Fig. 2, work counters -> results/nyc_sweep_scalability.json
python scripts/make_figure.py              # Fig. 2                       -> results/fig_scalability.pdf
python scripts/run_loghub.py               # Table VI                     -> results/loghub.json
python scripts/run_extraction.py           # Table IV (frozen data, 3 seeds) -> results/table4_extraction.json
python scripts/check_invariants.py         # (I1)-(I4), Lemma 1 after every transition -> results/invariants.json
python scripts/export_csv.py               # CSV copies of the tables     -> results/*.csv
python scripts/verify_paper_numbers.py     # every number of the paper vs results/ -> results/paper_numbers_check.csv
