"""Measures how long large files take and how much memory they need: python -m tests.measure_size ROWS"""
import resource
import sys
import time

import numpy as np
import pandas as pd

from enhancex import data, filters

n = int(sys.argv[1])
r = np.random.default_rng(0)
df = pd.DataFrame({f"n{i}": r.normal(size=n).round(4) for i in range(8)} | {"city": r.choice(["Pune", " Delhi", "Mumbai"], n), "code": r.integers(0, 10**9, n).astype(str)})
body = df.to_csv(index=False).encode()
del df


def timed(name, fn):
    t = time.time()
    out = fn()
    print(f"{name}: {time.time() - t:.1f}s")
    return out


print(f"{n:,} rows, {len(body) / 1e6:.0f} MB CSV")
table = timed("read", lambda: data.read_raw(body, "csv"))
timed("profile", lambda: data.profile(table))
after = timed("filter", lambda: filters.run("outliers", {"columns": ["n0"], "action": "remove"}, table))[0]
timed("before and after charts", lambda: filters.compare(table, after, ["n0"]))
print(f"peak memory: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB")
