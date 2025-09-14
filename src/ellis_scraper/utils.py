"""Utility functions and helpers."""

import re
import os
import sys
import hashlib
from pathlib import Path
from typing import List, Optional, Dict, Any, Union
from urllib.parse import urlparse, urljoin, quote, unquote
import unicodedata


def validate_url(url: str) -> bool:
    """Validate URL format.
    
    Args:
        url: URL to validate
        
    Returns:
        True if valid URL, False otherwise
    """
    if not url or not isinstance(url, str):
        return False
    
    try:
        parsed = urlparse(url.strip())
        return all([
            parsed.scheme in ['http', 'https'],
            parsed.netloc,
            len(url) < 2000,  # Reasonable length limit
            not any(char in url for char in [' ', '\n', '\r', '\t'])  # No whitespace
        ])
    except Exception:
        return False


def normalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    """Normalize and clean URL.
    
    Args:
        url: URL to normalize
        base_url: Base URL for relative URLs
        
    Returns:
        Normalized URL or None if invalid
    """
    if not url:
        return None
    
    url = url.strip()
    
    # Handle relative URLs
    if base_url and not url.startswith(('http://', 'https://')):
        url = urljoin(base_url, url)
    
    # Validate after normalization
    if not validate_url(url):
        return None
    
    try:
        parsed = urlparse(url)
        
        # Normalize components
        scheme = parsed.scheme.lower()
        netloc = parsed.netloc.lower()
        path = quote(unquote(parsed.path), safe='/')
        
        # Remove default ports
        if ':80' in netloc and scheme == 'http':
            netloc = netloc.replace(':80', '')
        elif ':443' in netloc and scheme == 'https':
            netloc = netloc.replace(':443', '')
        
        # Reconstruct URL
        normalized = f"{scheme}://{netloc}{path}"
        if parsed.query:
            normalized += f"?{parsed.query}"
        if parsed.fragment:
            normalized += f"#{parsed.fragment}"
        
        return normalized
        
    except Exception:
        return None


def clean_text(text: str, max_length: Optional[int] = None) -> str:
    """Clean and normalize text content.
    
    Args:
        text: Text to clean
        max_length: Maximum length to truncate to
        
    Returns:
        Cleaned text
    """
    if not text:
        return ""
    
    # Normalize unicode
    text = unicodedata.normalize('NFKC', text)
    
    # Remove control characters except newlines and tabs
    text = ''.join(char for char in text if unicodedata.category(char)[0] != 'C' or char in '\n\t')
    
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()
    
    # Truncate if needed
    if max_length and len(text) > max_length:
        text = text[:max_length].rsplit(' ', 1)[0] + '...'
    
    return text


def extract_domain(url: str) -> Optional[str]:
    """Extract domain from URL.
    
    Args:
        url: URL to extract domain from
        
    Returns:
        Domain name or None if invalid
    """
    try:
        parsed = urlparse(url)
        return parsed.netloc.lower() if parsed.netloc else None
    except Exception:
        return None


def is_academic_domain(url: str) -> bool:
    """Check if URL is from an academic domain.
    
    Args:
        url: URL to check
        
    Returns:
        True if academic domain
    """
    domain = extract_domain(url)
    if not domain:
        return False
    
    academic_tlds = ['.edu', '.ac.uk', '.ac.', '.uni-', '.university']
    academic_keywords = ['university', 'college', 'institut', 'academic', 'research']
    
    # Check TLDs
    if any(tld in domain for tld in academic_tlds):
        return True
    
    # Check keywords
    if any(keyword in domain for keyword in academic_keywords):
        return True
    
    return False


def sanitize_filename(filename: str, max_length: int = 255) -> str:
    """Sanitize filename for cross-platform compatibility.
    
    Args:
        filename: Original filename
        max_length: Maximum filename length
        
    Returns:
        Sanitized filename
    """
    if not filename:
        return "unnamed"
    
    # Remove or replace invalid characters
    invalid_chars = r'<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, '_')
    
    # Remove control characters
    filename = ''.join(char for char in filename if ord(char) >= 32)
    
    # Normalize whitespace
    filename = re.sub(r'\s+', '_', filename.strip())
    
    # Remove leading/trailing dots and spaces (Windows compatibility)
    filename = filename.strip('. ')
    
    # Ensure not empty
    if not filename:
        filename = "unnamed"
    
    # Truncate if too long
    if len(filename) > max_length:
        name, ext = os.path.splitext(filename)
        max_name_length = max_length - len(ext)
        filename = name[:max_name_length] + ext
    
    return filename


def create_safe_path(*parts: str, base_path: Optional[Union[str, Path]] = None) -> Path:
    """Create a safe file path from components.
    
    Args:
        *parts: Path components
        base_path: Base path to join to
        
    Returns:
        Safe Path object
    """
    # Sanitize all parts
    safe_parts = [sanitize_filename(str(part)) for part in parts if part]
    
    if base_path:
        path = Path(base_path)
        for part in safe_parts:
            path = path / part
    else:
        path = Path(*safe_parts) if safe_parts else Path('.')
    
    return path


def calculate_file_hash(file_path: Union[str, Path], algorithm: str = 'md5') -> str:
    """Calculate hash of a file.
    
    Args:
        file_path: Path to file
        algorithm: Hash algorithm (md5, sha1, sha256)
        
    Returns:
        Hex digest of file hash
    """
    hash_obj = hashlib.new(algorithm)
    
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_obj.update(chunk)
    
    return hash_obj.hexdigest()


def ensure_directory(path: Union[str, Path]) -> Path:
    """Ensure directory exists, create if necessary.
    
    Args:
        path: Directory path
        
    Returns:
        Path object
    """
    path_obj = Path(path)
    path_obj.mkdir(parents=True, exist_ok=True)
    return path_obj


