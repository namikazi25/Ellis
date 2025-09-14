# Implementation Plan

- [x] 1. Set up project structure and core configuration



  - Create directory structure: src/ellis_scraper/, tests/, out/
  - Implement configuration management with Pydantic Settings model
  - Create .env.example with all required environment variables
  - Set up pyproject.toml with project metadata and dependencies
  - Create requirements.txt with all necessary packages



  - _Requirements: 7.1, 7.2, 7.5_

- [x] 2. Implement core data models and validation

  - Create Pydantic models for Member and EnrichedMember classes



  - Add field validation and constraints (research_interests length, recruiting status enum)
  - Implement serialization methods for CSV and JSONL output
  - Write unit tests for model validation and serialization
  - _Requirements: 9.2, 9.3, 5.2_




- [x] 3. Create browser automation foundation

  - Implement BrowserManager class with Playwright integration
  - Add context manager for proper browser lifecycle management
  - Create render_page method with network idle waiting and scrolling
  - Add error handling for browser failures and timeouts
  - Write tests for browser functionality with mock pages



  - _Requirements: 10.2, 4.4, 8.3_

- [x] 4. Build web crawler for ELLIS members directory

  - Implement scrape_members_list function using Playwright
  - Add flexible CSS selectors with fallback options (article, .member, .card, .grid-item)
  - Handle lazy loading by implementing scroll-to-bottom functionality



  - Extract member name, profile links, and affiliation hints
  - Add rate limiting and user agent configuration
  - Write tests with mock ELLIS member pages
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 4.1, 4.3_

- [x] 5. Implement pluggable search provider system



  - Create abstract SearchClient interface with search_person method
  - Implement BraveSearchClient using Brave Search API
  - Create NullSearchClient as fallback when no API key is provided
  - Add search result ranking logic (university/lab pages first)
  - Implement error handling and retry logic for search API calls
  - Write unit tests for both search implementations
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

- [x] 6. Build HTTP client and content fetching

  - Create fetch_url function using httpx with proper headers and timeouts
  - Add user agent configuration and request delay handling
  - Implement retry logic with exponential backoff for transient failures
  - Add error handling for various HTTP status codes and network issues
  - Create extract_snippets function for text extraction and section identification
  - Write tests for HTTP client with mock responses
  - _Requirements: 4.1, 4.3, 4.5, 8.1, 8.4_

- [x] 7. Implement LLM-based content extraction

  - Create DeepInfra API client for Gemma 3 integration
  - Design extraction prompt for research interests, recruiting status, and affiliation
  - Implement JSON response parsing with robust error handling
  - Add temperature and model configuration (temperature=0.2)
  - Create fallback mechanism when LLM extraction fails
  - Write tests for LLM extraction with mock API responses
  - _Requirements: 3.2, 3.4, 3.5, 3.6, 8.4_

- [x] 8. Build rule-based extraction fallback system


  - Implement keyword matching for research interests using predefined terms
  - Create regex patterns for PhD recruitment detection
  - Add affiliation extraction using university/institute patterns
  - Ensure rule-based system works independently of LLM
  - Write comprehensive tests for all rule-based extraction patterns
  - _Requirements: 3.3, 3.4, 3.5, 3.6_

- [x] 9. Create processing pipeline orchestration




  - Implement enrich_member function for single member processing
  - Add concurrency control using asyncio.Semaphore with configurable limits
  - Create main run function with bounded concurrency and delay management
  - Implement early stopping when all required fields are found
  - Add per-member error collection without stopping the entire pipeline
  - Write integration tests for pipeline processing
  - _Requirements: 4.2, 8.1, 8.3, 8.5_

- [x] 10. Implement data storage and output generation



  - Create CSV output using pandas with all required columns
  - Implement JSONL output using orjson for efficient serialization
  - Add atomic file writing to prevent corruption
  - Create out/ directory management and file path handling
  - Ensure proper UTF-8 encoding for all output files
  - Write tests for both output formats with sample data
  - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [x] 11. Build command-line interface



  - Create Typer-based CLI with run command and --max-members parameter
  - Add dry-run mode that only lists parsed member names
  - Implement validate command for output file schema checking
  - Add --only-names regex filter for processing member subsets
  - Create --keywords parameter for biasing link ranking and extraction
  - Configure CLI entry point in pyproject.toml
  - Write CLI tests with various parameter combinations
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

- [x] 12. Add comprehensive logging and monitoring


  - Implement structured logging with INFO, WARN, and ERROR levels
  - Add progress tracking and summary statistics reporting
  - Create log messages for all major processing steps and errors
  - Add timing information for performance monitoring
  - Ensure logs are written to stdout for container compatibility
  - Write tests to verify logging behavior
  - _Requirements: 8.2, 8.5_

- [x] 13. Create utility functions and helpers


  - Implement URL validation and normalization functions
  - Add text processing utilities for cleaning and formatting
  - Create helper functions for file path handling across platforms
  - Add configuration validation utilities
  - Write comprehensive unit tests for all utility functions
  - _Requirements: 9.1, 10.5_

- [x] 14. Set up development and deployment infrastructure



  - Create Makefile with install, run, test, fmt, and lint targets
  - Write Dockerfile with proper Python base image and Playwright setup
  - Add .gitignore with appropriate exclusions for Python projects
  - Create comprehensive README.md with quick start instructions
  - Add LICENSE file for open source distribution
  - _Requirements: 7.4, 10.4_

- [x] 15. Implement comprehensive test suite


  - Write unit tests for configuration loading and validation
  - Create tests for all data models and serialization
  - Add integration tests for browser automation and web scraping
  - Implement end-to-end acceptance tests processing 30 members
  - Create tests for error handling and fallback mechanisms
  - Add performance tests for concurrency and rate limiting
  - _Requirements: 9.3, 9.4, 9.5_

- [x] 16. Add final polish and optimization features


  - Implement caching for HTTP responses to avoid duplicate requests
  - Add memory usage optimization for large member lists
  - Create batch processing capabilities for very large datasets
  - Add configuration validation on startup
  - Implement graceful shutdown handling for interrupted processing
  - Write documentation for all public APIs and configuration options
  - _Requirements: 8.4, 10.1_

- [x] 17. Perform end-to-end validation and testing



  - Run acceptance test: process 30 members without exceptions
  - Verify CSV and JSONL output format correctness
  - Test operation with no API keys (reduced functionality mode)
  - Test operation with both Brave Search and DeepInfra API keys
  - Validate Docker container builds and runs successfully
  - Perform cross-platform testing (Linux, Mac, Windows)
  - _Requirements: 9.4, 9.5, 10.1, 10.4_