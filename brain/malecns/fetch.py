"""Chunked, resumable download from the MaleCNS public bucket.

A single long HTTPS stream stalls here (0 CPU, no bytes), so each chunk is its
own Range request: a stall only costs one chunk, and an existing partial file is
resumed rather than restarted.
"""
import os
import time
import urllib.request

BASE = "https://storage.googleapis.com/flyem-male-cns/v1.0/connectome-data/flat-connectome/"
FILES = [
    "body-annotations-male-cns-v1.0-minconf-0.5.feather",
    "connectome-weights-male-cns-v1.0-minconf-0.5.feather",
    "body-neurotransmitters-male-cns-v1.0.feather",
]
CHUNK = 4 << 20
RETRIES = 6
HERE = os.path.dirname(os.path.abspath(__file__))


def head(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return int(r.headers["Content-Length"])


def fetch(url, dest, total):
    have = os.path.getsize(dest) if os.path.exists(dest) else 0
    if have >= total:
        print(f"  already complete ({have/1e6:.0f} MB)")
        return
    mode = "ab" if have else "wb"
    t0 = time.time()
    with open(dest, mode) as f:
        pos = have
        while pos < total:
            end = min(pos + CHUNK - 1, total - 1)
            ok = False
            last = None
            for attempt in range(RETRIES):
                try:
                    req = urllib.request.Request(
                        url, headers={"User-Agent": "curl/8", "Range": f"bytes={pos}-{end}"})
                    with urllib.request.urlopen(req, timeout=45) as r:
                        data = r.read()
                    if len(data) != end - pos + 1:
                        raise IOError(f"short read {len(data)} != {end-pos+1}")
                    f.write(data)
                    f.flush()
                    pos = end + 1
                    ok = True
                    break
                except Exception as e:  # network hiccup: retry the same chunk
                    last = e
                    time.sleep(1.5 * (attempt + 1))
            if not ok:
                raise SystemExit(f"chunk {pos} failed after {RETRIES} tries: {last}")
            if pos % (40 << 20) < CHUNK:
                rate = pos / max(1e-9, time.time() - t0)
                print(f"  {pos/1e6:7.0f}/{total/1e6:.0f} MB  {rate:.2f} MB/s", flush=True)
    print(f"  done {total/1e6:.0f} MB in {time.time()-t0:.0f}s", flush=True)


for name in FILES:
    url = BASE + name
    dest = os.path.join(HERE, name)
    print(name, flush=True)
    total = head(url)
    print(f"  size {total/1e6:.1f} MB", flush=True)
    fetch(url, dest, total)

print("ALL DONE")
