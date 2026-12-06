# WiseBond — Bond Pricing & Risk Analytics (core build)
FastAPI + Decimal engine + single-file frontend + SQLite. **See "Not implemented" below — this is a core build, not the full spec.**

## Run (Windows CMD)
    python -m venv .venv && .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn app.main:app --reload
UI: http://localhost:8000/  Swagger: http://localhost:8000/docs
Docker: `docker compose up --build` (not verified in the build environment).
Tests: `python -m pytest -q`   Benchmark: `python benchmarks/bench.py 10000`

## Conventions
Prices per 100 face; yields are periodic-compounded at coupon frequency; DV01 = price fall per +1bp (per 100 dirty); Decimal precision 40.
Day counts: ACT/ACT ISDA, ACT/ACT ICMA, ACT/360, ACT/365F, 30/360US, 30E/360.

## Endpoints (/api/v1)
health; price; yield/solve; cashflows (POST); analytics/risk; analytics/sensitivity; price/batch; price/batch/csv; analytics/elasticity; bonds CRUD; audit; market-data/curves (POST, GET, GET id, DELETE, GET id/interpolate); price/curve; market-data (POST, GET, DELETE); dashboard.

## Not implemented
Floating-rate bonds, holiday calendars/business-day adjustment, PostgreSQL/SQLAlchemy (uses stdlib sqlite3), CSV market-data import, curve editing, parallel batch execution, Docker verification (untested), HTTP load benchmark.
