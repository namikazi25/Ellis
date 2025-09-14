"""Caching system for HTTP responses and extracted data."""

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Optional, Dict, Any, Union
import orjson
from datetime import datetime, timedelta

from .config import settings
from .utils import ensure_directory, calculate_file_hash

logger = logging.getLogger(__name__)


class ResponseCache:
    """HTTP response caching system."""
    
    def __init__(self, cache_dir: Union[str, Path] = ".cache", max_age_hours: int = 24):
        """Initialize cache.
        
        Args:
            cache_dir: Directory to store cache files
            max_age_hours: Maximum age of cached responses in hours
        """
        self.cache_dir = ensure_directory(cache_dir)
        self.max_age = timedelta(hours=max_age_hours)
        self.stats = {
            'hits': 0,
            'misses': 0,
            'expired': 0,
            'errors': 0
        }
    
    def _get_cache_key(self, url: str) -> str:
        """Generate cache key for URL.
        
        Args:
            url: URL to cache
            
        Returns:
            Cache key
        """
        return hashlib.md5(url.encode('utf-8')).hexdigest()
    
    def _get_cache_path(self, cache_key: str) -> Path:
        """Get cache file path.
        
        Args:
            cache_key: Cache key
            
        Returns:
            Path to cache file
        """
        return self.cache_dir / f"{cache_key}.json"
    
    def get(self, url: str) -> Optional[str]:
        """Get cached response.
        
        Args:
            url: URL to get from cache
            
        Returns:
            Cached content or None if not found/expired
        """
        try:
            cache_key = self._get_cache_key(url)
            cache_path = self._get_cache_path(cache_key)
            
            if not cache_path.exists():
                self.stats['misses'] += 1
                return None
            
            # Load cache entry
            with open(cache_path, 'rb') as f:
                cache_entry = orjson.loads(f.read())
            
            # Check expiration
            cached_time = datetime.fromisoformat(cache_entry['timestamp'])
            if datetime.now() - cached_time > self.max_age:
                self.stats['expired'] += 1
                cache_path.unlink()  # Remove expired cache
                return None
            
            self.stats['hits'] += 1
            logger.debug(f"Cache hit for {url}")
            return cache_entry['content']
            
        except Exception as e:
            self.stats['errors'] += 1
            logger.warning(f"Cache read error for {url}: {e}")
            return None
    
    def set(self, url: str, content: str) -> None:
        """Cache response.
        
        Args:
            url: URL to cache
            content: Content to cache
        """
        try:
            cache_key = self._get_cache_key(url)
            cache_path = self._get_cache_path(cache_key)
            
            cache_entry = {
                'url': url,
                'content': content,
                'timestamp': datetime.now().isoformat(),
                'size': len(content)
            }
            
            with open(cache_path, 'wb') as f:
                f.write(orjson.dumps(cache_entry))
            
            logger.debug(f"Cached response for {url}")
            
        except Exception as e:
            self.stats['errors'] += 1
            logger.warning(f"Cache write error for {url}: {e}")
    
    def clear_expired(self) -> int:
        """Clear expired cache entries.
        
        Returns:
            Number of entries cleared
        """
        cleared = 0
        
        try:
            for cache_file in self.cache_dir.glob("*.json"):
                try:
                    with open(cache_file, 'rb') as f:
                        cache_entry = orjson.loads(f.read())
                    
                    cached_time = datetime.fromisoformat(cache_entry['timestamp'])
                    if datetime.now() - cached_time > self.max_age:
                        cache_file.unlink()
                        cleared += 1
                        
                except Exception as e:
                    logger.warning(f"Error checking cache file {cache_file}: {e}")
                    cache_file.unlink()  # Remove corrupted cache
                    cleared += 1
            
            if cleared > 0:
                logger.info(f"Cleared {cleared} expired cache entries")
                
        except Exception as e:
            logger.error(f"Error clearing cache: {e}")
        
        return cleared
    
    def clear_all(self) -> int:
        """Clear all cache entries.
        
        Returns:
            Number of entries cleared
        """
        cleared = 0
        
        try:
            for cache_file in self.cache_dir.glob("*.json"):
                cache_file.unlink()
                cleared += 1
            
            logger.info(f"Cleared all {cleared} cache entries")
            
        except Exception as e:
            logger.error(f"Error clearing all cache: {e}")
        
        return cleared
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics.
        
        Returns:
            Cache statistics
        """
        total_requests = self.stats['hits'] + self.stats['misses']
        hit_rate = (self.stats['hits'] / total_requests * 100) if total_requests > 0 else 0
        
        # Get cache size info
        cache_files = list(self.cache_dir.glob("*.json"))
        total_size = sum(f.stat().st_size for f in cache_files if f.exists())
        
        return {
            'hits': self.stats['hits'],
            'misses': self.stats['misses'],
            'expired': self.stats['expired'],
            'errors': self.stats['errors'],
            'hit_rate_percent': round(hit_rate, 2),
            'total_entries': len(cache_files),
            'total_size_bytes': total_size,
            'cache_dir': str(self.cache_dir)
        }


class ExtractionCache:
    """Cache for extracted member information."""
    
    def __init__(self, cache_dir: Union[str, Path] = ".cache/extractions", max_age_hours: int = 168):
        """Initialize extraction cache.
        
        Args:
            cache_dir: Directory to store cache files
            max_age_hours: Maximum age in hours (default: 1 week)
        """
        self.cache_dir = ensure_directory(cache_dir)
        self.max_age = timedelta(hours=max_age_hours)
    
    def _get_cache_key(self, url: str, content_hash: str) -> str:
        """Generate cache key for extraction.
        
        Args:
            url: Source URL
            content_hash: Hash of content
            
        Returns:
            Cache key
        """
        combined = f"{url}:{content_hash}"
        return hashlib.md5(combined.encode('utf-8')).hexdigest()
    
    def get(self, url: str, content: str) -> Optional[Dict[str, str]]:
        """Get cached extraction result.
        
        Args:
            url: Source URL
            content: Content that was extracted from
            
        Returns:
            Cached extraction result or None
        """
        try:
            content_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
            cache_key = self._get_cache_key(url, content_hash)
            cache_path = self.cache_dir / f"{cache_key}.json"
            
            if not cache_path.exists():
                return None
            
            with open(cache_path, 'rb') as f:
                cache_entry = orjson.loads(f.read())
            
            # Check expiration
            cached_time = datetime.fromisoformat(cache_entry['timestamp'])
            if datetime.now() - cached_time > self.max_age:
                cache_path.unlink()
                return None
            
            logger.debug(f"Extraction cache hit for {url}")
            return cache_entry['extraction']
            
        except Exception as e:
            logger.warning(f"Extraction cache read error for {url}: {e}")
            return None
    
    def set(self, url: str, content: str, extraction: Dict[str, str]) -> None:
        """Cache extraction result.
        
        Args:
            url: Source URL
            content: Content that was extracted from
            extraction: Extraction result
        """
        try:
            content_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
            cache_key = self._get_cache_key(url, content_hash)
            cache_path = self.cache_dir / f"{cache_key}.json"
            
            cache_entry = {
                'url': url,
                'content_hash': content_hash,
                'extraction': extraction,
                'timestamp': datetime.now().isoformat()
            }
            
            with open(cache_path, 'wb') as f:
                f.write(orjson.dumps(cache_entry))
            
            logger.debug(f"Cached extraction for {url}")
            
        except Exception as e:
            logger.warning(f"Extraction cache write error for {url}: {e}")


class MemoryOptimizer:
    """Memory usage optimization utilities."""
    
    @staticmethod
    def batch_process_members(members: list, batch_size: int = 100):
        """Process members in batches to optimize memory usage.
        
        Args:
            members: List of members to process
            batch_size: Size of each batch
            
        Yields:
            Batches of members
        """
        for i in range(0, len(members), batch_size):
            yield members[i:i + batch_size]
    
    @staticmethod
    def cleanup_large_strings(obj: Any, max_length: int = 10000) -> Any:
        """Clean up large strings in objects to save memory.
        
        Args:
            obj: Object to clean up
            max_length: Maximum string length to keep
            
        Returns:
            Cleaned object
        """
        if isinstance(obj, str) and len(obj) > max_length:
            return obj[:max_length] + "... [truncated]"
        elif isinstance(obj, dict):
            return {k: MemoryOptimizer.cleanup_large_strings(v, max_length) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [MemoryOptimizer.cleanup_large_strings(item, max_length) for item in obj]
        else:
            return obj


class GracefulShutdown:
    """Graceful shutdown handler."""
    
    def __init__(self):
        """Initialize shutdown handler."""
        self.shutdown_requested = False
        self.cleanup_callbacks = []
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown."""
        import signal
        
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            self.shutdown_requested = True
            self._cleanup()
        
        # Handle common shutdown signals
        signal.signal(signal.SIGINT, signal_handler)   # Ctrl+C
        signal.signal(signal.SIGTERM, signal_handler)  # Termination request
        
        # Windows doesn't have SIGHUP
        if hasattr(signal, 'SIGHUP'):
            signal.signal(signal.SIGHUP, signal_handler)
    
    def add_cleanup_callback(self, callback):
        """Add cleanup callback.
        
        Args:
            callback: Function to call during cleanup
        """
        self.cleanup_callbacks.append(callback)
    
    def _cleanup(self):
        """Run cleanup callbacks."""
        for callback in self.cleanup_callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Error in cleanup callback: {e}")
    
    def is_shutdown_requested(self) -> bool:
        """Check if shutdown was requested.
        
        Returns:
            True if shutdown requested
        """
        return self.shutdown_requested


