"""Tests for HTTP client."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from src.ellis_scraper.http_client import HTTPClient, fetch_single_url, check_url_accessibility


class TestHTTPClient:
    """Test cases for HTTPClient."""
    
    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test HTTP client as async context manager."""
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client_class.return_value = mock_client
            
            async with HTTPClient() as client:
                assert client.session == mock_client
            
            # Verify session was closed
            mock_client.aclose.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_fetch_url_success(self):
        """Test successful URL fetching."""
        with patch('httpx.AsyncClient') as mock_client_class:
            # Setup mock response
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.text = "<html><body>Test content</body></html>"
            
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client_class.return_value = mock_client
            
            # Test fetch
            client = HTTPClient()
            await client.start()
            
            content = await client.fetch_url("https://example.com")
            
            assert content == "<html><body>Test content</body></html>"
            mock_client.get.assert_called_once_with("https://example.com")
            
            await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_url_404_error(self):
        """Test handling of 404 errors."""
        with patch('httpx.AsyncClient') as mock_client_class:
            # Setup mock 404 response
            mock_response = MagicMock()
            mock_response.status_code = 404
            
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client_class.return_value = mock_client
            
            # Test fetch
            client = HTTPClient()
            await client.start()
            
            content = await client.fetch_url("https://example.com/notfound")
            
            assert content is None
            
            await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_url_timeout(self):
        """Test handling of timeout errors."""
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("Timeout"))
            mock_client_class.return_value = mock_client
            
            # Test fetch with timeout
            client = HTTPClient()
            await client.start()
            
            # Should retry and eventually return None
            content = await client.fetch_url("https://slow-example.com")
            
            assert content is None
            # Should have retried 3 times
            assert mock_client.get.call_count == 3
            
            await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_url_invalid_url(self):
        """Test handling of invalid URLs."""
        client = HTTPClient()
        await client.start()
        
        # Test various invalid URLs
        invalid_urls = [
            "not-a-url",
            "ftp://example.com",
            "",
            "http://",
            "https://" + "x" * 2000  # Too long
        ]
        
        for url in invalid_urls:
            content = await client.fetch_url(url)
            assert content is None
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_multiple_urls(self):
        """Test fetching multiple URLs concurrently."""
        with patch('httpx.AsyncClient') as mock_client_class:
            # Setup mock responses
            def mock_get(url):
                if "success" in url:
                    response = MagicMock()
                    response.status_code = 200
                    response.text = f"Content from {url}"
                    return response
                else:
                    response = MagicMock()
                    response.status_code = 404
                    return response
            
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(side_effect=mock_get)
            mock_client_class.return_value = mock_client
            
            # Test multiple URLs
            urls = [
                "https://success1.com",
                "https://success2.com", 
                "https://fail.com"
            ]
            
            client = HTTPClient()
            await client.start()
            
            results = await client.fetch_multiple_urls(urls, max_concurrent=2)
            
            assert len(results) == 3
            assert "Content from https://success1.com" in results["https://success1.com"]
            assert "Content from https://success2.com" in results["https://success2.com"]
            assert results["https://fail.com"] is None
            
            await client.close()
    
    @pytest.mark.asyncio
    async def test_head_request(self):
        """Test HEAD request functionality."""
        with patch('httpx.AsyncClient') as mock_client_class:
            # Setup mock HEAD response
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.headers = {
                'content-type': 'text/html; charset=utf-8',
                'content-length': '1234',
                'server': 'nginx/1.18.0'
            }
            mock_response.url = "https://example.com"
            
            mock_client = AsyncMock()
            mock_client.head = AsyncMock(return_value=mock_response)
            mock_client_class.return_value = mock_client
            
            # Test HEAD request
            client = HTTPClient()
            await client.start()
            
            metadata = await client.head_request("https://example.com")
            
            assert metadata is not None
            assert metadata['status_code'] == 200
            assert metadata['content_type'] == 'text/html; charset=utf-8'
            assert metadata['content_length'] == '1234'
            assert metadata['server'] == 'nginx/1.18.0'
            
            await client.close()
    
    def test_is_valid_url(self):
        """Test URL validation."""
        client = HTTPClient()
        
        # Valid URLs
        valid_urls = [
            "https://example.com",
            "http://example.com/path",
            "https://sub.example.com/path?query=1",
        ]
        
        for url in valid_urls:
            assert client._is_valid_url(url) is True
        
        # Invalid URLs
        invalid_urls = [
            "not-a-url",
            "ftp://example.com",
            "",
            "http://",
            "https://" + "x" * 2000,  # Too long
        ]
        
        for url in invalid_urls:
            assert client._is_valid_url(url) is False
    
    def test_is_likely_html_content(self):
        """Test HTML content detection."""
        client = HTTPClient()
        
        # Test with content types
        assert client.is_likely_html_content("https://example.com", "text/html") is True
        assert client.is_likely_html_content("https://example.com", "application/xhtml+xml") is True
        assert client.is_likely_html_content("https://example.com", "application/pdf") is False
        
        # Test with URL extensions
        assert client.is_likely_html_content("https://example.com/page.html") is True
        assert client.is_likely_html_content("https://example.com/doc.pdf") is False
        assert client.is_likely_html_content("https://example.com/image.jpg") is False
        assert client.is_likely_html_content("https://example.com/script.js") is False
        
        # Test ambiguous cases (should default to True)
        assert client.is_likely_html_content("https://example.com/page") is True
        assert client.is_likely_html_content("https://example.com/") is True
    
    @pytest.mark.asyncio
    async def test_rate_limiting(self):
        """Test that rate limiting is applied."""
        with patch('src.ellis_scraper.http_client.settings') as mock_settings:
            mock_settings.request_delay_seconds = 0.1
            
            with patch('asyncio.sleep') as mock_sleep:
                with patch('httpx.AsyncClient') as mock_client_class:
                    mock_response = MagicMock()
                    mock_response.status_code = 200
                    mock_response.text = "content"
                    
                    mock_client = AsyncMock()
                    mock_client.get = AsyncMock(return_value=mock_response)
                    mock_client_class.return_value = mock_client
                    
                    client = HTTPClient()
                    await client.start()
                    
                    await client.fetch_url("https://example.com")
                    
                    # Verify rate limiting was applied
                    mock_sleep.assert_called_with(0.1)
                    
                    await client.close()


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    @pytest.mark.asyncio
    async def test_fetch_single_url(self):
        """Test single URL fetch convenience function."""
        with patch('src.ellis_scraper.http_client.HTTPClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.fetch_url = AsyncMock(return_value="<html>Test</html>")
            mock_client_class.return_value = mock_client
            
            result = await fetch_single_url("https://example.com")
            
            assert result == "<html>Test</html>"
            mock_client.fetch_url.assert_called_once_with("https://example.com")
    
    @pytest.mark.asyncio
    async def test_check_url_accessibility(self):
        """Test URL accessibility check."""
        with patch('src.ellis_scraper.http_client.HTTPClient') as mock_client_class:
            mock_client = AsyncMock()
            
            # Test accessible URL
            mock_client.head_request = AsyncMock(return_value={'status_code': 200})
            mock_client_class.return_value = mock_client
            
            result = await check_url_accessibility("https://example.com")
            assert result is True
            
            # Test inaccessible URL
            mock_client.head_request = AsyncMock(return_value={'status_code': 404})
            result = await check_url_accessibility("https://notfound.com")
            assert result is False
            
            # Test failed request
            mock_client.head_request = AsyncMock(return_value=None)
            result = await check_url_accessibility("https://failed.com")
            assert result is False


class TestHTTPClientIntegration:
    """Integration tests for HTTPClient."""
    
    @pytest.mark.asyncio
    async def test_session_lifecycle(self):
        """Test proper session lifecycle management."""
        client = HTTPClient()
        
        # Initially no session
        assert client.session is None
        
        # Start creates session
        await client.start()
        assert client.session is not None
        
        # Close removes session
        await client.close()
        assert client.session is None
    
    @pytest.mark.asyncio
    async def test_auto_start_on_fetch(self):
        """Test that session auto-starts when needed."""
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.text = "content"
            
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_client_class.return_value = mock_client
            
            client = HTTPClient()
            
            # Session should auto-start
            content = await client.fetch_url("https://example.com")
            
            assert content == "content"
            assert client.session is not None
            
            await client.close()