import csv, io, json, os, sqlite3, time, uuid
from datetime import date
from decimal import Decimal as D
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import engine as E

DB = os.environ.get("WISEBOND_DB", "wisebond.db")
app = FastAPI(title="WiseBond", version=E.ENGINE_VERSION)

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript("""CREATE TABLE IF NOT EXISTS bonds(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,spec TEXT);
    CREATE TABLE IF NOT EXISTS curves(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,version INTEGER,source TEXT,synthetic INTEGER,points TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,value TEXT,source TEXT,as_of TEXT,synthetic INTEGER);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,request_id TEXT,kind TEXT,inputs TEXT,
    result TEXT,error TEXT,engine_version TEXT,ms REAL,ts TEXT DEFAULT CURRENT_TIMESTAMP);""")
    return c

class BondIn(BaseModel):
    face: D = Field(D(1000), gt=0)
    coupon_rate_pct: D = Field(D(5), ge=0)
    issue: date; settle: date; maturity: date
    freq: int = 2
    convention: str = "30/360US"
    redemption: D = D(100)
    yield_pct: Optional[D] = None
    clean_price: Optional[D] = None
    name: str = ""
    long_first: bool = False

def spec(m):
    return dict(face=m.face, coupon_rate=m.coupon_rate_pct / 100, issue=m.issue, settle=m.settle,
                maturity=m.maturity, freq=m.freq, convention=m.convention, redemption=m.redemption, long_first=m.long_first)

def conv(o):
    if isinstance(o, D): return str(o.quantize(D("1e-10")))
    if isinstance(o, dict): return {k: conv(v) for k, v in o.items()}
    if isinstance(o, list): return [conv(v) for v in o]
    return o

def audit(kind, inputs, result=None, error=None, t0=None):
    c = db(); c.execute("INSERT INTO audit(request_id,kind,inputs,result,error,engine_version,ms) VALUES(?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), kind, json.dumps(inputs, default=str), json.dumps(result, default=str) if result else None,
         error, E.ENGINE_VERSION, (time.perf_counter() - t0) * 1000 if t0 else 0)); c.commit(); c.close()

@app.exception_handler(E.BondError)
async def bond_err(_: Request, e: E.BondError):
    return JSONResponse(status_code=422, content={"error": str(e)})

def run(kind, m, fn):
    t0 = time.perf_counter(); inp = m.model_dump(mode="json")
    try: res = conv(fn(spec(m)))
    except E.BondError as e: audit(kind, inp, error=str(e), t0=t0); raise
    audit(kind, inp, res, t0=t0); return res

def need_yield(m):
    if m.yield_pct is None: raise E.BondError("yield_pct required")
    return m.yield_pct / 100

@app.get("/api/v1/health")
def health(): return {"status": "ok", "engine_version": E.ENGINE_VERSION, "conventions": E.CONVENTIONS}

def _price(m, s):
    if m.yield_pct is not None:
        y = m.yield_pct / 100; r = E.price(s, y); r["ytm_pct"] = m.yield_pct; r["mode"] = "yield_to_price"
        r["verification_dirty_identity"] = r["clean"] + r["accrued"] - r["dirty"]; return r
    if m.clean_price is None: raise E.BondError("provide yield_pct or clean_price")
    sol = E.solve_ytm(s, m.clean_price); r = E.price(s, sol["ytm"]); r.update(sol); r["ytm_pct"] = sol["ytm"] * 100
    r["mode"] = "price_to_yield"; return r

@app.post("/api/v1/price")
def price(m: BondIn): return run("price", m, lambda s: _price(m, s))

@app.post("/api/v1/yield/solve")
def solve(m: BondIn):
    if m.clean_price is None: raise E.BondError("clean_price required")
    return run("ytm", m, lambda s: E.solve_ytm(s, m.clean_price))

@app.post("/api/v1/cashflows")
def cashflows(m: BondIn): return run("cashflows", m, lambda s: E.cashflows(s, need_yield(m)))

