"""Unpack the frozen NYC 311 window used in the paper (frozen/nyc_*.csv.gz, fetched 17 December 2026
with scripts/fetch_data.sh) into data/ and verify the SHA-256 checksums in frozen/SHA256SUMS.
Use this instead of fetch_data.sh to obtain exactly the records behind Tables II and III, because
NYC Open Data records can be edited after publication. The Loghub samples are still downloaded
by fetch_data.sh (they are versioned upstream)."""
import gzip, hashlib, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F, D = os.path.join(ROOT, 'frozen'), os.environ.get('DATA_DIR', os.path.join(ROOT, 'data'))
os.makedirs(D, exist_ok=True)
sums = dict(l.split()[::-1] for l in open(os.path.join(F, 'SHA256SUMS')) if l.strip())
for n in ('nyc_0.csv', 'nyc_50000.csv'):
    b = gzip.open(os.path.join(F, n + '.gz')).read()
    ok = hashlib.sha256(b).hexdigest() == sums[n]
    open(os.path.join(D, n), 'wb').write(b)
    print(n, len(b), 'bytes, checksum', 'OK' if ok else 'MISMATCH')
    assert ok
