"""Web crawler for ELLIS members directory."""

import asyncio
import logging
from typing import List, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from .browser import BrowserManager
from .models import Member
from .config import settings

logger = logging.getLogger(__name__)


class ELLISCrawler:
    """Crawler for ELLIS members directory."""
    
    def __init__(self):
        """Initialize the crawler."""
        self.browser_manager: Optional[BrowserManager] = None
    
    async def scrape_members_list(self, max_members: Optional[int] = None) -> List[Member]:
        """Scrape the ELLIS members directory.
        
        Args:
            max_members: Maximum number of members to scrape (None for all)
            
        Returns:
            List of Member objects
        """
        logger.info(f"Starting ELLIS members scraping from {settings.members_url}")
        
        async with BrowserManager() as browser:
            self.browser_manager = browser
            
            try:
                # Render the members page with scrolling for lazy loading
                html_content = await browser.render_page(
                    settings.members_url,
                    wait_for_network_idle=True,
                    scroll_to_bottom=True
                )
                
                if not html_content:
                    raise Exception("Failed to load ELLIS members page")
                
                # Parse the HTML content
                members = self._parse_members_html(html_content)
                
                # Apply max_members limit if specified
                if max_members and max_members > 0:
                    members = members[:max_members]
                    logger.info(f"Limited results to {max_members} members")
                
                logger.info(f"Successfully scraped {len(members)} members")
                return members
                
            except Exception as e:
                logger.error(f"Failed to scrape ELLIS members: {e}")
                raise
            
            finally:
                self.browser_manager = None
    
    def _parse_members_html(self, html_content: str) -> List[Member]:
        """Parse HTML content to extract member information.
        
        Args:
            html_content: HTML content from ELLIS members page
            
        Returns:
            List of Member objects
        """
        soup = BeautifulSoup(html_content, 'html.parser')
        members = []
        
        # Try multiple selector strategies for robustness
        member_selectors = [
            'article',  # Primary selector
            '.member',  # Class-based selector
            '.card',    # Card-based layout
            '.grid-item',  # Grid layout
            '[data-member]',  # Data attribute
            '.person',  # Person class
            '.profile'  # Profile class
        ]
        
        member_elements = []
        
        # Try each selector until we find member elements
        for selector in member_selectors:
            elements = soup.select(selector)
            if elements and len(elements) > 5:  # Reasonable number of members
                logger.info(f"Found {len(elements)} member elements using selector: {selector}")
                member_elements = elements
                break
        
        # If no specific selectors work, try finding containers with multiple links
        if not member_elements:
            logger.warning("No member elements found with standard selectors, trying fallback approach")
            member_elements = self._find_member_containers_fallback(soup)
        
        if not member_elements:
            raise Exception("Could not find any member elements on the page")
        
        # Parse each member element
        for element in member_elements:
            try:
                member = self._parse_member_element(element)
                if member:
                    members.append(member)
            except Exception as e:
                logger.warning(f"Failed to parse member element: {e}")
                continue
        
        if not members:
            raise Exception("No valid members could be parsed from the page")
        
        logger.info(f"Successfully parsed {len(members)} members")
        return members
    
    def _find_member_containers_fallback(self, soup: BeautifulSoup) -> List:
        """Fallback method to find member containers.
        
        Args:
            soup: BeautifulSoup object
            
        Returns:
            List of potential member elements
        """
        # Look for containers that have both name-like text and links
        potential_containers = []
        
        # Try divs that contain links and text
        divs = soup.find_all('div')
        for div in divs:
            links = div.find_all('a', href=True)
            text = div.get_text().strip()
            
            # Heuristic: likely a member if it has a link and reasonable text
            if links and text and len(text) > 5 and len(text) < 200:
                # Check if text looks like a name (contains letters and possibly spaces)
                if any(c.isalpha() for c in text) and not text.lower().startswith('http'):
                    potential_containers.append(div)
        
        # Remove duplicates and nested elements
        filtered_containers = []
        for container in potential_containers:
            # Check if this container is not nested inside another container
            is_nested = any(
                other != container and other in container.parents 
                for other in potential_containers
            )
            if not is_nested:
                filtered_containers.append(container)
        
        logger.info(f"Fallback method found {len(filtered_containers)} potential member containers")
        return filtered_containers[:50]  # Limit to reasonable number
    
    def _parse_member_element(self, element) -> Optional[Member]:
        """Parse a single member element.
        
        Args:
            element: BeautifulSoup element containing member info
            
        Returns:
            Member object or None if parsing failed
        """
        try:
            # Extract name - try multiple strategies
            name = self._extract_member_name(element)
            if not name:
                return None
            
            # Extract profile link
            profile_link = self._extract_profile_link(element)
            
            # Extract affiliation hint
            affiliation_hint = self._extract_affiliation_hint(element)
            
            # Create Member object
            member = Member(
                name=name,
                ellis_profile=profile_link,
                ellis_aff_hint=affiliation_hint
            )
            
            logger.debug(f"Parsed member: {name}")
            return member
            
        except Exception as e:
            logger.warning(f"Error parsing member element: {e}")
            return None
    
    def _extract_member_name(self, element) -> Optional[str]:
        """Extract member name from element.
        
        Args:
            element: BeautifulSoup element
            
        Returns:
            Member name or None
        """
        # Try heading tags first
        for tag in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
            heading = element.find(tag)
            if heading:
                name = heading.get_text().strip()
                if name and len(name) > 2:
                    return self._clean_name(name)
        
        # Try elements with name-related classes
        name_selectors = [
            '.name', '.title', '.member-name', '.person-name',
            '[data-name]', '.profile-name', '.card-title'
        ]
        
        for selector in name_selectors:
            element_with_name = element.select_one(selector)
            if element_with_name:
                name = element_with_name.get_text().strip()
                if name and len(name) > 2:
                    return self._clean_name(name)
        
        # Try strong or bold text
        for tag in ['strong', 'b']:
            bold_element = element.find(tag)
            if bold_element:
                name = bold_element.get_text().strip()
                if name and len(name) > 2 and len(name) < 100:
                    return self._clean_name(name)
        
        # Try first link text as fallback
        link = element.find('a', href=True)
        if link:
            name = link.get_text().strip()
            if name and len(name) > 2 and len(name) < 100:
                # Check if it looks like a name (not a URL or common link text)
                if not any(word in name.lower() for word in ['http', 'www', 'click', 'more', 'read']):
                    return self._clean_name(name)
        
        return None
    
    def _extract_profile_link(self, element) -> Optional[str]:
        """Extract profile link from element.
        
        Args:
            element: BeautifulSoup element
            
        Returns:
            Profile URL or None
        """
        # Look for links that might be profile links
        links = element.find_all('a', href=True)
        
        for link in links:
            href = link.get('href')
            if not href:
                continue
            
            # Convert relative URLs to absolute
            if href.startswith('/'):
                base_url = f"{urlparse(settings.members_url).scheme}://{urlparse(settings.members_url).netloc}"
                href = urljoin(base_url, href)
            elif not href.startswith('http'):
                href = urljoin(settings.members_url, href)
            
            # Check if this looks like a profile link
            if self._is_profile_link(href, link.get_text().strip()):
                return href
        
        return None
    
    def _extract_affiliation_hint(self, element) -> Optional[str]:
        """Extract affiliation hint from element.
        
        Args:
            element: BeautifulSoup element
            
        Returns:
            Affiliation hint or None
        """
        # Try elements with affiliation-related classes
        affiliation_selectors = [
            '.affiliation', '.institution', '.university', '.organization',
            '.subtitle', '.description', '.member-info'
        ]
        
        for selector in affiliation_selectors:
            aff_element = element.select_one(selector)
            if aff_element:
                text = aff_element.get_text().strip()
                if text and len(text) > 2:
                    return text
        
        # Try to find text that looks like an affiliation
        all_text = element.get_text()
        lines = [line.strip() for line in all_text.split('\n') if line.strip()]
        
        for line in lines[1:4]:  # Skip first line (likely name), check next few
            if self._looks_like_affiliation(line):
                return line
        
        return None
    
    def _clean_name(self, name: str) -> str:
        """Clean and normalize member name.
        
        Args:
            name: Raw name string
            
        Returns:
            Cleaned name
        """
        # Remove extra whitespace
        name = ' '.join(name.split())
        
        # Remove common prefixes/suffixes
        prefixes_to_remove = ['Dr.', 'Prof.', 'Professor', 'Mr.', 'Ms.', 'Mrs.']
        for prefix in prefixes_to_remove:
            if name.startswith(prefix + ' '):
                name = name[len(prefix):].strip()
        
        return name
    
    def _is_profile_link(self, href: str, link_text: str) -> bool:
        """Check if a link is likely a profile link.
        
        Args:
            href: URL
            link_text: Link text
            
        Returns:
            True if likely a profile link
        """
        # Check URL patterns
        profile_patterns = [
            '/members/', '/people/', '/person/', '/profile/', '/researcher/',
            '/faculty/', '/staff/', '/team/'
        ]
        
        if any(pattern in href.lower() for pattern in profile_patterns):
            return True
        
        # Check if link text looks like a name
        if link_text and len(link_text) > 2 and len(link_text) < 100:
            # Simple heuristic: contains letters and spaces, not common link words
            if (any(c.isalpha() for c in link_text) and 
                not any(word in link_text.lower() for word in ['http', 'www', 'click', 'more', 'read', 'view'])):
                return True
        
        return False
    
    def _looks_like_affiliation(self, text: str) -> bool:
        """Check if text looks like an affiliation.
        
        Args:
            text: Text to check
            
        Returns:
            True if looks like affiliation
        """
        if not text or len(text) < 3:
            return False
        
        # Check for university/institution keywords
        institution_keywords = [
            'university', 'institut', 'college', 'school', 'laboratory',
            'center', 'centre', 'department', 'faculty', 'lab'
        ]
        
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in institution_keywords)


# Convenience function for simple scraping
async def scrape_ellis_members(max_members: Optional[int] = None) -> List[Member]:
    """Scrape ELLIS members directory.
    
    Args:
        max_members: Maximum number of members to scrape
        
    Returns:
        List of Member objects
    """
    crawler = ELLISCrawler()
    return await crawler.scrape_members_list(max_members)


# Rate limiting decorator
async def with_rate_limit(func, *args, **kwargs):
    """Execute function with rate limiting.
    
    Args:
        func: Async function to execute
        *args: Function arguments
        **kwargs: Function keyword arguments
        
    Returns:
        Function result
    """
    try:
        result = await func(*args, **kwargs)
        # Apply delay after successful execution
        if settings.request_delay_seconds > 0:
            logger.debug(f"Rate limiting: waiting {settings.request_delay_seconds}s")
            await asyncio.sleep(settings.request_delay_seconds)
        return result
    except Exception as e:
        # Still apply delay even on error to be polite
        if settings.request_delay_seconds > 0:
            await asyncio.sleep(settings.request_delay_seconds)
        raise