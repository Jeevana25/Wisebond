import statistics as st, sys, time, platform
from datetime import date
from decimal import Decimal as D
sys.path.insert(0, ".")
from app import engine as E
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
b = dict(face=D(1000), coupon_rate=D("0.05"), issue=date(2020, 1, 15), settle=date(2024, 3, 10),
         maturity=date(2030, 7, 15), freq=2, convention="ACT/ACT ICMA", redemption=D(100))
lat = []; t0 = time.perf_counter()
for i in range(N):
    t = time.perf_counter(); E.price(b, D("0.04") + D(i % 50) / 10000); lat.append((time.perf_counter() - t) * 1000)
tot = time.perf_counter() - t0; lat.sort(); q = lambda p: lat[int(p * (N - 1))]
print(f"python {platform.python_version()} {platform.machine()} | n={N} total={tot:.2f}s throughput={N/tot:.0f}/s "
      f"mean={st.mean(lat):.3f}ms p50={q(.5):.3f} p95={q(.95):.3f} p99={q(.99):.3f}  (single-thread, engine only, yield->price)")
