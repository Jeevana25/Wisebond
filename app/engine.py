"""WiseBond engine. Decimal (prec 40) throughout; prices quoted per 100 face; yields are decimal fractions."""
import calendar
from datetime import date
from decimal import Decimal as D, getcontext
getcontext().prec = 40
from decimal import DefaultContext
DefaultContext.prec = 40  # worker threads inherit 40 digits (thread-local contexts default to 28 otherwise)
ENGINE_VERSION = "0.1.0"
CONVENTIONS = ["ACT/ACT ISDA", "ACT/ACT ICMA", "ACT/360", "ACT/365F", "30/360US", "30E/360"]
FREQS = {1, 2, 4, 12}

class BondError(ValueError):
    pass

def _eom(d): return d.day == calendar.monthrange(d.year, d.month)[1]

def add_months(d, m, anchor):
    y, mo = divmod(d.year * 12 + d.month - 1 + m, 12); mo += 1
    return date(y, mo, min(anchor, calendar.monthrange(y, mo)[1]))

def dcf(conv, d1, d2, ref_days=None, freq=None):
    if conv not in CONVENTIONS: raise BondError(f"Unsupported day-count '{conv}'")
    if d2 < d1: raise BondError("d2 before d1")
    n = D((d2 - d1).days)
    if conv == "ACT/360": return n / 360
    if conv == "ACT/365F": return n / 365
    if conv == "ACT/ACT ICMA":
        if not ref_days or not freq: raise BondError("ACT/ACT ICMA needs reference period and frequency")
        return n / (D(freq) * D(ref_days))
    if conv == "ACT/ACT ISDA":
        if d1.year == d2.year: return n / (366 if calendar.isleap(d1.year) else 365)
        y1 = 366 if calendar.isleap(d1.year) else 365
        y2 = 366 if calendar.isleap(d2.year) else 365
        return (D((date(d1.year + 1, 1, 1) - d1).days) / y1 + (d2.year - d1.year - 1)
                + D((d2 - date(d2.year, 1, 1)).days) / y2)
    a, b = d1.day, d2.day
    if conv == "30E/360": a, b = min(a, 30), min(b, 30)
    else:
        feb1 = d1.month == 2 and _eom(d1)
        if feb1 and d2.month == 2 and _eom(d2): b = 30
        if feb1: a = 30
        if b == 31 and a >= 30: b = 30
        if a == 31: a = 30
    return D(360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)) / 360

def validate(b):
    if b["face"] <= 0: raise BondError("face must be > 0")
    if b["coupon_rate"] < 0: raise BondError("coupon_rate must be >= 0")
    if b["freq"] not in FREQS: raise BondError("freq must be one of 1,2,4,12")
    if b["convention"] not in CONVENTIONS: raise BondError(f"Unsupported day-count '{b['convention']}'")
    if b["redemption"] <= 0: raise BondError("redemption must be > 0")
    if not b["issue"] <= b["settle"] < b["maturity"]: raise BondError("require issue <= settlement < maturity")

def schedule(b):
    """Periods (start, end, ref_start, ref_end). Backward from maturity; EOM rule; short first stub only."""
    step = 12 // b["freq"]; mat = b["maturity"]
    anchor = 31 if _eom(mat) else mat.day
    ends = [mat]; k = 1
    while True:
        d = add_months(mat, -k * step, anchor)
        if d <= b["issue"]: break
        ends.append(d); k += 1
    ends.reverse(); out = []
    merged = bool(b.get("long_first")) and len(ends) > 1 and add_months(ends[0], -step, anchor if ends[0] == mat else ends[0].day if not _eom(ends[0]) else 31) < b["issue"]
    if merged: ends.pop(0)
    for e in ends:
        rs = add_months(e, -step, anchor if e == mat else e.day if not _eom(e) else 31)
        out.append((max(rs, b["issue"]), e, rs, e))
    if merged: out[0] = (b["issue"],) + out[0][1:]
    return out

def _cf(b, p):
    s, e, rs, re_ = p
    return D(b["face"]) * b["coupon_rate"] * dcf(b["convention"], s, e, (re_ - rs).days, b["freq"])

def accrued(b):
    for s, e, rs, re_ in schedule(b):
        if s <= b["settle"] < e:
            return D(b["face"]) * b["coupon_rate"] * dcf(b["convention"], s, b["settle"], (re_ - rs).days, b["freq"])
    raise BondError("settlement outside schedule")

def cashflows(b, y=None):
    validate(b); per = [p for p in schedule(b) if p[1] > b["settle"]]
    f = b["freq"]; first = per[0]; w = D((first[1] - b["settle"]).days) / D((first[3] - first[2]).days)
    rows = []
    for i, p in enumerate(per):
        c = _cf(b, p); pr = D(b["face"]) * b["redemption"] / 100 if i == len(per) - 1 else D(0)
        ex = w + i
        row = dict(payment_date=p[1].isoformat(), accrual_start=p[0].isoformat(), accrual_end=p[1].isoformat(),
                   coupon=c, principal=pr, total=c + pr, t_years=ex / f)
        if y is not None:
            df = (1 + y / f) ** (-ex); row.update(discount_factor=df, present_value=(c + pr) * df)
        rows.append(row)
    return rows

