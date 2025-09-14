"""Search provider implementations."""

import logging
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings

logger = logging.getLogger(__name__)


class SearchClient(ABC):
    """Abstract base class for search providers."""
    
    @abstractmethod
    async def search_person(self, name: str, count: int = 8) -> List[str]:
        """Search for a person and return relevant URLs.
        
        Args:
            name: Person's name to search for
            count: Maximum number of results to return
            
        Returns:
            List of URLs
        """
        pass
    
    @abstractmethod
    def is_available(self) -> bool:
        """Check if the search provider is available/configured.
        
        Returns:
            True if available, False otherwise
        """
        pass


class BraveSearchClient(SearchClient):
    """Brave Search API client implementation."""
    
    def __init__(self):
        """Initialize Brave Search client."""
        self.api_key = settings.brave_api_key
        self.base_url = "https://api.search.brave.com/res/v1/web/search"
        self.session: Optional[httpx.AsyncClient] = None
    
    def is_available(self) -> bool:
        """Check if Brave Search is available."""
        return self.api_key is not None and len(self.api_key.strip()) > 0
    
    async def __aenter__(self):
        """Async context manager entry."""
        self.session = httpx.AsyncClient(
            timeout=settings.timeout_seconds,
            headers={
                'X-Subscription-Token': self.api_key,
                'Accept': 'application/json',
                'User-Agent': settings.user_agent
            }
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.aclose()
            self.session = None
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def search_person(self, name: str, count: int = 8) -> List[str]:
        """Search for a person using Brave Search API.
        
        Args:
            name: Person's name to search for
            count: Maximum number of results to return
            
        Returns:
            List of URLs ranked by relevance
        """
        if not self.is_available():
            logger.warning("Brave Search API key not available")
            return []
        
        # Construct search query
        query = f'"{name}" AI researcher university lab profile'
        
        params = {
            'q': query,
            'count': min(count * 2, 20),  # Get more results for better filtering
            'search_lang': 'en',
            'country': 'US',
            'safesearch': 'moderate',
            'freshness': 'py'  # Past year for more recent results
        }
        
        try:
            if not self.session:
                async with self:
                    return await self._perform_search(params, name, count)
            else:
                return await self._perform_search(params, name, count)
                
        except Exception as e:
            logger.error(f"Brave Search API error for '{name}': {e}")
            return []
    
    async def _perform_search(self, params: Dict[str, Any], name: str, count: int) -> List[str]:
        """Perform the actual search request.
        
        Args:
            params: Search parameters
            name: Person's name
            count: Maximum results to return
            
        Returns:
            List of URLs
        """
        logger.info(f"Searching Brave for: {name}")
        
        response = await self.session.get(self.base_url, params=params)
        response.raise_for_status()
        
        data = response.json()
        
        # Extract URLs from search results
        urls = []
        web_results = data.get('web', {}).get('results', [])
        
        for result in web_results:
            url = result.get('url')
            title = result.get('title', '')
            description = result.get('description', '')
            
            if url and self._is_relevant_result(url, title, description, name):
                urls.append(url)
        
        # Rank and filter results
        ranked_urls = self._rank_search_results(urls, name)
        
        logger.info(f"Brave Search found {len(ranked_urls)} relevant URLs for {name}")
        return ranked_urls[:count]
    
    def _is_relevant_result(self, url: str, title: str, description: str, name: str) -> bool:
        """Check if a search result is relevant for the person.
        
        Args:
            url: Result URL
            title: Result title
            description: Result description
            name: Person's name
            
        Returns:
            True if relevant
        """
        # Skip obviously irrelevant results
        skip_domains = [
            'linkedin.com/pub/',  # Skip LinkedIn public profiles (often incomplete)
            'facebook.com', 'twitter.com', 'instagram.com',  # Skip social media
            'wikipedia.org',  # Skip Wikipedia (usually not personal pages)
            'amazon.com', 'ebay.com',  # Skip shopping sites
            'youtube.com/watch',  # Skip individual videos
        ]
        
        url_lower = url.lower()
        for domain in skip_domains:
            if domain in url_lower:
                return False
        
        # Prefer academic and professional domains
        preferred_patterns = [
            '.edu/', '.ac.uk/', '.ac.', 'university', 'institut', 'college',
            'research', 'lab', 'faculty', 'people', 'staff', 'team',
            'scholar.google', 'researchgate', 'orcid.org', 'dblp.org'
        ]
        
        # Check if URL contains preferred patterns
        has_preferred = any(pattern in url_lower for pattern in preferred_patterns)
        
        # Check if title/description mentions the person
        combined_text = f"{title} {description}".lower()
        name_parts = name.lower().split()
        
        # Simple name matching - at least 2 parts of the name should appear
        name_matches = sum(1 for part in name_parts if len(part) > 2 and part in combined_text)
        has_name_match = name_matches >= min(2, len(name_parts))
        
        return has_preferred or has_name_match
    
    def _rank_search_results(self, urls: List[str], name: str) -> List[str]:
        """Rank search results by relevance.
        
        Args:
            urls: List of URLs to rank
            name: Person's name for context
            
        Returns:
            Ranked list of URLs
        """
        def get_rank_score(url: str) -> int:
            """Calculate ranking score for a URL."""
            score = 0
            url_lower = url.lower()
            
            # High priority: Academic institutions
            if any(pattern in url_lower for pattern in ['.edu/', '.ac.uk/', '.ac.']):
                score += 100
            
            # High priority: Research-related
            if any(pattern in url_lower for pattern in ['research', 'lab', 'institut']):
                score += 80
            
            # Medium priority: University pages
            if 'university' in url_lower or 'college' in url_lower:
                score += 60
            
            # Medium priority: Faculty/people pages
            if any(pattern in url_lower for pattern in ['faculty', 'people', 'staff', 'team']):
                score += 50
            
            # Medium priority: Academic profiles
            if any(pattern in url_lower for pattern in ['scholar.google', 'researchgate', 'orcid']):
                score += 40
            
            # Lower priority: Personal websites
            if any(pattern in url_lower for pattern in ['personal', 'homepage', '~']):
                score += 30
            
            # Bonus for HTTPS
            if url.startswith('https://'):
                score += 10
            
            # Penalty for very long URLs (often less relevant)
            if len(url) > 100:
                score -= 10
            
            return score
        
        # Sort by score (descending)
        ranked_urls = sorted(urls, key=get_rank_score, reverse=True)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_urls = []
        for url in ranked_urls:
            if url not in seen:
                seen.add(url)
                unique_urls.append(url)
        
        return unique_urls


class NullSearchClient(SearchClient):
    """Null search provider that returns empty results."""
    
    def is_available(self) -> bool:
        """Always returns False since this is a null provider."""
        return False
    
    async def search_person(self, name: str, count: int = 8) -> List[str]:
        """Return empty results.
        
        Args:
            name: Person's name (ignored)
            count: Maximum results (ignored)
            
        Returns:
            Empty list
        """
        logger.info(f"No search provider available for: {name}")
        return []


class SearchProviderFactory:
    """Factory for creating search provider instances."""
    
    @staticmethod
    def create_search_client() -> SearchClient:
        """Create appropriate search client based on configuration.
        
        Returns:
            SearchClient instance
        """
        # Try Brave Search first
        brave_client = BraveSearchClient()
        if brave_client.is_available():
            logger.info("Using Brave Search provider")
            return brave_client
        
        # Fallback to null provider
        logger.info("No search API keys configured, using null provider")
        return NullSearchClient()


# Convenience function for searching
async def search_for_person(name: str, count: int = 8) -> List[str]:
    """Search for a person using the best available provider.
    
    Args:
        name: Person's name to search for
        count: Maximum number of results
        
    Returns:
        List of URLs
    """
    search_client = SearchProviderFactory.create_search_client()
    
    if isinstance(search_client, BraveSearchClient):
        async with search_client:
            return await search_client.search_person(name, count)
    else:
        return await search_client.search_person(name, count)