class ConfigValidator:
    """Enhanced configuration validation."""
    
    @staticmethod
    def validate_startup_config():
        """Validate configuration on startup.
        
        Raises:
            ValueError: If configuration is invalid
        """
        errors = []
        
        # Validate concurrency settings
        if settings.max_concurrency < 1:
            errors.append("MAX_CONCURRENCY must be at least 1")
        elif settings.max_concurrency > 50:
            errors.append("MAX_CONCURRENCY should not exceed 50 for stability")
        
        # Validate delay settings
        if settings.request_delay_seconds < 0:
            errors.append("REQUEST_DELAY_SECONDS cannot be negative")
        elif settings.request_delay_seconds > 10:
            logger.warning("REQUEST_DELAY_SECONDS is very high, this will slow down scraping significantly")
        
        # Validate timeout settings
        if settings.timeout_seconds < 5:
            errors.append("TIMEOUT_SECONDS should be at least 5 seconds")
        elif settings.timeout_seconds > 300:
            logger.warning("TIMEOUT_SECONDS is very high, this may cause long waits")
        
        # Validate user agent
        if not settings.user_agent or len(settings.user_agent.strip()) < 10:
            errors.append("USER_AGENT should be a descriptive string")
        
        # Check API key formats (basic validation)
        if settings.brave_api_key and len(settings.brave_api_key) < 10:
            logger.warning("BRAVE_API_KEY seems too short, please verify it's correct")
        
        if settings.deepinfra_api_key and len(settings.deepinfra_api_key) < 10:
            logger.warning("DEEPINFRA_API_KEY seems too short, please verify it's correct")
        
        if errors:
            raise ValueError("Configuration validation failed:\n" + "\n".join(f"- {error}" for error in errors))
        
        logger.info("Configuration validation passed")


# Global instances
response_cache = ResponseCache()
extraction_cache = ExtractionCache()
memory_optimizer = MemoryOptimizer()
graceful_shutdown = GracefulShutdown()


def optimize_for_large_datasets():
    """Apply optimizations for large dataset processing."""
    import gc
    
    # Force garbage collection
    gc.collect()
    
    # Clear expired caches
    response_cache.clear_expired()
    extraction_cache.clear_expired()
    
    logger.info("Applied large dataset optimizations")