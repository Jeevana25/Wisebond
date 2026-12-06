import os, tempfile
os.environ["WISEBOND_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from datetime import date
from decimal import Decimal as D
import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, strategies as st
from app import engine as E
from app.main import app
client = TestClient(app)

def bond(**k):
    b = dict(face=D(1000), coupon_rate=D("0.05"), issue=date(2020, 1, 15), settle=date(2024, 3, 10),
             maturity=date(2030, 7, 15), freq=2, convention="30/360US", redemption=D(100)); b.update(k); return b

def test_daycounts():
    assert E.dcf("30/360US", date(2024, 1, 31), date(2024, 3, 31)) == D(60) / 360
    assert E.dcf("30E/360", date(2024, 1, 31), date(2024, 3, 31)) == D(60) / 360
    assert E.dcf("ACT/ACT ISDA", date(2020, 1, 1), date(2021, 1, 1)) == 1
    assert E.dcf("ACT/360", date(2024, 1, 1), date(2024, 3, 1)) == D(60) / 360
    assert E.dcf("ACT/365F", date(2024, 1, 1), date(2025, 1, 1)) == D(366) / 365
    assert E.dcf("ACT/ACT ICMA", date(2024, 1, 15), date(2024, 7, 15), 182, 2) == D(1) / 2
    with pytest.raises(E.BondError): E.dcf("ACT/ACT ICMA", date(2024, 1, 1), date(2024, 2, 1))
    with pytest.raises(E.BondError): E.dcf("BOGUS", date(2024, 1, 1), date(2024, 2, 1))

@pytest.mark.parametrize("c", E.CONVENTIONS)
def test_identity_and_no_late_cashflows(c):
    b = bond(convention=c); p = E.price(b, D("0.04"))
    assert abs(p["clean"] + p["accrued"] - p["dirty"]) < D("1e-30")
    assert all(r["payment_date"] <= b["maturity"].isoformat() for r in E.cashflows(b, D("0.04")))

def test_par_bond_on_coupon_date():
    b = bond(issue=date(2024, 1, 15), settle=date(2024, 7, 15), maturity=date(2029, 1, 15), convention="ACT/ACT ICMA")
    assert abs(E.price(b, D("0.05"))["clean"] - 100) < D("1e-9")

def test_eom_and_stub():
    b = bond(issue=date(2024, 1, 10), settle=date(2024, 1, 10), maturity=date(2026, 2, 28), freq=2)
    s = E.schedule(b); assert s[0][0] == date(2024, 1, 10) and s[-1][1] == date(2026, 2, 28)

def test_zero_coupon_and_negative_yield():
    b = bond(coupon_rate=D(0)); assert E.price(b, D("-0.01"))["clean"] > E.price(b, D("0.01"))["clean"]

def test_ytm_roundtrip():
    b = bond(); r = E.solve_ytm(b, D("97.25"))
    assert r["converged"] and abs(E.price(b, r["ytm"])["clean"] - D("97.25")) < D("1e-8")
    with pytest.raises(E.BondError): E.solve_ytm(b, D("100000"))

def test_risk_vs_repricing():
    b = bond(); y = D("0.045"); r = E.risk(b, y); p0 = E.price(b, y)["dirty"]
    pu, pd = E.price(b, y + D("0.0001"))["dirty"], E.price(b, y - D("0.0001"))["dirty"]
    assert abs(r["dv01"] - (pd - pu) / 2) < D("1e-5")
    assert abs(r["convexity"] - (pu + pd - 2 * p0) / p0 / D("1e-8")) / r["convexity"] < D("0.01")

@settings(max_examples=40, deadline=None)
@given(y1=st.integers(-100, 1500), y2=st.integers(-100, 1500))
def test_monotone(y1, y2):
    b = bond(); lo, hi = sorted((y1, y2))
    assert E.price(b, D(lo) / 10000)["dirty"] >= E.price(b, D(hi) / 10000)["dirty"]

def test_determinism():
    assert E.price(bond(), D("0.05")) == E.price(bond(), D("0.05"))

def test_validation():
    for bad in (bond(face=D(0)), bond(freq=3), bond(settle=date(2031, 1, 1)), bond(issue=date(2025, 1, 1))):
        with pytest.raises(E.BondError): E.validate(bad)

def test_elasticity():
    r = E.elasticity([(date(2024, 1, 1), 10, 100), (date(2024, 2, 1), 11, 90), (date(2024, 3, 1), 11, 90)])
    assert r["n_pairs"] == 1 and abs(r["elasticity"] + 1) < D("1e-9") and r["warnings"]
    assert E.elasticity([])["elasticity"] is None

PAYLOAD = dict(face="1000", coupon_rate_pct="5", issue="2020-01-15", settle="2024-03-10", maturity="2030-07-15",
               freq=2, convention="30/360US", yield_pct="4")
def test_api():
    assert client.get("/api/v1/health").json()["status"] == "ok"
    r = client.post("/api/v1/price", json=PAYLOAD).json(); assert D(r["clean"]) > 0
    p2 = dict(PAYLOAD, clean_price=r["clean"]); del p2["yield_pct"]
    assert abs(D(client.post("/api/v1/price", json=p2).json()["ytm_pct"]) - 4) < D("1e-6")
    assert len(client.post("/api/v1/analytics/sensitivity", json=PAYLOAD).json()) == 8
    assert "dv01" in client.post("/api/v1/analytics/risk", json=PAYLOAD).json()
    assert client.post("/api/v1/price", json=dict(PAYLOAD, convention="X")).json()["error"]
    bid = client.post("/api/v1/bonds", json=PAYLOAD).json()["id"]
    assert client.get(f"/api/v1/bonds/{bid}").status_code == 200
    assert client.delete(f"/api/v1/bonds/{bid}").status_code == 200 and client.get(f"/api/v1/bonds/{bid}").status_code == 404
    assert len(client.get("/api/v1/audit").json()) > 0

def test_batch_isolation_and_order():
    bad = dict(PAYLOAD, freq=3)
    out = client.post("/api/v1/price/batch", json=[PAYLOAD, bad, PAYLOAD]).json()
    assert [o["ok"] for o in out] == [True, False, True] and out[0]["result"] == out[2]["result"]
    csv_txt = "face,coupon_rate_pct,issue,settle,maturity,freq,convention,yield_pct\n1000,5,2020-01-15,2024-03-10,2030-07-15,2,ACT/360,4\n"
    assert client.post("/api/v1/price/batch/csv", content=csv_txt).json()[0]["ok"]

def test_elasticity_api():
    r = client.post("/api/v1/analytics/elasticity", json=[dict(date="2024-01-01", price="10", quantity="100"),
                    dict(date="2024-02-01", price="11", quantity="90")]).json()
    assert r["n_pairs"] == 1

# ---- additions: curves, long stub, concurrency, properties
from concurrent.futures import ThreadPoolExecutor
CURVE = dict(name="t", source="unit-test", synthetic=True, points=[dict(tenor_years="0.25", zero_rate_pct="3"), dict(tenor_years="10", zero_rate_pct="5")])

def test_curve_interp_and_no_extrapolation():
    pts = E.curve_validate([(1, D("0.03")), (3, D("0.05"))])
    assert E.zero_rate(pts, 2) == D("0.04") and abs(E.df(pts, 2) - D("1.04") ** -2) < D("1e-30")
    with pytest.raises(E.BondError): E.zero_rate(pts, 5)
    with pytest.raises(E.BondError): E.curve_validate([(1, D("0.03"))])
    with pytest.raises(E.BondError): E.curve_validate([(1, D("0.03")), (1, D("0.04"))])

def test_flat_curve_matches_yield_pricing():
    b = bond(freq=1, convention="ACT/ACT ICMA"); pts = [(D("0.01"), D("0.04")), (D(30), D("0.04"))]
    assert abs(E.price_curve(b, pts)["dirty"] - E.price(b, D("0.04"))["dirty"]) < D("1e-20")

def test_long_vs_short_stub():
    b = bond(issue=date(2024, 1, 10), settle=date(2024, 1, 10), maturity=date(2026, 7, 15))
    short, long_ = E.schedule(b), E.schedule(dict(b, long_first=True))
    assert len(long_) == len(short) - 1 and short[0][1] == date(2024, 1, 15) and long_[0][:2] == (date(2024, 1, 10), date(2024, 7, 15))
    assert sum(r["principal"] for r in E.cashflows(dict(b, long_first=True), D("0.04"))) == 1000

@settings(max_examples=15, deadline=None)
@given(y=st.integers(-100, 1200), c=st.sampled_from(E.CONVENTIONS))
def test_ytm_roundtrip_property(y, c):
    b = bond(convention=c); p = E.price(b, D(y) / 10000)["clean"]
    assert abs(E.solve_ytm(b, p)["ytm"] - D(y) / 10000) < D("1e-9")

def test_thread_precision_and_isolation():
    ref = E.price(bond(), D("0.04"))
    with ThreadPoolExecutor(8) as ex: outs = list(ex.map(lambda _: E.price(bond(), D("0.04")), range(32)))
    assert all(o == ref for o in outs)
    with ThreadPoolExecutor(8) as ex: rs = list(ex.map(lambda _: client.post("/api/v1/price", json=PAYLOAD).json(), range(16)))
    assert all(r == rs[0] for r in rs)

def test_curve_and_market_api():
    cid = client.post("/api/v1/market-data/curves", json=CURVE).json()["id"]
    c = client.get(f"/api/v1/market-data/curves/{cid}").json(); assert c["synthetic"] and len(c["points"]) == 2
    assert client.get(f"/api/v1/market-data/curves/{cid}/interpolate?tenor=5").status_code == 200
    assert client.get(f"/api/v1/market-data/curves/{cid}/interpolate?tenor=20").status_code == 422
    r = client.post("/api/v1/price/curve", json=dict(PAYLOAD, curve_id=cid)).json(); assert D(r["clean"]) > 0 and r["curve_version"] == 1
    assert client.post("/api/v1/price/curve", json=dict(PAYLOAD, curve_id=9999)).status_code == 404
    assert client.post("/api/v1/market-data/curves", json=dict(CURVE, points=CURVE["points"][:1])).status_code == 422
    qid = client.post("/api/v1/market-data", json=dict(name="x", value="1.5", source="s", as_of="2020-01-01")).json()["id"]
    assert client.get("/api/v1/market-data").json()[0]["stale"] is True
    assert client.post("/api/v1/market-data", json=dict(name="x", value="1", source="s", as_of="2999-01-01")).status_code == 422
    assert client.delete(f"/api/v1/market-data/{qid}").status_code == 200 and client.delete(f"/api/v1/market-data/curves/{cid}").status_code == 200
    assert client.get("/api/v1/dashboard").json()["calculations"] > 0

def test_invalid_inputs_api():
    for bad in (dict(PAYLOAD, settle="2031-01-01"), dict(PAYLOAD, face="-5"), dict(PAYLOAD, yield_pct="-900")):
        assert client.post("/api/v1/price", json=bad).status_code == 422
