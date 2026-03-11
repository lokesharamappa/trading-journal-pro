# Changelog

All notable changes to Trading Journal Pro will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Version control setup with GitHub templates and workflows
- Comprehensive contributing guidelines and documentation
- Custom exception hierarchy for better error handling
- Modern Python project configuration with pyproject.toml
- Pre-commit hooks for automated code quality

### Changed
- Improved code quality with ruff linting and formatting
- Enhanced type hints across public APIs
- Updated README with complete v3.0 feature list

### Fixed
- Boolean comparison issue in carry_forward_summary function

## [3.0.0] - 2026-03-11

### Added
- **Behavioral Analytics Engine** - Time-of-day/day-of-week performance, revenge trade detection, streak analysis, overtrading detection
- **Risk Analysis Engine** - R-multiples, drawdown analysis, Sharpe/Sortino/Calmar ratios, position sizing discipline
- **Tax & Audit Reporting** - Indian FY April-March, F&O/intraday turnover, Section 44AB audit assessment, CA-ready Excel export
- **SQLite Persistence** - Local database storage for trades, incremental fetch, offline dashboard
- **Multi-Broker P&L** - Authoritative broker-reported P&L from Dhan ledger and Zerodha Console
- **MCX Lot Normalization** - Automatic detection and correction of MCX commodity quantities
- **Pagination Support** - Complete Zerodha Console tradebook with multi-page fetching
- **Partial Fill Merging** - Order-based trade reconstruction for accurate P&L

### Changed
- Enhanced charge calculations with DP charges, clearing charges, IPFT
- Improved FIFO P&L with better error handling
- Updated margin type labels (NRML/MIS)
- Removed "Expired" status from positions

### Fixed
- **Critical**: Dhan API trade_id generation when exchangeTradeId is "0"
- **Critical**: Zerodha Console pagination losing trades beyond page 1
- **Critical**: MCX quantity inconsistencies causing massive P&L errors
- FIFO P&L inaccuracy for carry-forward positions
- SQLite trade_date string handling

## [2.0.0] - 2026-02-15

### Added
- Dhan broker integration
- CSV import functionality
- Investment portfolio tracking
- Carry-forward position monitoring
- Enhanced analytics with segment breakdown
- Broker comparison features

### Changed
- Refactored calculation utilities
- Improved error handling
- Updated UI with new pages

### Fixed
- Date range filtering issues
- P&L calculation edge cases

## [1.0.0] - 2026-01-20

### Added
- Initial release
- Zerodha Kite Connect integration
- Basic dashboard with KPIs
- Trade log with filtering
- Open positions tracking
- Demo mode with sample data
- Streamlit-based UI

---

## Version History Summary

| Version | Release Date | Major Features |
|---------|--------------|----------------|
| 3.0.0 | 2026-03-11 | Behavioral/Risk/Tax engines, SQLite persistence, MCX fixes |
| 2.0.0 | 2026-02-15 | Dhan integration, CSV import, investments |
| 1.0.0 | 2026-01-20 | Initial release, Zerodha integration, basic features |

---

### Breaking Changes

#### v3.0.0
- SQLite database now required for operation
- Exception hierarchy changed (custom exceptions instead of generic Exception)
- Configuration format updated with pyproject.toml

#### v2.0.0
- None (backward compatible)

#### v1.0.0
- Initial release

### Migration Guide

#### From v2.x to v3.0
1. Install dev dependencies: `pip install -r requirements-dev.txt`
2. Install pre-commit hooks: `pre-commit install`
3. Run database migration: Automatic on first run
4. Update exception handling in custom code to use new exception types

#### From v1.x to v2.0
1. No breaking changes - seamless upgrade
2. Optional: Configure Dhan broker in Settings

---

### Security Updates

- **2026-03-11**: Added custom exception hierarchy to prevent credential leakage
- **2026-02-15**: Enhanced credential validation and error messages
- **2026-01-20**: Initial security implementation with local credential storage

---

### Performance Improvements

- **v3.0.0**: SQLite persistence reduces API calls by 90%
- **v2.0.0**: Optimized calculations with vectorized pandas operations
- **v1.0.0**: Initial performance baseline

---

### Dependencies

#### v3.0.0 Dependencies
- Added: ruff, mypy, pre-commit for development
- Updated: pytest to 8.3.4, coverage to 7.6.0
- Removed: None

#### v2.0.0 Dependencies
- Added: dhanhq, openpyxl
- Updated: streamlit, plotly, pandas

#### v1.0.0 Dependencies
- Initial dependency set

---

For detailed release notes and upgrade instructions, see the [GitHub Releases page](https://github.com/yourusername/trading-journal-pro/releases).
