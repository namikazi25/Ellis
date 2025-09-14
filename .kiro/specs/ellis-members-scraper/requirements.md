# Requirements Document

## Introduction

The ELLIS Members Intelligence Scraper is a production-ready Python application that automatically crawls the ELLIS (European Laboratory for Learning and Intelligent Systems) members directory, discovers each member's associated academic pages through web search, and extracts structured information about their research interests, PhD recruitment status, and institutional affiliations. The system outputs comprehensive data in both CSV and JSONL formats for further analysis and research collaboration purposes.

## Requirements

### Requirement 1

**User Story:** As a researcher, I want to automatically scrape the ELLIS members directory, so that I can obtain a comprehensive list of all members with their basic profile information.

#### Acceptance Criteria

1. WHEN the system accesses https://ellis.eu/members THEN the system SHALL handle lazy-loaded content by scrolling to the end of the page
2. WHEN parsing member cards THEN the system SHALL extract name, affiliation hints, and profile links using flexible CSS selectors
3. WHEN encountering layout changes THEN the system SHALL use multiple fallback selectors (article, .member, .card, .grid-item)
4. WHEN processing member data THEN the system SHALL return a structured list of Member objects with name, ellis_profile, and ellis_aff_hint fields

### Requirement 2

**User Story:** As a researcher, I want the system to discover each member's academic pages through web search, so that I can access more detailed information beyond their ELLIS profile.

#### Acceptance Criteria

1. WHEN searching for a member THEN the system SHALL query external search providers using the member's name and relevant keywords
2. WHEN a Brave Search API key is provided THEN the system SHALL use Brave Search as the primary search provider
3. WHEN no search API key is available THEN the system SHALL gracefully fallback to processing only ELLIS profile pages
4. WHEN ranking search results THEN the system SHALL prioritize university/lab pages over social media profiles
5. WHEN limiting search results THEN the system SHALL process a maximum of 8 search results per member

### Requirement 3

**User Story:** As a researcher, I want the system to extract structured research information from academic pages, so that I can analyze research interests and recruitment opportunities.

#### Acceptance Criteria

1. WHEN processing web pages THEN the system SHALL extract full text content and identify relevant sections (Research, Interests, Open Positions, PhD, Supervision, Vacancies)
2. WHEN a DeepInfra API key is provided THEN the system SHALL use Gemma 3 LLM for intelligent information extraction
3. WHEN no LLM API key is available THEN the system SHALL use rule-based extraction with keyword matching
4. WHEN extracting research interests THEN the system SHALL return comma-separated terms limited to 12 items maximum
5. WHEN determining PhD recruitment status THEN the system SHALL return "yes", "no", or "unknown" based on explicit mentions
6. WHEN identifying affiliations THEN the system SHALL extract university/department information when clearly present

### Requirement 4

**User Story:** As a researcher, I want the system to operate with configurable rate limiting and politeness, so that I can scrape data responsibly without overwhelming target servers.

#### Acceptance Criteria

1. WHEN making web requests THEN the system SHALL respect configurable request delays (default 0.6 seconds)
2. WHEN running concurrent operations THEN the system SHALL limit concurrency to a configurable maximum (default 6)
3. WHEN accessing websites THEN the system SHALL use a proper User-Agent string identifying the scraper
4. WHEN encountering robots.txt THEN the system SHALL respect crawling restrictions
5. WHEN handling timeouts THEN the system SHALL use configurable timeout values (default 20 seconds)

### Requirement 5

**User Story:** As a researcher, I want the system to output structured data in multiple formats, so that I can use the results in different analysis tools and workflows.

#### Acceptance Criteria

1. WHEN processing is complete THEN the system SHALL generate a CSV file with columns: name, affiliation, research_interests, is_recruiting_phd, ellis_aff_hint, ellis_profile, searched_links
2. WHEN processing is complete THEN the system SHALL generate a JSONL file with one EnrichedMember object per line
3. WHEN writing output files THEN the system SHALL create them in an 'out/' directory
4. WHEN handling data serialization THEN the system SHALL use appropriate libraries (pandas for CSV, orjson for JSONL)

### Requirement 6

**User Story:** As a developer, I want a command-line interface with configurable options, so that I can run the scraper with different parameters for various use cases.

#### Acceptance Criteria

1. WHEN running the CLI THEN the system SHALL provide a 'run' command with --max-members parameter
2. WHEN using dry-run mode THEN the system SHALL only list parsed member names without scraping
3. WHEN validating outputs THEN the system SHALL provide a validate command to check output file schemas
4. WHEN filtering members THEN the system SHALL support --only-names regex filter for processing subsets
5. WHEN customizing extraction THEN the system SHALL support --keywords parameter to bias link ranking

### Requirement 7

**User Story:** As a developer, I want comprehensive configuration management, so that I can easily deploy and customize the scraper in different environments.

#### Acceptance Criteria

1. WHEN configuring the system THEN the system SHALL load settings from environment variables via .env file
2. WHEN API keys are missing THEN the system SHALL operate with reduced functionality rather than failing
3. WHEN deploying THEN the system SHALL provide Docker containerization with proper dependencies
4. WHEN developing THEN the system SHALL include a Makefile with common tasks (install, run, test, lint)
5. WHEN managing dependencies THEN the system SHALL use both requirements.txt and pyproject.toml for package management

### Requirement 8

**User Story:** As a developer, I want robust error handling and logging, so that I can monitor the scraping process and troubleshoot issues effectively.

#### Acceptance Criteria

1. WHEN errors occur THEN the system SHALL collect and store error messages per member without stopping the entire process
2. WHEN processing pages THEN the system SHALL log INFO, WARN, and ERROR messages to stdout
3. WHEN pages fail to load THEN the system SHALL continue processing other members and log the failure
4. WHEN extraction fails THEN the system SHALL fallback to alternative methods and log the fallback usage
5. WHEN the process completes THEN the system SHALL provide summary statistics of successful and failed extractions

### Requirement 9

**User Story:** As a developer, I want type-safe code with testing coverage, so that I can maintain code quality and reliability.

#### Acceptance Criteria

1. WHEN writing code THEN the system SHALL use Python type hints compatible with mypy
2. WHEN defining data structures THEN the system SHALL use Pydantic models for validation
3. WHEN testing THEN the system SHALL include unit tests for configuration, utilities, and models
4. WHEN validating functionality THEN the system SHALL pass acceptance tests that verify end-to-end operation
5. WHEN running with sample data THEN the system SHALL complete processing 30 members without exceptions

### Requirement 10

**User Story:** As a researcher, I want the system to work across different operating systems, so that I can use it in various computing environments.

#### Acceptance Criteria

1. WHEN running on different platforms THEN the system SHALL work headlessly on Linux, Mac, and Windows
2. WHEN using browser automation THEN the system SHALL use Playwright with Chromium for consistent JavaScript rendering
3. WHEN installing dependencies THEN the system SHALL automatically install required browser binaries
4. WHEN containerizing THEN the system SHALL provide a Dockerfile that works across platforms
5. WHEN handling file paths THEN the system SHALL use cross-platform compatible path operations