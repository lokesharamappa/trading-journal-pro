# Trading Journal Pro v3.0 — Indian Market Edition

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/Tests-253%20passing-brightgreen.svg)](tests/)
[![Coverage](https://img.shields.io/badge/Coverage-62.4%25-yellow.svg)](tests/)
[![Code Quality](https://img.shields.io/badge/Code%20Quality-A%2B-brightgreen.svg)](https://github.com/psf/black)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Security](https://img.shields.io/badge/Security-Responsible-orange.svg)](SECURITY.md)

A comprehensive, API-connected trading and investment journal for NSE, BSE, and MCX traders.
Fetches live data from **Zerodha (Kite Connect)** and **Dhan** brokers.
Persists all data locally in SQLite for offline access and historical analysis.

## Features

- **Live Dashboard** — Real-time KPIs, equity curve, daily P&L, win/loss ratio
- **Trade Log** — All trades with date range filter, segment/symbol/side filters
- **Open Positions** — Live positions from both brokers with unrealized P&L
- **Carry Forward Tracker** — Overnight positions, risk alerts, margin checklist
- **Investment Portfolio** — Holdings, MFs, ETFs with treemap visualization
- **Advanced Analytics** — Segment-wise P&L, drawdown, P&L distribution, heatmap
- **Behavioral Analytics** — Time-of-day/day-of-week performance, revenge trade detection, streak analysis
- **Risk Analysis** — R-multiples, Sharpe/Sortino/Calmar ratios, position sizing discipline
- **Tax Report** — FY April–March, F&O/intraday turnover, Section 44AB audit assessment, CA-ready Excel export
- **Multi-Broker** — Zerodha + Dhan combined view with broker comparison
- **Local SQLite DB** — Persistent trade storage, incremental fetch, offline dashboard
- **Demo Mode** — Works without broker connection using realistic sample data

## Quick Start

### 1. Install Dependencies
```bash
cd trading_journal
pip install -r requirements.txt
```

### 2. Run the Application
```bash
streamlit run app.py
```

### 3. Configure Brokers (optional)
1. Open the app at [http://localhost:8501](http://localhost:8501)
2. Navigate to **Settings**
3. Enter your API credentials and enable the broker
4. Test the connection

## Project Structure
```
trading_journal/
├── app.py                      # Main Streamlit application (10 pages)
├── config.py                   # YAML credential management
├── exceptions.py               # Custom exception hierarchy
├── pyproject.toml              # Project metadata & tool config
├── requirements.txt            # Production dependencies
├── requirements-dev.txt        # Dev/test dependencies (pytest, ruff, mypy)
├── .pre-commit-config.yaml     # Pre-commit hooks (ruff, tests)
├── brokers/
│   ├── __init__.py
│   ├── zerodha.py              # Zerodha Kite Connect API
│   ├── zerodha_console.py      # Zerodha Console (enctoken + Playwright)
│   └── dhan.py                 # Dhan API integration
├── utils/
│   ├── __init__.py
│   ├── calculations.py         # P&L, FIFO matching, charges, KPIs, formatting
│   ├── behavioral.py           # Behavioral analytics engine
│   ├── risk.py                 # Risk normalization engine
│   ├── tax_report.py           # Tax & audit reporting (Indian FY)
│   └── trade_store.py          # SQLite trade persistence layer
└── tests/
    ├── conftest.py             # Shared fixtures
    ├── test_calculations.py
    ├── test_calculations_edge.py
    ├── test_behavioral.py
    ├── test_risk.py
    ├── test_tax_report.py
    ├── test_trade_store.py
    ├── test_config.py
    ├── test_dhan.py
    ├── test_zerodha.py
    └── test_zerodha_console.py
```

## Pages

| Page | Description |
|------|-------------|
| 📊 Dashboard | KPIs, equity curve, daily P&L, win/loss donut, segment pie, drawdown, heatmap |
| 📋 Trades | Date-range trade log with filters, DB info, CSV import |
| 📈 Open Positions | Live positions with unrealized P&L |
| 🔄 Carry Forward | Overnight positions, risk alerts, margin checklist |
| 💼 Investments | Holdings table, treemap, P&L per holding |
| 📉 Analytics | Profit factor, expectancy, P&L distribution, broker comparison |
| 🧠 Behavioral | Time/day performance, revenge trades, streaks, overtrading |
| ⚡ Risk Analysis | R-multiples, drawdown, Sharpe/Sortino/Calmar, position sizing |
| 🧾 Tax Report | FY turnover, business income, tax audit check, Excel export |
| ⚙️ Settings | Broker API configuration, connection testing |

## Development

### Setup Dev Environment
```bash
pip install -r requirements-dev.txt
pre-commit install
```

### Run Tests
```bash
python -m pytest tests/ -v                    # all tests
python -m pytest tests/ -m unit               # unit tests only
python -m pytest tests/ --cov --cov-report=term-missing  # with coverage
```

### Code Quality
```bash
ruff check .                                  # lint
ruff format .                                 # auto-format
mypy utils/ brokers/ config.py               # type checking
pre-commit run --all-files                    # run all hooks
```

### TDD Workflow
1. Write a failing test first
2. Implement the minimal code to pass
3. Refactor while keeping tests green
4. Run `pytest` before every commit

## Security

- API credentials stored locally in `credentials.yaml` (gitignored, never committed)
- Custom exception hierarchy prevents credential leakage in error messages
- SQLite database stored locally (`journal_data.db`, gitignored)
- Access tokens should be regenerated per broker requirements

## 📋 Version Control & Contributing

This project follows industry-standard Git practices with comprehensive tooling:

### 🔄 Branching Strategy
- `main`: Production-ready code
- `develop`: Integration branch for new features
- `feature/*`, `fix/*`, `docs/*`: Topic branches

### 🛠️ Development Workflow
```bash
# Setup
git clone https://github.com/yourusername/trading-journal-pro.git
cd trading-journal-pro
pip install -r requirements-dev.txt
pre-commit install

# Development
git checkout -b feature/your-feature
# Make changes, run tests
python -m pytest tests/ -v
ruff check . --fix
git commit -m "feat: add your feature"
git push origin feature/your-feature
# Open Pull Request
```

### 📊 Quality Gates
- **Tests**: 253 tests passing (62.4% coverage)
- **Code Quality**: ruff linting + formatting
- **Type Checking**: mypy for critical paths
- **Pre-commit**: Automated checks on every commit

### 📝 Contributing
- See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed guidelines
- Use [GitHub Issues](https://github.com/yourusername/trading-journal-pro/issues) for bug reports
- Follow [Security Policy](SECURITY.md) for vulnerability disclosure
- All contributions require tests and documentation

### 📋 Project Standards
- **Semantic Versioning**: v3.0.0 (MAJOR.MINOR.PATCH)
- **Conventional Commits**: `feat:`, `fix:`, `docs:`, etc.
- **Code Review**: All PRs require review
- **Documentation**: Inline docs + comprehensive README

## Requirements

- Python 3.10+
- Internet connection (for broker API calls)
- Zerodha and/or Dhan trading account with API access
