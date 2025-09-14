"""Browser automation using Playwright."""

import asyncio
import logging
from typing import Optional
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError as PlaywrightTimeoutError

from .config import settings

logger = logging.getLogger(__name__)


class BrowserManager:
    """Manages Playwright browser instances for web scraping."""
    
    def __init__(self):
        """Initialize the browser manager."""
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        
    async def __aenter__(self) -> 'BrowserManager':
        """Async context manager entry."""
        await self.start()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
        
    async def start(self) -> None:
        """Start the browser instance."""
        try:
            logger.info("Starting Playwright browser...")
            self.playwright = await async_playwright().start()
            
            # Launch Chromium in headless mode
            self.browser = await self.playwright.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-gpu',
                    '--disable-web-security',
                    '--disable-features=VizDisplayCompositor'
                ]
            )
            
            # Create browser context with proper settings
            self.context = await self.browser.new_context(
                user_agent=settings.user_agent,
                viewport={'width': 1920, 'height': 1080},
                ignore_https_errors=True,
                java_script_enabled=True
            )
            
            # Set default timeout
            self.context.set_default_timeout(settings.timeout_seconds * 1000)
            
            logger.info("Browser started successfully")
            
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            await self.close()
            raise
    
    async def close(self) -> None:
        """Close the browser and cleanup resources."""
        try:
            if self.context:
                await self.context.close()
                self.context = None
                
            if self.browser:
                await self.browser.close()
                self.browser = None
                
            if self.playwright:
                await self.playwright.stop()
                self.playwright = None
                
            logger.info("Browser closed successfully")
            
        except Exception as e:
            logger.warning(f"Error closing browser: {e}")
    
    async def render_page(self, url: str, wait_for_network_idle: bool = True, scroll_to_bottom: bool = False) -> str:
        """Render a page and return its HTML content.
        
        Args:
            url: URL to render
            wait_for_network_idle: Whether to wait for network idle
            scroll_to_bottom: Whether to scroll to bottom for lazy loading
            
        Returns:
            HTML content of the rendered page
            
        Raises:
            Exception: If page rendering fails
        """
        if not self.context:
            raise RuntimeError("Browser not started. Use async context manager or call start() first.")
        
        page: Optional[Page] = None
        try:
            logger.info(f"Rendering page: {url}")
            
            # Create new page
            page = await self.context.new_page()
            
            # Navigate to URL
            response = await page.goto(
                url,
                wait_until='domcontentloaded',
                timeout=settings.timeout_seconds * 1000
            )
            
            if response and response.status >= 400:
                logger.warning(f"HTTP {response.status} for {url}")
            
            # Wait for network idle if requested
            if wait_for_network_idle:
                try:
                    await page.wait_for_load_state('networkidle', timeout=10000)  # 10 second timeout
                except PlaywrightTimeoutError:
                    logger.warning(f"Network idle timeout for {url}, continuing anyway")
            
            # Scroll to bottom if requested (for lazy loading)
            if scroll_to_bottom:
                await self._scroll_to_bottom(page)
            
            # Get HTML content
            html_content = await page.content()
            
            logger.info(f"Successfully rendered {url} ({len(html_content)} chars)")
            return html_content
            
        except PlaywrightTimeoutError as e:
            logger.error(f"Timeout rendering {url}: {e}")
            raise Exception(f"Timeout rendering page: {url}")
            
        except Exception as e:
            logger.error(f"Error rendering {url}: {e}")
            raise Exception(f"Failed to render page: {url} - {str(e)}")
            
        finally:
            if page:
                try:
                    await page.close()
                except Exception as e:
                    logger.warning(f"Error closing page: {e}")
    
    async def _scroll_to_bottom(self, page: Page) -> None:
        """Scroll to bottom of page to trigger lazy loading.
        
        Args:
            page: Playwright page instance
        """
        try:
            logger.debug("Scrolling to bottom for lazy loading...")
            
            # Get initial height
            previous_height = await page.evaluate("document.body.scrollHeight")
            
            # Scroll down in steps
            for _ in range(10):  # Maximum 10 scroll attempts
                # Scroll to bottom
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                
                # Wait a bit for content to load
                await asyncio.sleep(1)
                
                # Check if new content loaded
                new_height = await page.evaluate("document.body.scrollHeight")
                if new_height == previous_height:
                    break  # No new content loaded
                    
                previous_height = new_height
            
            # Scroll back to top
            await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(0.5)
            
            logger.debug("Finished scrolling")
            
        except Exception as e:
            logger.warning(f"Error during scrolling: {e}")
    
    async def get_page_screenshot(self, url: str, path: str) -> bool:
        """Take a screenshot of a page (useful for debugging).
        
        Args:
            url: URL to screenshot
            path: Path to save screenshot
            
        Returns:
            True if successful, False otherwise
        """
        if not self.context:
            raise RuntimeError("Browser not started")
        
        page: Optional[Page] = None
        try:
            page = await self.context.new_page()
            await page.goto(url, wait_until='domcontentloaded')
            await page.screenshot(path=path, full_page=True)
            logger.info(f"Screenshot saved: {path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to take screenshot of {url}: {e}")
            return False
            
        finally:
            if page:
                await page.close()


# Convenience function for simple page rendering
async def render_single_page(url: str, scroll_to_bottom: bool = False) -> Optional[str]:
    """Render a single page without managing browser lifecycle.
    
    Args:
        url: URL to render
        scroll_to_bottom: Whether to scroll for lazy loading
        
    Returns:
        HTML content or None if failed
    """
    try:
        async with BrowserManager() as browser:
            return await browser.render_page(url, scroll_to_bottom=scroll_to_bottom)
    except Exception as e:
        logger.error(f"Failed to render single page {url}: {e}")
        return None