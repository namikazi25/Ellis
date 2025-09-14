# Design Document

## Overview

The ELLIS Members Intelligence Scraper is architected as a modular Python application that follows a pipeline-based approach for data processing. The system is designed around the principle of graceful degradation - it can operate with minimal configuration (no API keys) while providing enhanced functionality when external services are available.

The core architecture separates concerns into distinct layers: configuration management, data models, web scraping, search integration, content extraction, data processing pipeline, and output generation. This separation enables independent testing, easy maintenance, and flexible deployment options.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    CLI[CLI Interface] --> Pipeline[Processing Pipeline]
    Pipeline --> Config[Configuration Manager]
    Pipeline --> Browser[Browser Manager]
    Pipeline --> Crawler[Web Crawler]
    Pipeline --> Search[Search Provider]
    Pipeline --> Extractor[Content Extractor]
    Pipeline --> Storage[Data Storage]
    
    Config --> Env[Environment Variables]
    Browser --> Playwright[Playwright/Chromium]
    Crawler --> HTTP[HTTP Client]
    Search --> Brave[Brave Search API]
    Extractor --> LLM[DeepInfra/Gemma 3]
    Extractor --> Rules[Rule-based Fallback]
    Storage --> CSV[CSV Output]
    Storage --> JSONL[JSONL Output]
```

### Component Interaction Flow

```mermaid
sequenceDiagram
    participant CLI
    participant Pipeline
    participant Crawler
    participant Search
    participant Extractor
    participant Storage
    
    CLI->>Pipeline: run(max_members)
    Pipeline->>Crawler: scrape_members_list()
    Crawler-->>Pipeline: List[Member]
    
    loop For each member
        Pipeline->>Search: search_person(name)
        Search-->>Pipeline: List[URLs]
        Pipeline->>Extractor: enrich_member(member, urls)
        Extractor-->>Pipeline: EnrichedMember
    end
    
    Pipeline->>Storage: write_outputs(enriched_members)
    Storage-->>CLI: Success/Failure
```

## Components and Interfaces

### Configuration Management (`config.py`)

**Purpose:** Centralized configuration loading and validation using environment variables and .env files.

**Key Classes:**
- `Settings`: Pydantic model containing all configuration parameters
- Configuration includes API keys, rate limiting, timeouts, and URLs

**Interface:**
```python
@dataclass
class Settings:
    # API Keys (optional)
    brave_api_key: str | None = None
    deepinfra_api_key: str | None = None
    
    # Crawling settings
    user_agent: str = "ELLIS-Scraper/1.0"
    max_concurrency: int = 6
    request_delay_seconds: float = 0.6
    timeout_seconds: int = 20
    
    # URLs
    members_url: str = "https://ellis.eu/members"
```

### Data Models (`models.py`)

**Purpose:** Type-safe data structures using Pydantic for validation and serialization.

**Key Models:**
```python
class Member(BaseModel):
    name: str
    ellis_profile: str | None = None
    ellis_aff_hint: str | None = None

class EnrichedMember(Member):
    affiliation: str | None = None
    research_interests: str | None = None
    is_recruiting_phd: str = "unknown"  # yes | no | unknown
    searched_links: list[str] = []
    errors: list[str] = []
```

### Browser Management (`browser.py`)

**Purpose:** Playwright-based browser automation for JavaScript-rendered pages.

**Key Functions:**
- Context manager for browser lifecycle
- Page rendering with network idle waiting
- Scroll-to-bottom for lazy-loaded content

**Interface:**
```python
class BrowserManager:
    async def __aenter__(self) -> 'BrowserManager'
    async def __aexit__(self, exc_type, exc_val, exc_tb)
    async def render_page(self, url: str) -> str
```

### Web Crawler (`crawler.py`)

**Purpose:** Scrapes the ELLIS members directory using Playwright for dynamic content.

**Key Functions:**
- `scrape_members_list()`: Main scraping function
- Handles lazy loading through scrolling
- Uses flexible CSS selectors for robustness
- Respects rate limiting and user agent settings

**Selector Strategy:**
- Primary: `article` tags containing member cards
- Fallbacks: `.member`, `.card`, `.grid-item` classes
- Extract name from heading tags (h1-h6)
- Extract profile links from anchor tags

### Search Provider (`search.py`)

**Purpose:** Pluggable search interface with Brave Search implementation and null fallback.

**Interface:**
```python
class SearchClient(ABC):
    @abstractmethod
    async def search_person(self, name: str, count: int = 8) -> list[str]

class BraveSearchClient(SearchClient):
    # Implementation using Brave Search API
    
class NullSearchClient(SearchClient):
    # Fallback returning empty results
