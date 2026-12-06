# WiseBond – High-Precision Bond Pricing & Risk Analytics Engine

**Problem Statement 1 – Yubi Engineering Campus Challenge**

WiseBond is a bond pricing and risk analytics application built using FastAPI, Python Decimal arithmetic, SQLite, and a lightweight frontend. It provides deterministic bond valuation, cash-flow generation, yield calculations, risk analytics, market-data management, and batch pricing capabilities.

> **Project scope:** This is a core implementation. Certain advanced capabilities are not implemented; see the Limitations section.

---

## 1. Key Features

- **Bond Pricing:** Calculate bond prices using coupon rates, yields, maturity dates, settlement dates, and payment frequencies.
- **Yield Calculation:** Solve for yield based on a given bond price.
- **Cash-Flow Generation:** Generate scheduled coupon and principal payments.
- **Risk Analytics:** Calculate duration, convexity, and DV01.
- **Sensitivity Analysis:** Analyze how bond prices respond to changes in yield.
- **Batch Pricing:** Process multiple bond pricing requests.
- **Price Elasticity:** Analyze price elasticity using the implemented analytics endpoint.
- **Yield Curve Management:** Store, retrieve, interpolate, and delete yield curves.
- **Bond Management:** Create, retrieve, update, and delete bond records.
- **Market Data:** Manage market-data records.
- **Audit Logs:** Maintain records of supported application operations.
- **Analytics Dashboard:** Display pricing and risk-related information through the frontend.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Numerical calculations | Python Decimal |
| Database | SQLite |
| Frontend | HTML, CSS, JavaScript |
| API documentation | FastAPI Swagger UI |
| Testing | Pytest |
| Benchmarking | Python benchmark script |
| Containerization | Docker Compose |

## 3. System Architecture

```text
                  USER
                    |
                    v
          FRONTEND (HTML/CSS/JS)
                    |
                    v
             FASTAPI BACKEND
                    |
          +---------+----------+
          |         |          |
          v         v          v
      PRICING    CASH-FLOW   RISK ANALYTICS
      ENGINE     GENERATOR   AND SENSITIVITY
          |         |          |
          +---------+----------+
                    |
                    v
          MARKET DATA & CURVES
                    |
                    v
               SQLITE DB
                    |
                    v
           RESULTS / DASHBOARD
```

### Execution Flow

1. The user enters bond details through the frontend or API.
2. FastAPI validates and processes the request.
3. The pricing engine performs the supported financial calculations using Decimal arithmetic.
4. The cash-flow generator produces the applicable payment schedule.
5. Risk analytics calculate supported risk measures.
6. SQLite stores supported bond, market-data, curve, and audit records.
7. The application returns results through the API and dashboard.

## 4. Financial Conventions

The implementation uses the following conventions:

- Prices are quoted per 100 units of face value.
- Yields are periodically compounded at the coupon frequency.
- DV01 represents the price fall for a +1 basis-point yield movement, per 100 dirty price.
- Decimal arithmetic uses a precision of 40.

### Supported Day-Count Conventions

- ACT/ACT ISDA
- ACT/ACT ICMA
- ACT/360
- ACT/365F
- 30/360 US
- 30E/360

## 5. API Endpoints

All application API endpoints are under `/api/v1`.

| Endpoint | Purpose |
|---|---|
| `health` | Application health check |
| `price` | Bond pricing |
| `yield/solve` | Yield calculation |
| `cashflows` | Cash-flow schedule generation |
| `analytics/risk` | Risk analytics |
| `analytics/sensitivity` | Price sensitivity |
| `price/batch` | Batch pricing |
| `price/batch/csv` | CSV-based batch pricing endpoint |
| `analytics/elasticity` | Price elasticity analytics |
| `bonds` | Bond CRUD operations |
| `audit` | Audit records |
| `market-data/curves` | Yield curve management |
| `price/curve` | Curve-based pricing |
| `market-data` | Market-data management |
| `dashboard` | Dashboard data |

For exact request and response schemas, use the Swagger documentation.

## 6. Installation and Execution

### Prerequisites

- Python installed
- pip package manager
- Git
- Docker and Docker Compose for containerized execution

### Option A: Run Locally on Windows CMD

Create a virtual environment:

```cmd
python -m venv .venv
```

Activate it:

```cmd
.venv\Scripts\activate
```

Install dependencies:

```cmd
pip install -r requirements.txt
```

Start the application:

```cmd
uvicorn app.main:app --reload
```

### Option B: Docker Execution

Build and start the application:

```bash
docker compose up --build
```

**Note:** Docker execution has not been verified in the build environment. Verify the container build and startup before relying on this command for automated evaluation.

### Access the Application

- Frontend: http://localhost:8000/
- Swagger API documentation: http://localhost:8000/docs
- Health endpoint: http://localhost:8000/api/v1/health

## 7. Testing

Run the automated test suite:

```bash
python -m pytest -q
```

The test suite is intended to cover the implemented pricing functionality, API behavior, and supported edge conditions.

Do not interpret this command as proof that all tests pass; refer to the actual test execution results.

## 8. Benchmarking

Run the pricing benchmark:

```bash
python benchmarks/bench.py 10000
```

This executes the benchmark script with 10,000 requested calculations.

Record benchmark results together with the hardware, Python version, workload, and other environment details. No unverified throughput or latency figures are claimed here.

## 9. Project Structure

```text
WiseBond/
│
├── app/
│   ├── main.py
│   └── ...
│
├── static/
│   └── ...
│
├── tests/
│   └── ...
│
├── benchmarks/
│   └── bench.py
│
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── README.md
└── SUBMISSION.md
```

The exact internal module structure is defined by the source code in the repository.

## 10. Reproducibility

- Dependencies are installed through `requirements.txt`.
- Financial calculations use Decimal arithmetic with configured precision.
- SQLite provides local persistent storage.
- The benchmark and test commands are documented.
- Docker Compose provides a containerized execution path, subject to verification.

For reproducible evaluation, dependency versions should be pinned and the container build should be tested in a clean environment.

## 11. Limitations – Not Implemented

The following capabilities are outside the current core implementation:

- Floating-rate bond support.
- Holiday calendars and business-day adjustment.
- PostgreSQL and SQLAlchemy integration; the current implementation uses Python's standard-library `sqlite3`.
- CSV market-data import.
- Yield curve editing.
- Parallel batch execution.
- Verified Docker execution.
- HTTP load benchmarking.

These are acknowledged limitations and potential future extensions.

## 12. Future Enhancements

Potential extensions include:

- Floating-rate instruments and advanced bond conventions.
- Holiday-calendar integration and business-day adjustments.
- PostgreSQL-based persistence for larger workloads.
- Parallel batch pricing.
- CSV market-data ingestion.
- Advanced yield curve construction and editing.
- HTTP load testing and performance profiling.

---

**WiseBond – Deterministic Bond Pricing, Cash-Flow Analysis, and Risk Analytics.**
