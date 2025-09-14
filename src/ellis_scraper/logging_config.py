"""Comprehensive logging configuration and monitoring."""

import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
from contextlib import contextmanager

from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

from .config import settings

# Global console instance
console = Console()


class PerformanceTimer:
    """Context manager for timing operations."""
    
    def __init__(self, operation_name: str, logger: Optional[logging.Logger] = None):
        """Initialize timer.
        
        Args:
            operation_name: Name of the operation being timed
            logger: Logger to use for output
        """
        self.operation_name = operation_name
        self.logger = logger or logging.getLogger(__name__)
        self.start_time = None
        self.end_time = None
    
    def __enter__(self):
        """Start timing."""
        self.start_time = time.time()
        self.logger.info(f"Starting {self.operation_name}...")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """End timing and log results."""
        self.end_time = time.time()
        duration = self.end_time - self.start_time
        
        if exc_type is None:
            self.logger.info(f"Completed {self.operation_name} in {duration:.2f}s")
        else:
            self.logger.error(f"Failed {self.operation_name} after {duration:.2f}s: {exc_val}")
    
    @property
    def duration(self) -> Optional[float]:
        """Get duration if timing is complete."""
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return None


class ScrapingMetrics:
    """Tracks scraping metrics and statistics."""
    
    def __init__(self):
        """Initialize metrics."""
        self.reset()
    
    def reset(self):
        """Reset all metrics."""
        self.start_time = None
        self.end_time = None
        self.members_processed = 0
        self.members_successful = 0
        self.members_failed = 0
        self.urls_fetched = 0
        self.urls_successful = 0
        self.urls_failed = 0
        self.llm_calls = 0
        self.llm_successful = 0
        self.llm_failed = 0
        self.search_queries = 0
        self.search_results = 0
        self.errors = []
        self.warnings = []
    
    def start_session(self):
        """Start a scraping session."""
        self.start_time = datetime.now()
        logging.getLogger(__name__).info("Scraping session started")
    
    def end_session(self):
        """End a scraping session."""
        self.end_time = datetime.now()
        self._log_session_summary()
    
    def record_member_processed(self, success: bool = True):
        """Record a processed member."""
        self.members_processed += 1
        if success:
            self.members_successful += 1
        else:
            self.members_failed += 1
    
    def record_url_fetch(self, success: bool = True):
        """Record a URL fetch attempt."""
        self.urls_fetched += 1
        if success:
            self.urls_successful += 1
        else:
            self.urls_failed += 1
    
    def record_llm_call(self, success: bool = True):
        """Record an LLM API call."""
        self.llm_calls += 1
        if success:
            self.llm_successful += 1
        else:
            self.llm_failed += 1
    
    def record_search_query(self, results_count: int = 0):
        """Record a search query."""
        self.search_queries += 1
        self.search_results += results_count
    
    def record_error(self, error: str, context: str = ""):
        """Record an error."""
        error_entry = {
            'timestamp': datetime.now().isoformat(),
            'error': error,
            'context': context
        }
        self.errors.append(error_entry)
        logging.getLogger(__name__).error(f"Error in {context}: {error}")
    
    def record_warning(self, warning: str, context: str = ""):
        """Record a warning."""
        warning_entry = {
            'timestamp': datetime.now().isoformat(),
            'warning': warning,
            'context': context
        }
        self.warnings.append(warning_entry)
        logging.getLogger(__name__).warning(f"Warning in {context}: {warning}")
    
    def get_summary(self) -> Dict[str, Any]:
        """Get metrics summary."""
        duration = None
        if self.start_time and self.end_time:
            duration = (self.end_time - self.start_time).total_seconds()
        
        return {
            'session': {
                'start_time': self.start_time.isoformat() if self.start_time else None,
                'end_time': self.end_time.isoformat() if self.end_time else None,
                'duration_seconds': duration
            },
            'members': {
                'processed': self.members_processed,
                'successful': self.members_successful,
                'failed': self.members_failed,
                'success_rate': (self.members_successful / self.members_processed * 100) if self.members_processed > 0 else 0
            },
            'urls': {
                'fetched': self.urls_fetched,
                'successful': self.urls_successful,
                'failed': self.urls_failed,
                'success_rate': (self.urls_successful / self.urls_fetched * 100) if self.urls_fetched > 0 else 0
            },
            'llm': {
                'calls': self.llm_calls,
                'successful': self.llm_successful,
                'failed': self.llm_failed,
                'success_rate': (self.llm_successful / self.llm_calls * 100) if self.llm_calls > 0 else 0
            },
            'search': {
                'queries': self.search_queries,
                'total_results': self.search_results,
                'avg_results_per_query': (self.search_results / self.search_queries) if self.search_queries > 0 else 0
            },
            'errors': len(self.errors),
            'warnings': len(self.warnings)
        }
    
    def _log_session_summary(self):
        """Log session summary."""
        logger = logging.getLogger(__name__)
        summary = self.get_summary()
        
        logger.info("=== Scraping Session Summary ===")
        logger.info(f"Duration: {summary['session']['duration_seconds']:.2f}s")
        logger.info(f"Members processed: {summary['members']['processed']}")
        logger.info(f"Success rate: {summary['members']['success_rate']:.1f}%")
        logger.info(f"URLs fetched: {summary['urls']['fetched']}")
        logger.info(f"LLM calls: {summary['llm']['calls']}")
        logger.info(f"Search queries: {summary['search']['queries']}")
        logger.info(f"Errors: {summary['errors']}")
        logger.info(f"Warnings: {summary['warnings']}")