def get_file_size_human(size_bytes: int) -> str:
    """Convert file size to human readable format.
    
    Args:
        size_bytes: Size in bytes
        
    Returns:
        Human readable size string
    """
    if size_bytes == 0:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB", "TB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.1f} {size_names[i]}"


def parse_comma_separated(value: str, clean: bool = True) -> List[str]:
    """Parse comma-separated string into list.
    
    Args:
        value: Comma-separated string
        clean: Whether to clean and filter empty values
        
    Returns:
        List of parsed values
    """
    if not value:
        return []
    
    items = [item.strip() for item in value.split(',')]
    
    if clean:
        items = [item for item in items if item]
    
    return items


def join_comma_separated(items: List[str], max_items: Optional[int] = None) -> str:
    """Join list into comma-separated string.
    
    Args:
        items: List of items to join
        max_items: Maximum number of items to include
        
    Returns:
        Comma-separated string
    """
    if not items:
        return ""
    
    # Filter out empty items
    filtered_items = [str(item).strip() for item in items if str(item).strip()]
    
    # Limit items if specified
    if max_items and len(filtered_items) > max_items:
        filtered_items = filtered_items[:max_items]
    
    return ', '.join(filtered_items)


def truncate_text(text: str, max_length: int, suffix: str = "...") -> str:
    """Truncate text to maximum length.
    
    Args:
        text: Text to truncate
        max_length: Maximum length
        suffix: Suffix to add when truncated
        
    Returns:
        Truncated text
    """
    if not text or len(text) <= max_length:
        return text
    
    # Try to break at word boundary
    truncated = text[:max_length - len(suffix)]
    last_space = truncated.rfind(' ')
    
    if last_space > max_length * 0.7:  # If we can break at a reasonable point
        truncated = truncated[:last_space]
    
    return truncated + suffix


def validate_email(email: str) -> bool:
    """Validate email address format.
    
    Args:
        email: Email address to validate
        
    Returns:
        True if valid email format
    """
    if not email or not isinstance(email, str):
        return False
    
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email.strip()))


def extract_emails(text: str) -> List[str]:
    """Extract email addresses from text.
    
    Args:
        text: Text to search for emails
        
    Returns:
        List of found email addresses
    """
    if not text:
        return []
    
    pattern = r'\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b'
    emails = re.findall(pattern, text)
    
    # Validate and deduplicate
    valid_emails = []
    seen = set()
    
    for email in emails:
        email = email.lower().strip()
        if validate_email(email) and email not in seen:
            valid_emails.append(email)
            seen.add(email)
    
    return valid_emails


def get_system_info() -> Dict[str, Any]:
    """Get system information for debugging.
    
    Returns:
        Dictionary with system information
    """
    import platform
    
    return {
        'platform': platform.platform(),
        'system': platform.system(),
        'release': platform.release(),
        'version': platform.version(),
        'machine': platform.machine(),
        'processor': platform.processor(),
        'python_version': sys.version,
        'python_executable': sys.executable,
        'working_directory': os.getcwd(),
        'environment_variables': {
            key: value for key, value in os.environ.items()
            if not key.lower().endswith(('key', 'token', 'password', 'secret'))
        }
    }


def retry_on_exception(max_attempts: int = 3, delay: float = 1.0, backoff: float = 2.0):
    """Decorator for retrying functions on exception.
    
    Args:
        max_attempts: Maximum number of attempts
        delay: Initial delay between attempts
        backoff: Backoff multiplier for delay
        
    Returns:
        Decorator function
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            current_delay = delay
            
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_attempts - 1:
                        raise
                    
                    import time
                    time.sleep(current_delay)
                    current_delay *= backoff
            
        return wrapper
    return decorator


class ConfigValidator:
    """Utility class for validating configuration."""
    
    @staticmethod
    def validate_positive_int(value: Any, name: str, min_value: int = 1) -> int:
        """Validate positive integer value.
        
        Args:
            value: Value to validate
            name: Name of the configuration
            min_value: Minimum allowed value
            
        Returns:
            Validated integer value
            
        Raises:
            ValueError: If validation fails
        """
        try:
            int_value = int(value)
            if int_value < min_value:
                raise ValueError(f"{name} must be at least {min_value}, got {int_value}")
            return int_value
        except (TypeError, ValueError) as e:
            raise ValueError(f"Invalid {name}: {e}")
    
    @staticmethod
    def validate_positive_float(value: Any, name: str, min_value: float = 0.0) -> float:
        """Validate positive float value.
        
        Args:
            value: Value to validate
            name: Name of the configuration
            min_value: Minimum allowed value
            
        Returns:
            Validated float value
            
        Raises:
            ValueError: If validation fails
        """
        try:
            float_value = float(value)
            if float_value < min_value:
                raise ValueError(f"{name} must be at least {min_value}, got {float_value}")
            return float_value
        except (TypeError, ValueError) as e:
            raise ValueError(f"Invalid {name}: {e}")
    
    @staticmethod
    def validate_string(value: Any, name: str, min_length: int = 1, max_length: Optional[int] = None) -> str:
        """Validate string value.
        
        Args:
            value: Value to validate
            name: Name of the configuration
            min_length: Minimum string length
            max_length: Maximum string length
            
        Returns:
            Validated string value
            
        Raises:
            ValueError: If validation fails
        """
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a string, got {type(value).__name__}")
        
        if len(value) < min_length:
            raise ValueError(f"{name} must be at least {min_length} characters long")
        
        if max_length and len(value) > max_length:
            raise ValueError(f"{name} must be at most {max_length} characters long")
        
        return value