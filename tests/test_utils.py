"""Tests for utility functions."""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import patch

from src.ellis_scraper.utils import (
    validate_url, normalize_url, clean_text, extract_domain, is_academic_domain,
    sanitize_filename, create_safe_path, calculate_file_hash, ensure_directory,
    get_file_size_human, parse_comma_separated, join_comma_separated,
    truncate_text, validate_email, extract_emails, get_system_info,
    retry_on_exception, ConfigValidator
)


class TestURLUtilities:
    """Test cases for URL utility functions."""
    
    def test_validate_url_valid(self):
        """Test URL validation with valid URLs."""
        valid_urls = [
            "https://example.com",
            "http://example.com/path",
            "https://sub.example.com/path?query=1",
            "https://example.com:8080/path"
        ]
        
        for url in valid_urls:
            assert validate_url(url) is True
    
    def test_validate_url_invalid(self):
        """Test URL validation with invalid URLs."""
        invalid_urls = [
            "",
            None,
            "not-a-url",
            "ftp://example.com",
            "https://",
            "http://",
            "https://example.com with spaces",
            "x" * 2000  # Too long
        ]
        
        for url in invalid_urls:
            assert validate_url(url) is False
    
    def test_normalize_url(self):
        """Test URL normalization."""
        # Basic normalization
        assert normalize_url("HTTPS://EXAMPLE.COM/PATH") == "https://example.com/PATH"
        
        # Remove default ports
        assert normalize_url("http://example.com:80/path") == "http://example.com/path"
        assert normalize_url("https://example.com:443/path") == "https://example.com/path"
        
        # Relative URL with base
        assert normalize_url("/path", "https://example.com") == "https://example.com/path"
        
        # Invalid URL
        assert normalize_url("invalid") is None
        assert normalize_url("") is None
    
    def test_extract_domain(self):
        """Test domain extraction."""
        assert extract_domain("https://example.com/path") == "example.com"
        assert extract_domain("http://SUB.EXAMPLE.COM") == "sub.example.com"
        assert extract_domain("invalid-url") is None
        assert extract_domain("") is None
    
    def test_is_academic_domain(self):
        """Test academic domain detection."""
        academic_urls = [
            "https://mit.edu",
            "https://cambridge.ac.uk",
            "https://university-example.com",
            "https://research.institut.fr"
        ]
        
        non_academic_urls = [
            "https://google.com",
            "https://facebook.com",
            "https://example.org"
        ]
        
        for url in academic_urls:
            assert is_academic_domain(url) is True
        
        for url in non_academic_urls:
            assert is_academic_domain(url) is False


class TestTextUtilities:
    """Test cases for text utility functions."""
    
    def test_clean_text(self):
        """Test text cleaning."""
        # Basic cleaning
        assert clean_text("  hello   world  ") == "hello world"
        
        # Unicode normalization
        assert clean_text("café") == "café"
        
        # Max length
        assert clean_text("hello world", max_length=8) == "hello..."
        
        # Empty input
        assert clean_text("") == ""
        assert clean_text(None) == ""
    
    def test_truncate_text(self):
        """Test text truncation."""
        text = "This is a long sentence that needs to be truncated"
        
        # Normal truncation
        result = truncate_text(text, 20)
        assert len(result) <= 20
        assert result.endswith("...")
        
        # No truncation needed
        short_text = "Short"
        assert truncate_text(short_text, 20) == short_text
        
        # Custom suffix
        result = truncate_text(text, 20, suffix=" [more]")
        assert result.endswith(" [more]")
    
    def test_parse_comma_separated(self):
        """Test comma-separated parsing."""
        # Basic parsing
        assert parse_comma_separated("a,b,c") == ["a", "b", "c"]
        
        # With whitespace
        assert parse_comma_separated("a, b , c ") == ["a", "b", "c"]
        
        # With empty values
        assert parse_comma_separated("a,,b,") == ["a", "b"]
        
        # Empty input
        assert parse_comma_separated("") == []
        assert parse_comma_separated(None) == []
    
    def test_join_comma_separated(self):
        """Test comma-separated joining."""
        # Basic joining
        assert join_comma_separated(["a", "b", "c"]) == "a, b, c"
        
        # With max items
        assert join_comma_separated(["a", "b", "c", "d"], max_items=2) == "a, b"
        
        # With empty items
        assert join_comma_separated(["a", "", "b", None]) == "a, b"
        
        # Empty input
        assert join_comma_separated([]) == ""


