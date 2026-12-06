Submission Header : Problem Statement 1 – High-Precision Bond Pricing Engine

Candidate Name  : Kudum Jeevana

Institution & Roll Identifier:Vellore Institute of Technology (VIT), Vellore | 23BCE0305

GitHub Repository Link : https://github.com/Jeevana25/Wisebond

Target Commit Hash: 310444a1ba9247f0919b28feab4cd2faa2f1be42



## 1. Problem Definition
Price fixed-income instruments deterministically and with high precision across day-count conventions, coupon schedules and yields, then expose risk measures and batch throughput. Binary floating point and silent convention fallbacks produce wrong, irreproducible prices.

## 2. Solution Approach with use case
A Decimal (40-digit) engine behind a FastAPI service. Use case: a desk analyst enters a 5% semiannual bond, prices it from a yield (or solves YTM from a clean price), inspects cash flows, DV01 and shock repricing, uploads a CSV of bonds, and discounts the bond on a stored zero curve.

## 3. UI Design
Single-file HTML/CSS/JS, dark navy theme, sidebar navigation: Dashboard, Yield Curves, Market Data, Pricing Calculator, Cash Flows, Risk Analytics, Batch Pricing, Bond Management, Elasticity, Audit Logs, Documentation. Every number is fetched from the backend; canvas line charts show cash flows, price-vs-yield shocks and curves. Synthetic data is labelled. Buttons disable during requests; validation errors are shown inline. Not yet verified in multiple browsers.

## 4. System Architecture & Technical Approach
Browser -> FastAPI (Pydantic validation) -> engine.py (pure functions) -> SQLite (bonds, curves, quotes, audit). Six day counts (ACT/ACT ISDA and ICMA, ACT/360, ACT/365F, 30/360US, 30E/360). Schedules are generated backward from maturity with an end-of-month rule, short or long first stub. Pricing: periodic compounding at coupon frequency, fractional first period; accrued uses the convention's day count. YTM: bisection on [-50%, 500%] with a repricing-error check; failure raises an explicit error. Risk: analytical Macaulay, modified duration, convexity, dollar duration, DV01; sensitivity by full repricing at +/-1, 10, 50, 100 bp. Curves: linear interpolation of zero rates, annual-compounded discount factors, versioned, extrapolation rejected. Elasticity is a separate percentage-change module.

## 5. Invariants, Concurrency & Edge Conditions
Tested: dirty = clean + accrued for all six conventions; no cash flow after maturity; principal sums to redemption; price non-increasing in yield (Hypothesis); YTM round-trips (Hypothesis); analytical DV01 and convexity match bump-and-reprice; a flat curve reproduces yield pricing; determinism. Invalid face, frequency, dates, convention, curve range and future quote dates return HTTP 422. Batch rows are priced independently, order preserved, bad rows reported without stopping others. Concurrency: engine functions hold no shared mutable state; 16 parallel API calls and 32 threaded pricings gave identical results. A real bug was found and fixed: Decimal contexts are per thread, so worker threads defaulted to 28 digits until DefaultContext was set to 40.

## 6. Empirical Benchmarks & Performance Metrics
Measured with benchmarks/bench.py (engine only, single thread, yield-to-price, 10,000 calls, ACT/ACT ICMA, 5.5-year bond): python 3.12.3 x86_64 | n=10000 total=9.14s throughput=1094/s mean=0.913ms p50=0.868 p95=1.267 p99=1.533  (single-thread, engine only, yield->price)
Not measured: HTTP throughput, 100,000 bonds, memory, multi-process scaling. Results depend on hardware.

## 7. Trade-Off Analysis & Scalability Limits
Decimal gives exactness but is far slower than floats (about 1 ms per price here). SQLite is simple but single-writer and not for production load; the schema is plain SQL so PostgreSQL is a port, not a redesign (stdlib sqlite3 is used, not SQLAlchemy). Batch pricing is sequential: with the GIL, threads would not speed up CPU-bound Decimal work; multiprocessing would. Not implemented: floating-rate bonds, holiday calendars or business-day adjustment, authentication, CSV market-data import, curve editing (delete and recreate instead). Long stubs use one stretched ICMA period rather than two quasi-periods. Curve pricing assumes annual compounding and fixed-rate bonds only.

## 8. AI Assistance Audit Log
Claude (Anthropic) generated the engine, API, UI and tests from the supplied specification and ran the test suite in a sandbox (26 tests passing at the time of writing; reproduce with python -m pytest -q). Claude found and fixed two defects through tests. The author must independently review financial conventions, especially stub handling and accrued interest, before relying on outputs. No benchmark figures were estimated by the AI; they come from the script above.