```

**Search Query Strategy:**
- Query format: "{name} AI researcher university lab profile"
- Result ranking: University/lab pages > group pages > social profiles
- Limit to top 6-8 results per member

### Content Extractor (`extractor.py`)

**Purpose:** Multi-stage content extraction with LLM and rule-based approaches.

**Key Components:**

1. **HTTP Client**: `fetch_url()` using httpx with proper headers and error handling
2. **Content Parser**: `extract_snippets()` for text extraction and section identification
3. **LLM Extractor**: DeepInfra/Gemma 3 integration for intelligent extraction
4. **Rule-based Fallback**: Keyword matching and regex patterns

**LLM Integration:**
```python
# DeepInfra API call
POST https://api.deepinfra.com/v1/openai/chat/completions
{
    "model": "google/gemma-3-8b-instruct",
    "messages": [
        {"role": "system", "content": "You are a precise information extraction assistant."},
        {"role": "user", "content": extraction_prompt}
    ],
    "temperature": 0.2
}
```

**Rule-based Patterns:**
- Research interests: Keyword matching against predefined terms
- PhD recruitment: Regex for "PhD positions|openings|vacancies|recruit"
- Affiliation: Pattern matching for "University|Institute|EPFL|ETH"

### Processing Pipeline (`pipeline.py`)

**Purpose:** Orchestrates the entire enrichment process with concurrency control.

**Key Functions:**
- `enrich_member()`: Single member processing
- `run()`: Main pipeline execution with bounded concurrency
- Error collection and logging
- Early stopping when all fields are found

**Concurrency Strategy:**
- Use asyncio.Semaphore for rate limiting
- Process members in batches
- Implement delays between requests
- Graceful error handling per member

### Data Storage (`storage.py`)

**Purpose:** Output generation in multiple formats with proper serialization.

**Output Formats:**
1. **CSV**: Using pandas with columns: name, affiliation, research_interests, is_recruiting_phd, ellis_aff_hint, ellis_profile, searched_links
2. **JSONL**: Using orjson for efficient serialization, one EnrichedMember per line

**File Management:**
- Create `out/` directory if not exists
- Atomic writes to prevent corruption
- Proper encoding handling (UTF-8)

## Data Models

### Member Data Flow

```mermaid
graph LR
    A[Raw HTML] --> B[Member Object]
    B --> C[Search URLs]
    C --> D[Page Content]
    D --> E[LLM Extraction]
    D --> F[Rule-based Extraction]
    E --> G[EnrichedMember]
    F --> G
    G --> H[CSV Output]
    G --> I[JSONL Output]
```

### Data Validation

All data models use Pydantic for:
- Type validation
- Serialization/deserialization
- Default value handling
- Field constraints (e.g., research_interests length limits)

## Error Handling

### Error Categories

1. **Network Errors**: Timeouts, connection failures, HTTP errors
2. **Parsing Errors**: Invalid HTML, missing elements, malformed data
3. **API Errors**: Search API failures, LLM API failures
4. **Validation Errors**: Invalid data formats, constraint violations

### Error Handling Strategy

1. **Per-member Error Collection**: Errors are collected in the `errors` field of each EnrichedMember
2. **Graceful Degradation**: System continues processing other members when one fails
3. **Fallback Mechanisms**: LLM failures fall back to rule-based extraction
4. **Retry Logic**: Using tenacity for transient failures with exponential backoff
5. **Comprehensive Logging**: Structured logging with different levels (INFO, WARN, ERROR)

### Retry Configuration

```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10),
    retry=retry_if_exception_type((httpx.RequestError, httpx.TimeoutException))
)
```

## Testing Strategy

### Unit Tests

1. **Configuration Tests** (`test_config.py`):
   - Environment variable loading
   - Default value handling
   - Validation of required fields

2. **Utility Tests** (`test_utils.py`):
   - Rule-based extraction functions
   - Text processing utilities
   - URL validation and normalization

3. **Model Tests** (`test_models.py`):
   - Pydantic model validation
   - Serialization/deserialization
   - JSONL round-trip testing

### Integration Tests

1. **Browser Tests**: Playwright integration with mock pages
2. **API Tests**: Mock external API responses
3. **Pipeline Tests**: End-to-end processing with test data

### Acceptance Tests

1. **End-to-End Test**: Process 30 members without exceptions
2. **Output Validation**: Verify CSV and JSONL format correctness
3. **Fallback Testing**: Verify operation without API keys
4. **Error Handling**: Verify graceful handling of various failure scenarios

### Test Data Strategy

- Mock ELLIS member pages with various layouts
- Sample academic pages with different content structures
- Edge cases: missing information, malformed HTML, network failures

## Performance Considerations

### Scalability

1. **Concurrency Control**: Configurable semaphore limits
2. **Memory Management**: Streaming processing for large member lists
3. **Rate Limiting**: Respectful crawling with configurable delays
4. **Caching**: HTTP response caching for repeated requests

### Optimization

1. **Early Stopping**: Stop processing when all required fields are found
2. **Selective Scraping**: Prioritize high-value pages (university/lab sites)
3. **Batch Processing**: Process members in configurable batch sizes
4. **Resource Cleanup**: Proper browser and HTTP client lifecycle management

## Security Considerations

### Data Privacy

1. **Public Information Only**: Only scrape publicly available information
2. **No Personal Data**: Avoid collecting sensitive personal information
3. **Removal Process**: Provide mechanism for data removal requests

### Ethical Crawling

1. **Robots.txt Compliance**: Respect crawling restrictions
2. **Rate Limiting**: Avoid overwhelming target servers
3. **User Agent**: Proper identification with contact information
4. **Terms of Service**: Respect website terms and conditions

### API Security

1. **Key Management**: Secure handling of API keys via environment variables
2. **Request Validation**: Validate all external API responses
3. **Error Disclosure**: Avoid leaking sensitive information in error messages

## Deployment Architecture

### Local Development

- Python 3.10+ with virtual environment
- Playwright browser installation
- Environment configuration via .env file
- Make-based task automation

### Docker Deployment

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && playwright install --with-deps chromium
COPY . .
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "ellis_scraper", "run", "--max-members", "150"]
```

### Production Considerations

1. **Resource Limits**: Configure appropriate CPU and memory limits
2. **Monitoring**: Implement health checks and metrics collection
3. **Logging**: Structured logging for observability
4. **Backup**: Regular backup of output data
5. **Scheduling**: Cron-based or workflow-based scheduling for regular updates