# Global metrics instance
metrics = ScrapingMetrics()


def setup_logging(verbose: bool = False, log_file: Optional[str] = None) -> None:
    """Setup comprehensive logging configuration.
    
    Args:
        verbose: Enable debug logging
        log_file: Optional log file path
    """
    # Determine log level
    level = logging.DEBUG if verbose else logging.INFO
    
    # Create formatters
    console_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S"
    )
    
    file_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    # Setup root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Add rich console handler
    console_handler = RichHandler(
        console=console,
        rich_tracebacks=True,
        show_path=verbose,
        show_time=verbose
    )
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)
    
    # Add file handler if specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_path, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)  # Always debug level for files
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    
    # Configure external library logging
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("playwright").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    
    # Log startup info
    logger = logging.getLogger(__name__)
    logger.info("Logging configured")
    logger.info(f"Log level: {logging.getLevelName(level)}")
    if log_file:
        logger.info(f"Log file: {log_file}")


@contextmanager
def timed_operation(operation_name: str, logger: Optional[logging.Logger] = None):
    """Context manager for timing operations with logging.
    
    Args:
        operation_name: Name of the operation
        logger: Logger to use
        
    Yields:
        PerformanceTimer instance
    """
    timer = PerformanceTimer(operation_name, logger)
    with timer:
        yield timer


def log_system_info():
    """Log system information for debugging."""
    import platform
    import sys
    
    logger = logging.getLogger(__name__)
    
    logger.info("=== System Information ===")
    logger.info(f"Platform: {platform.platform()}")
    logger.info(f"Python: {sys.version}")
    logger.info(f"Architecture: {platform.architecture()}")
    logger.info(f"Processor: {platform.processor()}")
    
    # Log configuration
    logger.info("=== Configuration ===")
    logger.info(f"User Agent: {settings.user_agent}")
    logger.info(f"Max Concurrency: {settings.max_concurrency}")
    logger.info(f"Request Delay: {settings.request_delay_seconds}s")
    logger.info(f"Timeout: {settings.timeout_seconds}s")
    logger.info(f"Brave API: {'Available' if settings.brave_api_key else 'Not configured'}")
    logger.info(f"DeepInfra API: {'Available' if settings.deepinfra_api_key else 'Not configured'}")


def create_progress_bar(description: str = "Processing...") -> Progress:
    """Create a standardized progress bar.
    
    Args:
        description: Progress bar description
        
    Returns:
        Configured Progress instance
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console
    )


class LoggingMixin:
    """Mixin class to add logging capabilities to other classes."""
    
    @property
    def logger(self) -> logging.Logger:
        """Get logger for this class."""
        return logging.getLogger(f"{self.__class__.__module__}.{self.__class__.__name__}")
    
    def log_info(self, message: str, **kwargs):
        """Log info message."""
        self.logger.info(message, **kwargs)
    
    def log_warning(self, message: str, **kwargs):
        """Log warning message."""
        self.logger.warning(message, **kwargs)
    
    def log_error(self, message: str, **kwargs):
        """Log error message."""
        self.logger.error(message, **kwargs)
    
    def log_debug(self, message: str, **kwargs):
        """Log debug message."""
        self.logger.debug(message, **kwargs)