@app.post("/api/v1/analytics/risk")
def risk(m: BondIn): return run("risk", m, lambda s: E.risk(s, need_yield(m)))

@app.post("/api/v1/analytics/sensitivity")
def sens(m: BondIn): return run("sensitivity", m, lambda s: E.sensitivity(s, need_yield(m)))

@app.post("/api/v1/price/batch")
def batch(items: list[dict]):
    out = []
    for i, raw in enumerate(items):
        try:
            m = BondIn(**raw); out.append(dict(index=i, ok=True, result=conv(_price(m, spec(m)))))
        except Exception as e: out.append(dict(index=i, ok=False, error=str(e)[:300]))
    audit("batch", {"n": len(items)}, {"ok": sum(o["ok"] for o in out)})
    return out

@app.post("/api/v1/price/batch/csv")
async def batch_csv(req: Request):
    raw = (await req.body()).decode("utf-8", "replace")
    if len(raw) > 5_000_000: raise HTTPException(413, "CSV too large")
    rows = list(csv.DictReader(io.StringIO(raw)))
    return batch([{k: v for k, v in r.items() if v not in ("", None)} for r in rows])

class Obs(BaseModel):
    date: date; price: D; quantity: D
@app.post("/api/v1/analytics/elasticity")
def elast(obs: list[Obs]):
    r = conv(E.elasticity([(o.date, o.price, o.quantity) for o in obs])); audit("elasticity", {"n": len(obs)}, r); return r

@app.post("/api/v1/bonds")
def create_bond(m: BondIn):
    spec(m); E.validate(spec(m)); c = db()
    cur = c.execute("INSERT INTO bonds(name,spec) VALUES(?,?)", (m.name, m.model_dump_json())); c.commit()
    return {"id": cur.lastrowid}
@app.get("/api/v1/bonds")
def list_bonds():
    return [{**json.loads(r["spec"]), "id": r["id"]} for r in db().execute("SELECT * FROM bonds")]
@app.get("/api/v1/bonds/{bid}")
def get_bond(bid: int):
    r = db().execute("SELECT * FROM bonds WHERE id=?", (bid,)).fetchone()
    if not r: raise HTTPException(404, "not found")
    return {**json.loads(r["spec"]), "id": r["id"]}
@app.put("/api/v1/bonds/{bid}")
def upd_bond(bid: int, m: BondIn):
    E.validate(spec(m)); c = db()
    if not c.execute("UPDATE bonds SET name=?,spec=? WHERE id=?", (m.name, m.model_dump_json(), bid)).rowcount: raise HTTPException(404, "not found")
    c.commit(); return {"id": bid}
@app.delete("/api/v1/bonds/{bid}")
def del_bond(bid: int):
    c = db()
    if not c.execute("DELETE FROM bonds WHERE id=?", (bid,)).rowcount: raise HTTPException(404, "not found")
    c.commit(); return {"deleted": bid}
@app.get("/api/v1/audit")
def get_audit(limit: int = 100):
    return [dict(r) for r in db().execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (min(limit, 1000),))]

class Pt(BaseModel):
    tenor_years: D; zero_rate_pct: D
class CurveIn(BaseModel):
    name: str = Field(min_length=1); source: str = Field(min_length=1); synthetic: bool = False; points: list[Pt]
def _pts(row): return [(D(p["tenor_years"]), D(p["zero_rate_pct"]) / 100) for p in json.loads(row["points"])]
def _curve(row):
    pts = _pts(row)
    return dict(id=row["id"], name=row["name"], version=row["version"], source=row["source"], synthetic=bool(row["synthetic"]),
                created=row["created"], points=conv([dict(tenor_years=t, zero_rate_pct=z * 100, discount_factor=E.df(pts, t)) for t, z in pts]))