class TestFileUtilities:
    """Test cases for file utility functions."""
    
    def test_sanitize_filename(self):
        """Test filename sanitization."""
        # Invalid characters
        assert sanitize_filename("file<>name") == "file__name"
        
        # Whitespace
        assert sanitize_filename("file name.txt") == "file_name.txt"
        
        # Empty input
        assert sanitize_filename("") == "unnamed"
        assert sanitize_filename("   ") == "unnamed"
        
        # Long filename
        long_name = "x" * 300
        result = sanitize_filename(long_name)
        assert len(result) <= 255
    
    def test_create_safe_path(self):
        """Test safe path creation."""
        path = create_safe_path("folder", "file<name>.txt")
        
        assert isinstance(path, Path)
        assert "file_name_.txt" in str(path)
    
    def test_ensure_directory(self):
        """Test directory creation."""
        with tempfile.TemporaryDirectory() as temp_dir:
            test_dir = Path(temp_dir) / "new" / "nested" / "directory"
            
            result = ensure_directory(test_dir)
            
            assert result.exists()
            assert result.is_dir()
            assert result == test_dir
    
    def test_calculate_file_hash(self):
        """Test file hash calculation."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as f:
            f.write("test content")
            temp_path = f.name
        
        try:
            # Test MD5
            hash_md5 = calculate_file_hash(temp_path, 'md5')
            assert len(hash_md5) == 32
            assert isinstance(hash_md5, str)
            
            # Test SHA256
            hash_sha256 = calculate_file_hash(temp_path, 'sha256')
            assert len(hash_sha256) == 64
            
        finally:
            os.unlink(temp_path)
    
    def test_get_file_size_human(self):
        """Test human-readable file size."""
        assert get_file_size_human(0) == "0 B"
        assert get_file_size_human(1024) == "1.0 KB"
        assert get_file_size_human(1024 * 1024) == "1.0 MB"
        assert get_file_size_human(1024 * 1024 * 1024) == "1.0 GB"


class TestEmailUtilities:
    """Test cases for email utility functions."""
    
    def test_validate_email(self):
        """Test email validation."""
        valid_emails = [
            "test@example.com",
            "user.name@domain.co.uk",
            "user+tag@example.org"
        ]
        
        invalid_emails = [
            "",
            None,
            "not-an-email",
            "@example.com",
            "test@",
            "test.example.com"
        ]
        
        for email in valid_emails:
            assert validate_email(email) is True
        
        for email in invalid_emails:
            assert validate_email(email) is False
    
    def test_extract_emails(self):
        """Test email extraction from text."""
        text = "Contact us at info@example.com or support@test.org for help."
        
        emails = extract_emails(text)
        
        assert len(emails) == 2
        assert "info@example.com" in emails
        assert "support@test.org" in emails
        
        # Test deduplication
        text_with_duplicates = "Email: test@example.com and test@example.com again"
        emails = extract_emails(text_with_duplicates)
        assert len(emails) == 1
        assert emails[0] == "test@example.com"


class TestSystemUtilities:
    """Test cases for system utility functions."""
    
    def test_get_system_info(self):
        """Test system information gathering."""
        info = get_system_info()
        
        assert isinstance(info, dict)
        assert 'platform' in info
        assert 'python_version' in info
        assert 'working_directory' in info
        assert 'environment_variables' in info
        
        # Should not include sensitive environment variables
        env_vars = info['environment_variables']
        sensitive_keys = [key for key in env_vars.keys() 
                         if any(word in key.lower() for word in ['key', 'token', 'password', 'secret'])]
        assert len(sensitive_keys) == 0


class TestRetryDecorator:
    """Test cases for retry decorator."""
    
    def test_retry_success(self):
        """Test retry decorator with successful function."""
        call_count = 0
        
        @retry_on_exception(max_attempts=3)
        def test_function():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = test_function()
        assert result == "success"
        assert call_count == 1
    
    def test_retry_with_failures(self):
        """Test retry decorator with initial failures."""
        call_count = 0
        
        @retry_on_exception(max_attempts=3, delay=0.01)  # Fast retry for testing
        def test_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("Temporary failure")
            return "success"
        
        result = test_function()
        assert result == "success"
        assert call_count == 3
    
    def test_retry_max_attempts_exceeded(self):
        """Test retry decorator when max attempts exceeded."""
        call_count = 0
        
        @retry_on_exception(max_attempts=2, delay=0.01)
        def test_function():
            nonlocal call_count
            call_count += 1
            raise ValueError("Always fails")
        
        with pytest.raises(ValueError, match="Always fails"):
            test_function()
        
        assert call_count == 2


class TestConfigValidator:
    """Test cases for ConfigValidator."""
    
    def test_validate_positive_int(self):
        """Test positive integer validation."""
        # Valid values
        assert ConfigValidator.validate_positive_int(5, "test") == 5
        assert ConfigValidator.validate_positive_int("10", "test") == 10
        
        # Invalid values
        with pytest.raises(ValueError):
            ConfigValidator.validate_positive_int(0, "test")
        
        with pytest.raises(ValueError):
            ConfigValidator.validate_positive_int(-1, "test")
        
        with pytest.raises(ValueError):
            ConfigValidator.validate_positive_int("invalid", "test")
    
    def test_validate_positive_float(self):
        """Test positive float validation."""
        # Valid values
        assert ConfigValidator.validate_positive_float(5.5, "test") == 5.5
        assert ConfigValidator.validate_positive_float("10.2", "test") == 10.2
        assert ConfigValidator.validate_positive_float(0.0, "test", min_value=0.0) == 0.0
        
        # Invalid values
        with pytest.raises(ValueError):
            ConfigValidator.validate_positive_float(-1.0, "test")
        
        with pytest.raises(ValueError):
            ConfigValidator.validate_positive_float("invalid", "test")
    
    def test_validate_string(self):
        """Test string validation."""
        # Valid values
        assert ConfigValidator.validate_string("hello", "test") == "hello"
        assert ConfigValidator.validate_string("test", "test", min_length=1, max_length=10) == "test"
        
        # Invalid values
        with pytest.raises(ValueError):
            ConfigValidator.validate_string(123, "test")
        
        with pytest.raises(ValueError):
            ConfigValidator.validate_string("", "test", min_length=1)
        
        with pytest.raises(ValueError):
            ConfigValidator.validate_string("toolong", "test", max_length=5)