# ELLIS Members Intelligence Scraper

A production-ready Python application that crawls the ELLIS (European Laboratory for Learning and Intelligent Systems) members directory, discovers each member's academic pages through web search, and extracts structured information about their research interests, PhD recruitment status, and institutional affiliations.

## Features

- 🔍 **Intelligent Web Scraping**: Uses Playwright for JavaScript-rendered pages with lazy loading support
- 🤖 **LLM-Powered Extraction**: Leverages Gemma 3 via DeepInfra for intelligent content analysis
- 🔄 **Robust Fallbacks**: Rule-based extraction when LLM is unavailable
- 🌐 **Smart Search**: Integrates with Brave Search API to discover academic pages
- 📊 **Multiple Output Formats**: Generates both CSV and JSONL files
- ⚡ **Concurrent Processing**: Configurable concurrency with rate limiting
- 🛡️ **Ethical Crawling**: Respects robots.txt, implements delays, and uses proper User-Agent

## Quick Start

### 1. Clone and Setup

```bash
git clone <repository-url>
cd ellis-scraper
```

### 2. Install Dependencies

```bash
# Install Python dependencies
pip install -r requirements.txt

# Install Playwright browser
playwright install chromium
```

### 3. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env file with your API keys
nano .env
```

Add your API keys to `.env`:
```bash
# Optional: Brave Search API for enhanced member discovery
BRAVE_API_KEY=your_brave_api_key_here

# Optional: DeepInfra API for LLM-powered extraction
DEEPINFRA_API_KEY=your_deepinfra_api_key_here

# Crawling settings (defaults are usually fine)
USER_AGENT=ELLIS-Scraper/1.0 (+contact: your-email@example.com)
MAX_CONCURRENCY=6
REQUEST_DELAY_SECONDS=0.6
TIMEOUT_SECONDS=20
```

### 4. Run the Scraper

```bash
# Scrape 150 members (default)
python -m ellis_scraper run --max-members 150

# Quick test with 10 members
python -m ellis_scraper run --max-members 10

# Dry run to see what would be scraped
python -m ellis_scraper dry-run
```

### 5. Check Results

The scraper creates two output files in the `out/` directory:
- `out/ellis_members.csv` - Spreadsheet format
- `out/ellis_members.jsonl` - JSON Lines format

## Installation Options

### Option 1: Using pip (Recommended)

```bash
pip install -r requirements.txt
playwright install chromium
```

### Option 2: Using Make

```bash
make install
```

### Option 3: Using Docker

```bash
# Build the container
docker build -t ellis-scraper:latest .

# Run with environment file
docker run --env-file .env -v $(pwd)/out:/app/out ellis-scraper:latest
```

## Usage Examples

### Basic Usage

```bash
# Scrape 50 members
python -m ellis_scraper run --max-members 50
```

### Advanced Usage

```bash
# Filter specific members by name pattern
python -m ellis_scraper run --max-members 100 --only-names ".*smith.*"

# Focus on specific research keywords
python -m ellis_scraper run --max-members 100 --keywords "computer vision,NLP,robotics"

# Validate existing output files
python -m ellis_scraper validate
```

### Programmatic Usage

```python
import asyncio
from ellis_scraper.crawler import scrape_ellis_members
from ellis_scraper.extractor import extract_member_information

# Scrape members
async def main():
    members = await scrape_ellis_members(max_members=10)
    print(f"Found {len(members)} members")
    
    for member in members:
        print(f"- {member.name}: {member.ellis_profile}")

