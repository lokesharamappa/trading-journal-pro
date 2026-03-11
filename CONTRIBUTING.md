# Contributing to Trading Journal Pro

Thank you for your interest in contributing! This guide will help you get started with contributing to Trading Journal Pro.

## 🚀 Quick Start

### Prerequisites
- Python 3.10 or higher
- Git installed and configured
- Basic knowledge of Python, pandas, and financial concepts

### Setup Development Environment

1. **Fork and Clone**
   ```bash
   # Fork the repository on GitHub, then clone your fork
   git clone https://github.com/YOUR_USERNAME/trading-journal-pro.git
   cd trading-journal-pro
   ```

2. **Add Upstream Remote**
   ```bash
   git remote add upstream https://github.com/ORIGINAL_OWNER/trading-journal-pro.git
   ```

3. **Create Virtual Environment**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # macOS/Linux
   source venv/bin/activate
   ```

4. **Install Dependencies**
   ```bash
   pip install -r requirements-dev.txt
   pre-commit install
   ```

5. **Run Tests**
   ```bash
   python -m pytest tests/ -v
   ```

## 🌿 Branching Strategy

We use a simplified Git Flow model:

### Main Branches
- `main`: Production-ready code, always stable
- `develop`: Integration branch for features

### Feature Branches
```bash
# Create a new feature branch from develop
git checkout develop
git pull upstream develop
git checkout -b feature/your-feature-name

# For bug fixes
git checkout -b fix/issue-description

# For documentation
git checkout -b docs/update-readme
```

### Branch Naming Convention
- `feature/` - New features
- `fix/` - Bug fixes
- `docs/` - Documentation updates
- `refactor/` - Code refactoring
- `test/` - Test improvements
- `chore/` - Maintenance tasks

## 📝 Development Workflow

### 1. Write Tests First (TDD)
```bash
# Create failing test
python -m pytest tests/test_new_feature.py -v

# Implement minimal code to pass
# Refactor while keeping tests green
```

### 2. Code Quality Checks
```bash
# Lint and format code
ruff check . --fix
ruff format .

# Type checking (optional but recommended)
mypy utils/ brokers/

# Run full test suite
python -m pytest tests/ --cov
```

### 3. Commit Standards
Use conventional commits with clear messages:

```bash
# Format: <type>(<scope>): <description>

# Examples:
git commit -m "feat(brokers): add Dhan ledger P&L integration"
git commit -m "fix(calculations): handle empty DataFrame in carry_forward_summary"
git commit -m "docs(readme): update installation instructions"
git commit -m "test(risk): add edge case tests for drawdown calculation"
```

### Commit Types
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation
- `style`: Formatting, linting
- `refactor`: Code refactoring
- `test`: Test additions/changes
- `chore`: Maintenance

### 4. Sync and Push
```bash
# Sync with upstream
git fetch upstream
git rebase upstream/develop

# Push to your fork
git push origin feature/your-feature-name
```

### 5. Create Pull Request
- Use the PR template
- Link related issues
- Request review from maintainers
- Ensure CI passes

## 🧪 Testing Guidelines

### Test Structure
```
tests/
├── conftest.py              # Shared fixtures
├── test_calculations.py     # Unit tests for calculations
├── test_brokers/           # Broker-specific tests
└── integration/            # Integration tests
```

### Writing Tests
```python
import pytest
from utils.calculations import calculate_pnl

class TestCalculatePnl:
    @pytest.fixture
    def sample_trades(self):
        return pd.DataFrame({...})
    
    @pytest.mark.unit
    def test_basic_pnl(self, sample_trades):
        result = calculate_pnl(sample_trades)
        assert result["total_pnl"] == 1000.0
```

### Test Categories
- `@pytest.mark.unit`: Fast, isolated tests
- `@pytest.mark.integration`: Tests with external dependencies
- `@pytest.mark.slow`: Tests that take >1 second

### Coverage Requirements
- Minimum 50% coverage (currently at 62.4%)
- New features should include tests
- Critical paths must have >80% coverage

## 📏 Code Standards

### Python Style
- Follow PEP 8
- Use ruff for linting and formatting
- Maximum line length: 100 characters
- Use type hints for public functions

### Documentation
```python
def calculate_pnl(trades: pd.DataFrame) -> dict:
    """Calculate profit and loss from trades.
    
    Args:
        trades: DataFrame with trade data
        
    Returns:
        Dictionary with total_pnl, realized_pnl, and unrealized_pnl
        
    Raises:
        DataValidationError: If trades DataFrame is empty
    """
```

### Error Handling
- Use custom exceptions from `exceptions.py`
- Never catch bare `Exception`
- Log errors with context

### Security
- Never commit credentials
- Use environment variables for secrets
- Validate all external inputs
- Use parameterized queries for database operations

## 🏗️ Project Structure

```
trading_journal/
├── app.py                    # Main Streamlit app
├── config.py                 # Configuration management
├── exceptions.py             # Custom exception hierarchy
├── pyproject.toml           # Project configuration
├── brokers/                 # Broker integrations
├── utils/                   # Core utilities
├── tests/                   # Test suite
├── .github/                 # GitHub templates
└── docs/                    # Additional documentation
```

## 🐛 Bug Reports

### Before Reporting
1. Check existing issues
2. Try the latest version
3. Reproduce with minimal example

### Bug Report Template
Use the bug report issue template and include:
- Clear reproduction steps
- Environment details
- Error messages/stack traces
- Screenshots if applicable

## ✨ Feature Requests

### Before Requesting
1. Check if already exists
2. Consider if it fits project scope
3. Think about implementation complexity

### Feature Request Process
1. Open issue with detailed description
2. Discuss with maintainers
3. Get approval before implementation
4. Follow development workflow

## 📖 Documentation

### Types of Documentation
- **README**: Project overview and quick start
- **CONTRIBUTING**: Development guidelines (this file)
- **CODE_OF_CONDUCT**: Community standards
- **CHANGELOG**: Version history
- **Inline**: Docstrings and comments

### Documentation Standards
- Use clear, concise language
- Include code examples
- Keep README up to date
- Document public APIs

## 🔐 Security

### Reporting Vulnerabilities
- Do NOT open public issues
- Email: security@project.com
- Include detailed description
- We'll respond within 48 hours

### Security Practices
- Regular dependency updates
- Code review for security changes
- Automated security scanning
- Principle of least privilege

## 🚀 Release Process

### Versioning
- Follow Semantic Versioning (MAJOR.MINOR.PATCH)
- Update version in `pyproject.toml`
- Update CHANGELOG.md

### Release Steps
1. Update version number
2. Update CHANGELOG
3. Create release tag
4. GitHub Actions auto-build
5. Announce in discussions

## 🤝 Community

### Getting Help
- GitHub Discussions: Q&A and ideas
- Issues: Bug reports and feature requests
- Documentation: README and inline docs

### Code of Conduct
- Be respectful and inclusive
- Welcome newcomers
- Focus on constructive feedback
- Report issues to maintainers

## 📊 Metrics

We track:
- Test coverage
- Code quality metrics
- Issue response time
- PR merge time
- Community engagement

## 🎯 Recognition

Contributors are recognized through:
- GitHub contributor statistics
- RELEASE notes mentions
- Special thanks in documentation
- Community spotlight

## 📞 Contact

- Maintainer: [Your Name]
- Email: [your.email@example.com]
- GitHub: [@yourusername]

---

Thank you for contributing to Trading Journal Pro! Your contributions help make this project better for everyone. 🙏
