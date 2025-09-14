"""Tests for logging configuration and monitoring."""

import pytest
import logging
import tempfile
import time
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.ellis_scraper.logging_config import (
    PerformanceTimer, ScrapingMetrics, setup_logging, timed_operation,
    log_system_info, create_progress_bar, LoggingMixin, metrics
)


class TestPerformanceTimer:
    """Test cases for PerformanceTimer."""
    
    def test_timer_context_manager(self):
        """Test timer as context manager."""
        logger = MagicMock()
        
        with PerformanceTimer("test_operation", logger) as timer:
            time.sleep(0.01)  # Small delay
            assert timer.start_time is not None
            assert timer.end_time is None
        
        assert timer.end_time is not None
        assert timer.duration > 0
        assert timer.duration < 1  # Should be very quick
        
        # Verify logging calls
        logger.info.assert_any_call("Starting test_operation...")
        logger.info.assert_any_call(f"Completed test_operation in {timer.duration:.2f}s")
    
    def test_timer_with_exception(self):
        """Test timer behavior when exception occurs."""
        logger = MagicMock()
        
        with pytest.raises(ValueError):
            with PerformanceTimer("failing_operation", logger) as timer:
                raise ValueError("Test error")
        
        assert timer.duration is not None
        logger.error.assert_called_once()
        assert "Failed failing_operation" in logger.error.call_args[0][0]
    
    def test_timer_duration_property(self):
        """Test duration property."""
        timer = PerformanceTimer("test", MagicMock())
        
        # Before timing
        assert timer.duration is None
        
        # After timing
        with timer:
            pass
        
        assert timer.duration is not None
        assert timer.duration >= 0


