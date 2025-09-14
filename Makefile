.PHONY: install run test fmt lint docker clean help dev-install

# Default target
help:
	@echo "Available targets:"
	@echo "  install      Install dependencies and setup environment"
	@echo "  dev-install  Install development dependencies"
	@echo "  run          Run scraper with default settings"
	@echo "  test         Run test suite"
	@echo "  fmt          Format code with black and isort"
	@echo "  lint         Run linting with mypy and flake8"
	@echo "  docker       Build Docker image"
	@echo "  clean        Clean up temporary files"
	@echo "  help         Show this help message"

# Install production dependencies
install:
	pip install -r requirements.txt
	playwright install chromium

# Install development dependencies
dev-install: install
	pip install -e ".[dev]"

# Run scraper with default settings
run:
	python -m ellis_scraper run --max-members 200

# Run test suite
test:
	pytest -v --tb=short

# Run tests with coverage
test-cov:
	pytest --cov=src/ellis_scraper --cov-report=html --cov-report=term

# Format code
fmt:
	black src/ tests/
	isort src/ tests/

# Check formatting
fmt-check:
	black --check src/ tests/
	isort --check-only src/ tests/

# Run linting
lint:
	mypy src/
	flake8 src/ tests/

# Run all quality checks
check: fmt-check lint test

# Build Docker image
docker:
	docker build -t ellis-scraper:latest .

# Run Docker container
docker-run:
	docker run --env-file .env -v $(PWD)/out:/app/out ellis-scraper:latest

# Clean up temporary files
clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	find . -type f -name ".coverage" -delete
	rm -rf htmlcov/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf dist/
	rm -rf build/

# Development setup
dev-setup: dev-install
	cp .env.example .env
	@echo "Development environment setup complete!"
	@echo "Edit .env file to add your API keys"

# Quick development test
dev-test:
	python -m ellis_scraper dry-run --max-members 5

# Install pre-commit hooks
pre-commit:
	pip install pre-commit
	pre-commit install

# Update dependencies
update-deps:
	pip install --upgrade pip
	pip install --upgrade -r requirements.txt

# Security check
security:
	pip install safety bandit
	safety check
	bandit -r src/

# Performance profiling
profile:
	python -m cProfile -o profile.stats -m ellis_scraper run --max-members 10
	python -c "import pstats; p = pstats.Stats('profile.stats'); p.sort_stats('cumulative').print_stats(20)"

# Generate documentation
docs:
	pip install sphinx sphinx-rtd-theme
	sphinx-quickstart -q -p "ELLIS Scraper" -a "Team" --ext-autodoc docs/
	sphinx-build -b html docs/ docs/_build/

# Package for distribution
package:
	python -m build
	twine check dist/*

# Install from local package
install-local:
	pip install -e .

# Benchmark performance
benchmark:
	@echo "Running performance benchmark..."
	time python -m ellis_scraper run --max-members 50 --output-dir benchmark_out
	@echo "Benchmark complete. Check benchmark_out/ for results."