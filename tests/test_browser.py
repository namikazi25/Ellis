"""Tests for browser automation."""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from src.ellis_scraper.browser import BrowserManager, render_single_page


class TestBrowserManager:
    """Test cases for BrowserManager."""
    
    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test browser manager as async context manager."""
        with patch('src.ellis_scraper.browser.async_playwright') as mock_playwright:
            # Setup mocks
            mock_pw_instance = AsyncMock()
            mock_playwright.return_value.start = AsyncMock(return_value=mock_pw_instance)
            
            mock_browser = AsyncMock()
            mock_pw_instance.chromium.launch = AsyncMock(return_value=mock_browser)
            
            mock_context = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            
            # Test context manager
            async with BrowserManager() as browser_manager:
                assert browser_manager.browser == mock_browser
                assert browser_manager.context == mock_context
            
            # Verify cleanup was called
            mock_context.close.assert_called_once()
            mock_browser.close.assert_called_once()
            mock_pw_instance.stop.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_render_page_success(self):
        """Test successful page rendering."""
        with patch('src.ellis_scraper.browser.async_playwright') as mock_playwright:
            # Setup mocks
            mock_pw_instance = AsyncMock()
            mock_playwright.return_value.start = AsyncMock(return_value=mock_pw_instance)
            
            mock_browser = AsyncMock()
            mock_pw_instance.chromium.launch = AsyncMock(return_value=mock_browser)
            
            mock_context = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            
            mock_page = AsyncMock()
            mock_context.new_page = AsyncMock(return_value=mock_page)
            
            # Mock successful response
            mock_response = MagicMock()
            mock_response.status = 200
            mock_page.goto = AsyncMock(return_value=mock_response)
            mock_page.wait_for_load_state = AsyncMock()
            mock_page.content = AsyncMock(return_value="<html><body>Test</body></html>")
            
            # Test page rendering
            browser_manager = BrowserManager()
            await browser_manager.start()
            
            html = await browser_manager.render_page("https://example.com")
            
            assert html == "<html><body>Test</body></html>"
            mock_page.goto.assert_called_once()
            mock_page.content.assert_called_once()
            
            await browser_manager.close()
    
    @pytest.mark.asyncio
    async def test_render_page_with_scrolling(self):
        """Test page rendering with scrolling."""
        with patch('src.ellis_scraper.browser.async_playwright') as mock_playwright:
            # Setup mocks
            mock_pw_instance = AsyncMock()
            mock_playwright.return_value.start = AsyncMock(return_value=mock_pw_instance)
            
            mock_browser = AsyncMock()
            mock_pw_instance.chromium.launch = AsyncMock(return_value=mock_browser)
            
            mock_context = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            
            mock_page = AsyncMock()
            mock_context.new_page = AsyncMock(return_value=mock_page)
            
            # Mock page interactions
            mock_response = MagicMock()
            mock_response.status = 200
            mock_page.goto = AsyncMock(return_value=mock_response)
            mock_page.wait_for_load_state = AsyncMock()
            mock_page.content = AsyncMock(return_value="<html><body>Test with scroll</body></html>")
            mock_page.evaluate = AsyncMock(side_effect=[1000, 1000, 1200, 1200])  # Heights for scrolling
            
            # Test page rendering with scrolling
            browser_manager = BrowserManager()
            await browser_manager.start()
            
            html = await browser_manager.render_page("https://example.com", scroll_to_bottom=True)
            
            assert html == "<html><body>Test with scroll</body></html>"
            assert mock_page.evaluate.call_count >= 2  # Should call evaluate for scrolling
            
            await browser_manager.close()
    
    @pytest.mark.asyncio
    async def test_render_page_timeout(self):
        """Test page rendering timeout handling."""
        with patch('src.ellis_scraper.browser.async_playwright') as mock_playwright:
            # Setup mocks
            mock_pw_instance = AsyncMock()
            mock_playwright.return_value.start = AsyncMock(return_value=mock_pw_instance)
            
            mock_browser = AsyncMock()
            mock_pw_instance.chromium.launch = AsyncMock(return_value=mock_browser)
            
            mock_context = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            
            mock_page = AsyncMock()
            mock_context.new_page = AsyncMock(return_value=mock_page)
            
            # Mock timeout error
            from playwright.async_api import TimeoutError as PlaywrightTimeoutError
            mock_page.goto = AsyncMock(side_effect=PlaywrightTimeoutError("Timeout"))
            
            # Test timeout handling
            browser_manager = BrowserManager()
            await browser_manager.start()
            
            with pytest.raises(Exception, match="Timeout rendering page"):
                await browser_manager.render_page("https://example.com")
            
            await browser_manager.close()
    
    @pytest.mark.asyncio
    async def test_render_page_without_start(self):
        """Test that rendering fails if browser not started."""
        browser_manager = BrowserManager()
        
        with pytest.raises(RuntimeError, match="Browser not started"):
            await browser_manager.render_page("https://example.com")
    
    @pytest.mark.asyncio
    async def test_screenshot_functionality(self):
        """Test screenshot functionality."""
        with patch('src.ellis_scraper.browser.async_playwright') as mock_playwright:
            # Setup mocks
            mock_pw_instance = AsyncMock()
            mock_playwright.return_value.start = AsyncMock(return_value=mock_pw_instance)
            
            mock_browser = AsyncMock()
            mock_pw_instance.chromium.launch = AsyncMock(return_value=mock_browser)
            
            mock_context = AsyncMock()
            mock_browser.new_context = AsyncMock(return_value=mock_context)
            
            mock_page = AsyncMock()
            mock_context.new_page = AsyncMock(return_value=mock_page)
            mock_page.goto = AsyncMock()
            mock_page.screenshot = AsyncMock()
            
            # Test screenshot
            browser_manager = BrowserManager()
            await browser_manager.start()
            
            result = await browser_manager.get_page_screenshot("https://example.com", "test.png")
            
            assert result is True
            mock_page.screenshot.assert_called_once_with(path="test.png", full_page=True)
            
            await browser_manager.close()


class TestRenderSinglePage:
    """Test cases for render_single_page convenience function."""
    
    @pytest.mark.asyncio
    async def test_render_single_page_success(self):
        """Test successful single page rendering."""
        with patch('src.ellis_scraper.browser.BrowserManager') as mock_browser_class:
            # Setup mock
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(return_value="<html>Test</html>")
            mock_browser_class.return_value = mock_browser
            
            # Test function
            result = await render_single_page("https://example.com")
            
            assert result == "<html>Test</html>"
            mock_browser.render_page.assert_called_once_with("https://example.com", scroll_to_bottom=False)
    
    @pytest.mark.asyncio
    async def test_render_single_page_with_scroll(self):
        """Test single page rendering with scrolling."""
        with patch('src.ellis_scraper.browser.BrowserManager') as mock_browser_class:
            # Setup mock
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(return_value="<html>Test</html>")
            mock_browser_class.return_value = mock_browser
            
            # Test function with scrolling
            result = await render_single_page("https://example.com", scroll_to_bottom=True)
            
            assert result == "<html>Test</html>"
            mock_browser.render_page.assert_called_once_with("https://example.com", scroll_to_bottom=True)
    
    @pytest.mark.asyncio
    async def test_render_single_page_failure(self):
        """Test single page rendering failure."""
        with patch('src.ellis_scraper.browser.BrowserManager') as mock_browser_class:
            # Setup mock to raise exception
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(side_effect=Exception("Network error"))
            mock_browser_class.return_value = mock_browser
            
            # Test function
            result = await render_single_page("https://example.com")
            
            assert result is None