class TestScrapingMetrics:
    """Test cases for ScrapingMetrics."""
    
    def setup_method(self):
        """Setup test environment."""
        self.metrics = ScrapingMetrics()
    
    def test_initial_state(self):
        """Test initial metrics state."""
        assert self.metrics.members_processed == 0
        assert self.metrics.members_successful == 0
        assert self.metrics.members_failed == 0
        assert self.metrics.urls_fetched == 0
        assert self.metrics.llm_calls == 0
        assert self.metrics.search_queries == 0
        assert len(self.metrics.errors) == 0
        assert len(self.metrics.warnings) == 0
    
    def test_record_member_processed(self):
        """Test recording processed members."""
        self.metrics.record_member_processed(success=True)
        self.metrics.record_member_processed(success=False)
        
        assert self.metrics.members_processed == 2
        assert self.metrics.members_successful == 1
        assert self.metrics.members_failed == 1
    
    def test_record_url_fetch(self):
        """Test recording URL fetches."""
        self.metrics.record_url_fetch(success=True)
        self.metrics.record_url_fetch(success=True)
        self.metrics.record_url_fetch(success=False)
        
        assert self.metrics.urls_fetched == 3
        assert self.metrics.urls_successful == 2
        assert self.metrics.urls_failed == 1
    
    def test_record_llm_call(self):
        """Test recording LLM calls."""
        self.metrics.record_llm_call(success=True)
        self.metrics.record_llm_call(success=False)
        
        assert self.metrics.llm_calls == 2
        assert self.metrics.llm_successful == 1
        assert self.metrics.llm_failed == 1
    
    def test_record_search_query(self):
        """Test recording search queries."""
        self.metrics.record_search_query(results_count=5)
        self.metrics.record_search_query(results_count=3)
        
        assert self.metrics.search_queries == 2
        assert self.metrics.search_results == 8
    
    def test_record_error(self):
        """Test recording errors."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_logger:
            mock_log = MagicMock()
            mock_logger.return_value = mock_log
            
            self.metrics.record_error("Test error", "test_context")
            
            assert len(self.metrics.errors) == 1
            assert self.metrics.errors[0]['error'] == "Test error"
            assert self.metrics.errors[0]['context'] == "test_context"
            assert 'timestamp' in self.metrics.errors[0]
            
            mock_log.error.assert_called_once()
    
    def test_record_warning(self):
        """Test recording warnings."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_logger:
            mock_log = MagicMock()
            mock_logger.return_value = mock_log
            
            self.metrics.record_warning("Test warning", "test_context")
            
            assert len(self.metrics.warnings) == 1
            assert self.metrics.warnings[0]['warning'] == "Test warning"
            assert self.metrics.warnings[0]['context'] == "test_context"
            
            mock_log.warning.assert_called_once()
    
    def test_session_lifecycle(self):
        """Test session start and end."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_logger:
            mock_log = MagicMock()
            mock_logger.return_value = mock_log
            
            self.metrics.start_session()
            assert self.metrics.start_time is not None
            
            # Add some data
            self.metrics.record_member_processed(True)
            self.metrics.record_url_fetch(True)
            
            self.metrics.end_session()
            assert self.metrics.end_time is not None
            
            # Should have logged session info
            mock_log.info.assert_called()
    
    def test_get_summary(self):
        """Test getting metrics summary."""
        # Add some test data
        self.metrics.start_session()
        self.metrics.record_member_processed(True)
        self.metrics.record_member_processed(False)
        self.metrics.record_url_fetch(True)
        self.metrics.record_llm_call(True)
        self.metrics.record_search_query(5)
        self.metrics.record_error("Test error")
        self.metrics.record_warning("Test warning")
        self.metrics.end_session()
        
        summary = self.metrics.get_summary()
        
        assert summary['members']['processed'] == 2
        assert summary['members']['successful'] == 1
        assert summary['members']['failed'] == 1
        assert summary['members']['success_rate'] == 50.0
        
        assert summary['urls']['fetched'] == 1
        assert summary['urls']['success_rate'] == 100.0
        
        assert summary['llm']['calls'] == 1
        assert summary['search']['queries'] == 1
        assert summary['search']['total_results'] == 5
        
        assert summary['errors'] == 1
        assert summary['warnings'] == 1
        
        assert 'session' in summary
        assert summary['session']['duration_seconds'] is not None
    
    def test_reset(self):
        """Test resetting metrics."""
        # Add some data
        self.metrics.record_member_processed(True)
        self.metrics.record_error("Test error")
        
        # Reset
        self.metrics.reset()
        
        # Should be back to initial state
        assert self.metrics.members_processed == 0
        assert len(self.metrics.errors) == 0


class TestLoggingSetup:
    """Test cases for logging setup."""
    
    def test_setup_logging_basic(self):
        """Test basic logging setup."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_get_logger:
            mock_logger = MagicMock()
            mock_get_logger.return_value = mock_logger
            
            setup_logging(verbose=False)
            
            # Should configure root logger
            mock_logger.setLevel.assert_called()
            mock_logger.addHandler.assert_called()
    
    def test_setup_logging_with_file(self):
        """Test logging setup with file output."""
        with tempfile.TemporaryDirectory() as temp_dir:
            log_file = Path(temp_dir) / "test.log"
            
            with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_get_logger:
                mock_logger = MagicMock()
                mock_get_logger.return_value = mock_logger
                
                setup_logging(verbose=True, log_file=str(log_file))
                
                # Should add both console and file handlers
                assert mock_logger.addHandler.call_count >= 2
    
    def test_setup_logging_verbose(self):
        """Test verbose logging setup."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_get_logger:
            mock_logger = MagicMock()
            mock_get_logger.return_value = mock_logger
            
            setup_logging(verbose=True)
            
            # Should set DEBUG level
            mock_logger.setLevel.assert_called_with(logging.DEBUG)


class TestTimedOperation:
    """Test cases for timed_operation context manager."""
    
    def test_timed_operation_success(self):
        """Test successful timed operation."""
        logger = MagicMock()
        
        with timed_operation("test_op", logger) as timer:
            time.sleep(0.01)
            assert isinstance(timer, PerformanceTimer)
        
        assert timer.duration is not None
        assert timer.duration > 0
    
    def test_timed_operation_with_exception(self):
        """Test timed operation with exception."""
        logger = MagicMock()
        
        with pytest.raises(ValueError):
            with timed_operation("failing_op", logger):
                raise ValueError("Test error")


class TestUtilityFunctions:
    """Test cases for utility functions."""
    
    def test_log_system_info(self):
        """Test logging system information."""
        with patch('src.ellis_scraper.logging_config.logging.getLogger') as mock_get_logger:
            mock_logger = MagicMock()
            mock_get_logger.return_value = mock_logger
            
            log_system_info()
            
            # Should log multiple info messages
            assert mock_logger.info.call_count > 5
            
            # Check some expected content
            calls = [call[0][0] for call in mock_logger.info.call_args_list]
            assert any("Platform:" in call for call in calls)
            assert any("Python:" in call for call in calls)
            assert any("Configuration" in call for call in calls)
    
    def test_create_progress_bar(self):
        """Test progress bar creation."""
        progress = create_progress_bar("Test progress")
        
        # Should return Progress instance
        from rich.progress import Progress
        assert isinstance(progress, Progress)


class TestLoggingMixin:
    """Test cases for LoggingMixin."""
    
    def test_logging_mixin(self):
        """Test LoggingMixin functionality."""
        class TestClass(LoggingMixin):
            pass
        
        obj = TestClass()
        
        # Should have logger property
        assert hasattr(obj, 'logger')
        assert isinstance(obj.logger, logging.Logger)
        
        # Should have logging methods
        assert hasattr(obj, 'log_info')
        assert hasattr(obj, 'log_warning')
        assert hasattr(obj, 'log_error')
        assert hasattr(obj, 'log_debug')
        
        # Test logging methods
        with patch.object(obj.logger, 'info') as mock_info:
            obj.log_info("Test message")
            mock_info.assert_called_once_with("Test message")


class TestGlobalMetrics:
    """Test cases for global metrics instance."""
    
    def test_global_metrics_exists(self):
        """Test that global metrics instance exists."""
        from src.ellis_scraper.logging_config import metrics
        assert isinstance(metrics, ScrapingMetrics)
    
    def test_global_metrics_functionality(self):
        """Test global metrics functionality."""
        # Reset to ensure clean state
        metrics.reset()
        
        # Use global metrics
        metrics.record_member_processed(True)
        
        assert metrics.members_processed == 1
        assert metrics.members_successful == 1