def dirty_value(b, y):
    if 1 + y / b["freq"] <= 0: raise BondError("yield too negative")
    return sum(r["present_value"] for r in cashflows(b, y))

def price(b, y):
    validate(b); y = D(y); dv = dirty_value(b, y); ai = accrued(b); k = 100 / D(b["face"])
    return dict(clean=(dv - ai) * k, dirty=dv * k, accrued=ai * k, accrued_amount=ai, dirty_amount=dv,
                next_coupon=[p for p in schedule(b) if p[1] > b["settle"]][0][1].isoformat(),
                remaining_coupons=len([p for p in schedule(b) if p[1] > b["settle"]]))

def solve_ytm(b, clean, tol=D("1e-14"), max_iter=200):
    validate(b); clean = D(clean); lo, hi = D("-0.5"), D(5)
    f = lambda y: price(b, y)["clean"] - clean
    flo, fhi = f(lo), f(hi)
    if flo < 0 or fhi > 0: raise BondError("No yield in [-50%, 500%] reprices to the target (check price)")
    for i in range(1, max_iter + 1):
        mid = (lo + hi) / 2; fm = f(mid)
        if abs(fm) < tol or (hi - lo) < tol: break
        if fm > 0: lo = mid
        else: hi = mid
    err = f(mid)
    return dict(ytm=mid, iterations=i, converged=abs(err) < D("1e-8"), repricing_error=err)

def risk(b, y):
    """Analytical measures per 100 face. Periodic compounding at coupon frequency. DV01 = price drop per +1bp."""
    y = D(y); f = b["freq"]; rows = cashflows(b, y); dv = sum(r["present_value"] for r in rows)
    mac = sum(r["t_years"] * r["present_value"] for r in rows) / dv
    mod = mac / (1 + y / f)
    conv = sum(r["present_value"] * r["t_years"] * (r["t_years"] + D(1) / f) for r in rows) / dv / (1 + y / f) ** 2
    dirty100 = dv * 100 / D(b["face"])
    return dict(macaulay=mac, modified=mod, convexity=conv, dollar_duration=mod * dirty100,
                dv01=mod * dirty100 / 10000)

SHOCKS = [1, -1, 10, -10, 50, -50, 100, -100]
def sensitivity(b, y):
    y = D(y); base = price(b, y)["dirty"]; out = []
    for s in SHOCKS:
        yy = y + D(s) / 10000
        try: p = price(b, yy)["dirty"]; out.append(dict(shock_bps=s, dirty=p, change=p - base, pct=(p - base) / base * 100))
        except BondError as e: out.append(dict(shock_bps=s, error=str(e)))
    return out

def elasticity(obs):
    """obs: list of (date, price, qty). Percentage-change elasticity between consecutive observations."""
    warnings, vals = [], []
    obs = sorted(obs)
    for (d0, p0, q0), (d1, p1, q1) in zip(obs, obs[1:]):
        if p0 <= 0 or q0 <= 0: warnings.append(f"{d0}: non-positive price/quantity skipped"); continue
        dp = (D(p1) - D(p0)) / D(p0)
        if dp == 0: warnings.append(f"{d0}->{d1}: zero price change skipped"); continue
        vals.append(((D(q1) - D(q0)) / D(q0)) / dp)
    if not vals: return dict(elasticity=None, n_pairs=0, interpretation="Insufficient valid observations", warnings=warnings)
    e = sum(vals) / len(vals)
    interp = "Elastic (|e|>1)" if abs(e) > 1 else "Inelastic (|e|<1)" if abs(e) < 1 else "Unit elastic"
    return dict(elasticity=e, n_pairs=len(vals), interpretation=interp, warnings=warnings)


# ---- Yield curve (zero rates, annual compounding: DF = (1+z)^-t; linear interpolation of zero rates; no extrapolation)
def curve_validate(points):
    pts = sorted((D(t), D(z)) for t, z in points)
    if len(pts) < 2: raise BondError("curve needs at least 2 points")
    if any(t <= 0 for t, _ in pts) or len({t for t, _ in pts}) != len(pts): raise BondError("tenors must be > 0 and unique")
    if any(z <= -1 for _, z in pts): raise BondError("zero rate must be > -100%")
    return pts

def zero_rate(pts, t):
    t = D(t)
    if t < pts[0][0] or t > pts[-1][0]:
        raise BondError(f"tenor {t:.4f}y outside curve range [{pts[0][0]}, {pts[-1][0]}]; extrapolation not allowed")
    for (t0, z0), (t1, z1) in zip(pts, pts[1:]):
        if t0 <= t <= t1: return z0 + (z1 - z0) * (t - t0) / (t1 - t0)

def df(pts, t): return (1 + zero_rate(pts, t)) ** (-D(t))

def price_curve(b, pts):
    """Fixed-rate bond discounted on a zero curve at each cash-flow time. Floating-rate NOT supported."""
    validate(b); rows = cashflows(b); dv = sum(r["total"] * df(pts, r["t_years"]) for r in rows)
    ai = accrued(b); k = 100 / D(b["face"])
    return dict(clean=(dv - ai) * k, dirty=dv * k, accrued=ai * k)