asyncio.run(main())
```

## Configuration

### Environment Variables

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `BRAVE_API_KEY` | Brave Search API key for member discovery | None | No |
| `DEEPINFRA_API_KEY` | DeepInfra API key for LLM extraction | None | No |
| `USER_AGENT` | User agent string for web requests | `ELLIS-Scraper/1.0` | No |
| `MAX_CONCURRENCY` | Maximum concurrent requests | `6` | No |
| `REQUEST_DELAY_SECONDS` | Delay between requests | `0.6` | No |
| `TIMEOUT_SECONDS` | Request timeout | `20` | No |

### API Keys Setup

#### Brave Search API (Optional but Recommended)
1. Sign up at [Brave Search API](https://api.search.brave.com/)
2. Get your API key
3. Add to `.env`: `BRAVE_API_KEY=your_key_here`

**Benefits**: Discovers more academic pages per member, better search ranking

#### DeepInfra API (Optional but Recommended)
1. Sign up at [DeepInfra](https://deepinfra.com/)
2. Get your API key
3. Add to `.env`: `DEEPINFRA_API_KEY=your_key_here`

**Benefits**: More accurate extraction using Gemma 3 LLM, better research interest identification

### Running Without API Keys

The scraper works without any API keys but with reduced functionality:
- **Without Brave Search**: Only processes ELLIS profile pages
- **Without DeepInfra**: Uses rule-based extraction instead of LLM

## Output Format

### CSV Output (`out/ellis_members.csv`)

| Column | Description |
|--------|-------------|
| `name` | Member's full name |
| `affiliation` | University/institution |
| `research_interests` | Comma-separated research areas |
| `is_recruiting_phd` | PhD recruitment status (yes/no/unknown) |
| `ellis_aff_hint` | Affiliation hint from ELLIS page |
| `ellis_profile` | ELLIS profile URL |
| `searched_links` | URLs searched (pipe-separated) |

### JSONL Output (`out/ellis_members.jsonl`)

Each line contains a complete member record:
```json
{
  "name": "John Doe",
  "affiliation": "MIT CSAIL",
  "research_interests": "machine learning, computer vision, NLP",
  "is_recruiting_phd": "yes",
  "ellis_aff_hint": "MIT",
  "ellis_profile": "https://ellis.eu/members/john-doe",
  "searched_links": ["https://mit.edu/people/john-doe", "https://scholar.google.com/..."],
  "errors": []
}
```

## Development

### Running Tests

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_models.py

# Run with coverage
pytest --cov=src/ellis_scraper
```

### Code Quality

```bash
# Format code
black src/ tests/

# Sort imports
isort src/ tests/

# Type checking
mypy src/

# Linting
flake8 src/ tests/
```

### Make Commands

```bash
make install    # Install dependencies
make run        # Run scraper with default settings
make test       # Run tests
make fmt        # Format code
make lint       # Run linting
make docker     # Build Docker image
```

## Troubleshooting

### Common Issues

#### 1. Playwright Browser Not Found
```bash
# Solution: Install Playwright browsers
playwright install chromium
```

#### 2. Permission Denied on Linux/Mac
```bash
# Solution: Make sure you have write permissions
chmod +w out/
```

#### 3. Rate Limiting Errors
```bash
# Solution: Increase delays in .env
REQUEST_DELAY_SECONDS=1.0
MAX_CONCURRENCY=3
```

#### 4. Memory Issues with Large Datasets
```bash
# Solution: Process in smaller batches
python -m ellis_scraper run --max-members 50
```

### Debug Mode

Enable detailed logging:
```bash
# Set log level
export PYTHONPATH=src
python -c "
import logging
logging.basicConfig(level=logging.DEBUG)
from ellis_scraper.cli import app
app()
" run --max-members 5
```

### Checking Configuration

```bash
# Test configuration loading
python -c "from src.ellis_scraper.config import settings; print(f'User Agent: {settings.user_agent}'); print(f'Brave API: {\"Yes\" if settings.brave_api_key else \"No\"}'); print(f'DeepInfra API: {\"Yes\" if settings.deepinfra_api_key else \"No\"}')"
```

## Ethics and Best Practices

### Responsible Scraping
- ✅ Respects `robots.txt` files
- ✅ Uses reasonable delays between requests
- ✅ Identifies itself with proper User-Agent
- ✅ Limits concurrency to avoid overwhelming servers
- ✅ Only scrapes publicly available information

### Data Usage
- Only collect publicly available academic information
- Respect privacy and data protection regulations
- Provide mechanism for data removal if requested
- Use data responsibly for academic/research purposes

### Rate Limiting
The scraper implements several rate limiting mechanisms:
- Configurable delays between requests
- Maximum concurrency limits
- Exponential backoff for failed requests
- Respectful of HTTP 429 (Too Many Requests) responses

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Make your changes
4. Run tests: `pytest`
5. Submit a pull request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

For issues and questions:
1. Check the [troubleshooting section](#troubleshooting)
2. Search existing [GitHub issues](https://github.com/example/ellis-scraper/issues)
3. Create a new issue with detailed information

## Changelog

### v0.1.0 (Current)
- Initial release
- ELLIS members directory scraping
- Brave Search integration
- DeepInfra LLM extraction
- Rule-based fallback extraction
- CSV and JSONL output formats
- Docker support
- Comprehensive test suite