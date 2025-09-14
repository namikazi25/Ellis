"""HTTP client for web content fetching."""

import asyncio
import logging
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urlparse, urljoin
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from .config import settings

logger = logging.getLogger(__name__)


class HTTPClient:
    """Robust HTTP client for fetching web content."""
    
    def __init__(self):
        """Initialize HTTP client."""
        self.session: Optional[httpx.AsyncClient] = None
        self._setup_headers()
    
    def _setup_headers(self) -> None:
        """Setup default headers for requests."""
        self.default_headers = {
            'User-Agent': settings.user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        }
    
    async def __aenter__(self) -> 'HTTPClient':
        """Async context manager entry."""
        await self.start()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def start(self) -> None:
        """Start the HTTP client session."""
        if self.session is None:
            self.session = httpx.AsyncClient(
                timeout=httpx.Timeout(settings.timeout_seconds),
                follow_redirects=True,
                headers=self.default_headers,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=100)
            )
            logger.debug("HTTP client session started")
    
    async def close(self) -> None:
        """Close the HTTP client session."""
        if self.session:
            await self.session.aclose()
            self.session = None
            logger.debug("HTTP client session closed")
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.ReadError,
            httpx.NetworkError
        ))
    )
    async def fetch_url(self, url: str, **kwargs) -> Optional[str]:
        """Fetch URL content with retry logic and error handling.
        
        Args:
            url: URL to fetch
            **kwargs: Additional arguments for the request
            
        Returns:
            HTML content or None if failed
        """
        if not self.session:
            await self.start()
        
        try:
            logger.debug(f"Fetching URL: {url}")
            
            # Validate URL
            if not self._is_valid_url(url):
                logger.warning(f"Invalid URL format: {url}")
                return None
            
            # Apply rate limiting
            await self._apply_rate_limit()
            
            # Make request
            response = await self.session.get(url, **kwargs)
            
            # Check response status
            if response.status_code == 200:
                content = response.text
                logger.info(f"Successfully fetched {url} ({len(content)} chars)")
                return content
            elif response.status_code in [301, 302, 303, 307, 308]:
                # Redirects should be handled automatically, but log if we see them
                logger.info(f"Redirect response {response.status_code} for {url}")
                return response.text if response.text else None
            elif response.status_code == 404:
                logger.warning(f"Page not found (404): {url}")
                return None
            elif response.status_code == 403:
                logger.warning(f"Access forbidden (403): {url}")
                return None
            elif response.status_code == 429:
                logger.warning(f"Rate limited (429): {url}")
                # Wait longer for rate limiting
                await asyncio.sleep(5)
                return None
            else:
                logger.warning(f"HTTP {response.status_code} for {url}")
                return None
                
        except httpx.TimeoutException:
            logger.warning(f"Timeout fetching {url}")
            raise  # Let retry handle this
        except httpx.HTTPStatusError as e:
            logger.warning(f"HTTP error {e.response.status_code} for {url}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {e}")
            return None
    
    async def fetch_multiple_urls(self, urls: list[str], max_concurrent: int = 5) -> Dict[str, Optional[str]]:
        """Fetch multiple URLs concurrently.
        
        Args:
            urls: List of URLs to fetch
            max_concurrent: Maximum concurrent requests
            
        Returns:
            Dictionary mapping URLs to their content (or None if failed)
        """
        if not self.session:
            await self.start()
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def fetch_with_semaphore(url: str) -> Tuple[str, Optional[str]]:
            async with semaphore:
                content = await self.fetch_url(url)
                return url, content
        
        logger.info(f"Fetching {len(urls)} URLs with max {max_concurrent} concurrent requests")
        
        tasks = [fetch_with_semaphore(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        url_content_map = {}
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"Task failed with exception: {result}")
                continue
            
            url, content = result
            url_content_map[url] = content
        
        successful_fetches = sum(1 for content in url_content_map.values() if content is not None)
        logger.info(f"Successfully fetched {successful_fetches}/{len(urls)} URLs")
        
        return url_content_map
    
    async def head_request(self, url: str) -> Optional[Dict[str, Any]]:
        """Make a HEAD request to get URL metadata.
        
        Args:
            url: URL to check
            
        Returns:
            Dictionary with response metadata or None if failed
        """
        if not self.session:
            await self.start()
        
        try:
            response = await self.session.head(url, timeout=10)
            
            return {
                'status_code': response.status_code,
                'content_type': response.headers.get('content-type', ''),
                'content_length': response.headers.get('content-length'),
                'last_modified': response.headers.get('last-modified'),
                'server': response.headers.get('server', ''),
                'url': str(response.url)  # Final URL after redirects
            }
        except Exception as e:
            logger.debug(f"HEAD request failed for {url}: {e}")
            return None
    
    def _is_valid_url(self, url: str) -> bool:
        """Validate URL format.
        
        Args:
            url: URL to validate
            
        Returns:
            True if valid, False otherwise
        """
        try:
            parsed = urlparse(url)
            return all([
                parsed.scheme in ['http', 'https'],
                parsed.netloc,
                len(url) < 2000  # Reasonable URL length limit
            ])
        except Exception:
            return False
    
    async def _apply_rate_limit(self) -> None:
        """Apply rate limiting delay."""
        if settings.request_delay_seconds > 0:
            await asyncio.sleep(settings.request_delay_seconds)
    
    def is_likely_html_content(self, url: str, content_type: str = '') -> bool:
        """Check if URL is likely to contain HTML content.
        
        Args:
            url: URL to check
            content_type: Content-Type header value
            
        Returns:
            True if likely HTML content
        """
        # Check content type
        if content_type:
            html_types = ['text/html', 'application/xhtml+xml']
            if any(html_type in content_type.lower() for html_type in html_types):
                return True
        
        # Check URL extension
        url_lower = url.lower()
        
        # Skip obvious non-HTML files
        skip_extensions = [
            '.pdf', '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx',
            '.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp',
            '.mp4', '.avi', '.mov', '.wmv', '.mp3', '.wav',
            '.zip', '.tar', '.gz', '.rar', '.7z',
            '.css', '.js', '.json', '.xml', '.txt'
        ]
        
        if any(url_lower.endswith(ext) for ext in skip_extensions):
            return False
        
        # Default to True for ambiguous cases
        return True


# Convenience functions
async def fetch_single_url(url: str) -> Optional[str]:
    """Fetch a single URL using a temporary HTTP client.
    
    Args:
        url: URL to fetch
        
    Returns:
        Content or None if failed
    """
    async with HTTPClient() as client:
        return await client.fetch_url(url)


async def check_url_accessibility(url: str) -> bool:
    """Check if a URL is accessible.
    
    Args:
        url: URL to check
        
    Returns:
        True if accessible, False otherwise
    """
    async with HTTPClient() as client:
        metadata = await client.head_request(url)
        return metadata is not None and metadata['status_code'] == 200