@app.post("/api/v1/market-data/curves")
def create_curve(c: CurveIn):
    pts = E.curve_validate([(p.tenor_years, p.zero_rate_pct / 100) for p in c.points]); d = db()
    v = (d.execute("SELECT MAX(version) FROM curves WHERE name=?", (c.name,)).fetchone()[0] or 0) + 1
    cur = d.execute("INSERT INTO curves(name,version,source,synthetic,points) VALUES(?,?,?,?,?)", (c.name, v, c.source, int(c.synthetic),
        json.dumps([dict(tenor_years=str(t), zero_rate_pct=str(z * 100)) for t, z in pts]))); d.commit()
    return {"id": cur.lastrowid, "version": v}
@app.get("/api/v1/market-data/curves")
def list_curves(): return [_curve(r) for r in db().execute("SELECT * FROM curves ORDER BY id DESC")]
@app.get("/api/v1/market-data/curves/{cid}")
def get_curve(cid: int):
    r = db().execute("SELECT * FROM curves WHERE id=?", (cid,)).fetchone()
    if not r: raise HTTPException(404, "curve not found")
    return _curve(r)
@app.get("/api/v1/market-data/curves/{cid}/interpolate")
def interp(cid: int, tenor: D):
    r = db().execute("SELECT * FROM curves WHERE id=?", (cid,)).fetchone()
    if not r: raise HTTPException(404, "curve not found")
    pts = _pts(r); return conv(dict(tenor_years=tenor, zero_rate_pct=E.zero_rate(pts, tenor) * 100, discount_factor=E.df(pts, tenor)))
@app.delete("/api/v1/market-data/curves/{cid}")
def del_curve(cid: int):
    d = db()
    if not d.execute("DELETE FROM curves WHERE id=?", (cid,)).rowcount: raise HTTPException(404, "curve not found")
    d.commit(); return {"deleted": cid}

class CurvePriceIn(BondIn):
    curve_id: int
@app.post("/api/v1/price/curve")
def price_on_curve(m: CurvePriceIn):
    r = db().execute("SELECT * FROM curves WHERE id=?", (m.curve_id,)).fetchone()
    if not r: raise HTTPException(404, "curve not found")
    pts = _pts(r)
    return run("price_curve", m, lambda s: {**E.price_curve(s, pts), "curve_id": r["id"], "curve_version": r["version"], "synthetic_curve": bool(r["synthetic"])})

class Quote(BaseModel):
    name: str = Field(min_length=1); value: D; source: str = Field(min_length=1); as_of: date; synthetic: bool = False
@app.post("/api/v1/market-data")
def add_quote(q: Quote):
    if q.as_of > date.today(): raise E.BondError("as_of cannot be in the future")
    d = db(); cur = d.execute("INSERT INTO quotes(name,value,source,as_of,synthetic) VALUES(?,?,?,?,?)",
        (q.name, str(q.value), q.source, q.as_of.isoformat(), int(q.synthetic))); d.commit(); return {"id": cur.lastrowid}
@app.get("/api/v1/market-data")
def list_quotes():
    return [dict(id=r["id"], name=r["name"], value=r["value"], source=r["source"], as_of=r["as_of"], synthetic=bool(r["synthetic"]),
                 stale=(date.today() - date.fromisoformat(r["as_of"])).days > 7) for r in db().execute("SELECT * FROM quotes ORDER BY id DESC")]
@app.delete("/api/v1/market-data/{qid}")
def del_quote(qid: int):
    d = db()
    if not d.execute("DELETE FROM quotes WHERE id=?", (qid,)).rowcount: raise HTTPException(404, "not found")
    d.commit(); return {"deleted": qid}

@app.get("/api/v1/dashboard")
def dashboard():
    d = db(); n = lambda t, w="": d.execute(f"SELECT COUNT(*) FROM {t} {w}").fetchone()[0]
    return dict(bonds=n("bonds"), calculations=n("audit", "WHERE error IS NULL"), failed=n("audit", "WHERE error IS NOT NULL"), curves=n("curves"),
                quotes=n("quotes"), recent=[dict(r) for r in d.execute("SELECT id,kind,ts,ms,error FROM audit ORDER BY id DESC LIMIT 8")])

@app.get("/")
def index(): return FileResponse(os.path.join(os.path.dirname(__file__), "..", "static", "index.html"))
