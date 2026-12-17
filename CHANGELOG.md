# Changelog

## v1.1.0 (December 2026), camera-ready

- Table IV: `scripts/run_extraction.py` (three seeds) on the frozen labeled data set
  `frozen/table4_labeled.csv.gz`; the original script and its output are kept unchanged in `scripts/original/`.
- All result files (JSON and CSV) are now part of the repository (`results/`); `scripts/export_csv.py`.
- Frozen copy of the NYC 311 window of the paper with SHA-256 checksums (`frozen/`, `scripts/use_frozen_data.py`).
- Algorithm 3 aligned with the paper (see `CONSISTENCY.md`): typed link set L_i with evidence and related
  links, Update for a re-arriving source record, reopening documented as Update, Close in stream time.
  Fact partitions and operator counts are identical to v1.0.0 on all configurations.
- Runtime verification of Theorem 1: `Repo(check=True)` and `scripts/check_invariants.py`.
- Work counters for the complexity analysis (entries scanned, match evaluations, closure iterations).
- Evidence sets are united smaller into larger (O(N log N) total); no change in results.
- Blind, stratified annotation protocol for Merge decisions (`annotation/`, `scripts/score_annotation.py`).
- Unit tests (`tests/test_algorithm3.py`); `run_all.sh`.

## v1.0.0 (16 December 2026)

- Initial release: Algorithm 3, Tables II, III, VI, Fig. 2, sensitivity study.
