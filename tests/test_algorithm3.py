"""Unit tests of Algorithm 3 on small synthetic streams. Run: python -m pytest tests  (or python tests/test_algorithm3.py)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd
from factrepo.repo import Repo

T0 = pd.Timestamp('2024-03-04 00:00')


def stream(rows):
    """rows: (unique_key, hours, descriptor, address, closed_hours or None, resolution)"""
    d = pd.DataFrame([dict(unique_key=k, created=T0 + pd.Timedelta(hours=h), descriptor=desc, addr=a,
                           closed=(T0 + pd.Timedelta(hours=c)) if c is not None else pd.NaT,
                           resolution_description=res, complaint_type='Noise', borough='B', incident_zip='1')
                      for k, h, desc, a, c, res in rows])
    return d


def run(d, **kw):
    kw = {'ref': 'ct_addr', 'check': True, **kw}
    R = Repo(**kw)
    for i, r in enumerate(d.itertuples()): R.process(i, r)
    a = R.audit()
    assert a['violations_per_transition'] == {}, a
    assert a['evidence_is_partition'] and a['every_record_in_successor'] and a['history_monotone'] and a['lemma1']
    return R, R.labels(len(d)), a


def test_merge_keeps_older_key_and_unions_evidence():
    R, lab, a = run(stream([('a', 0, 'Loud Music', 'X ST', None, 'r'), ('b', 5, 'Loud Music', 'X ST', None, '')]))
    assert lab[0] == lab[1] == 0                      # older key k_p kept
    f = R.facts[0]
    assert f['ev'] == {0, 1} and f['t0'] == pd.Timestamp(T0) and R.ops['M'] == 1
    assert R.link_types['evidence'] == 1             # only record 0 carries a resolution


def test_different_referent_or_window_is_not_merged_but_related():
    R, lab, a = run(stream([('a', 0, 'Loud Music', 'X ST', None, ''), ('b', 100, 'Loud Music', 'X ST', None, ''),
                            ('c', 101, 'Loud Music', 'Y ST', None, '')]))
    assert len(set(lab)) == 3 and R.ops['M'] == 0
    assert ('fact', 0) in [t for f, t, ty in R.links if f == 1 and ty == 'related']   # same referent, outside theta_t


def test_bridging_record_triggers_merge_closure():
    # 'a' and 'b' are 100 h apart (no match); the late record 'c' lies between them and matches
    # both, so one transition performs two merges (Lemma 2) and leaves a single fact
    R, lab, a = run(stream([('a', 0, 'Loud Music', 'X ST', None, ''), ('b', 100, 'Loud Music', 'X ST', None, ''),
                            ('c', 50, 'Loud Music', 'X ST', None, '')]))
    assert len(set(lab)) == 1 and R.ops['M'] == 2 and lab[2] == 0


def test_report_after_close_reopens_via_update():
    rows = [('a', 0, 'Loud Music', 'X ST', 2, ''), ('b', 10, 'Loud Music', 'X ST', 12, '')]
    R, lab, a = run(stream(rows), reopen=True)
    assert R.late_after_close == 1 and R.ops['U'] == 1 and R.ops['I'] == 1 and R.ops['C'] == 1
    assert lab[0] == lab[1] and R.facts[0]['st'] == 'active'          # (I4): reopened with grown evidence
    R2, lab2, _ = run(stream(rows), reopen=False)
    assert R2.late_after_close == 1 and lab2[0] != lab2[1]            # without reopening: a new fact


def test_same_source_record_is_an_update_not_an_insert():
    # record 'a' arrives twice (e.g. a status change): Algorithm 3, step 2
    R, lab, a = run(stream([('a', 0, 'Loud Music', 'X ST', None, ''), ('b', 1, 'Banging', 'Z ST', None, ''),
                            ('a', 3, 'Loud Music', 'X ST', None, 'closed')]))
    assert R.ops['I'] == 2 and R.ops['U'] == 1 and len(R.facts) == 2 and lab[0] == lab[2]
    assert a['inserts_plus_updates_eq_records']


def test_close_fires_in_stream_time():
    R, lab, a = run(stream([('a', 0, 'Loud Music', 'X ST', 5, ''), ('b', 1, 'Other', 'Y ST', None, ''),
                            ('c', 6, 'Other', 'Z ST', None, '')]))
    assert R.facts[0]['st'] == 'closed' and R.ops['C'] == 1           # closed on the arrival at 6 h, not at 0 h


if __name__ == '__main__':
    for k, v in list(globals().items()):
        if k.startswith('test_'): v(); print('ok', k)
