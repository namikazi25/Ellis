"""Tests for search providers."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx

from src.ellis_scraper.search import (
    SearchClient, BraveSearchClient, NullSearchClient, 
    SearchProviderFactory, search_for_person
)


class TestBraveSearchClient:
    """Test cases for BraveSearchClient."""
    
    def create_mock_brave_response(self) -> dict:
        """Create mock Brave Search API response."""
        return {
            "web": {
                "results": [
                    {
                        "url": "https://mit.edu/people/john-doe",
                        "title": "John Doe - MIT CSAIL",
                        "description": "Professor John Doe researches machine learning and AI at MIT."
                    },
                    {
                        "url": "https://scholar.google.com/citations?user=johndoe",
                        "title": "John Doe - Google Scholar",
                        "description": "John Doe's research publications and citations."
                    },
                    {
                        "url": "https://linkedin.com/in/johndoe",
                        "title": "John Doe - LinkedIn",
                        "description": "Professional profile of John Doe."
                    },
                    {
                        "url": "https://johndoe.com/research",
                        "title": "John Doe Research Lab",
                        "description": "Personal research website of John Doe."
                    }
                ]
            }
        }
    
    def test_is_available_with_api_key(self):
        """Test availability check with API key."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = "test-api-key"
            
            client = BraveSearchClient()
            assert client.is_available() is True
    
    def test_is_available_without_api_key(self):
        """Test availability check without API key."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = None
            
            client = BraveSearchClient()
            assert client.is_available() is False
    
    def test_is_available_empty_api_key(self):
        """Test availability check with empty API key."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = "   "
            
            client = BraveSearchClient()
            assert client.is_available() is False
    
    @pytest.mark.asyncio
    async def test_search_person_success(self):
        """Test successful person search."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = "test-key"
            mock_settings.timeout_seconds = 30
            mock_settings.user_agent = "test-agent"
            
            # Mock HTTP response
            mock_response = MagicMock()
            mock_response.json.return_value = self.create_mock_brave_response()
            mock_response.raise_for_status.return_value = None
            
            with patch('httpx.AsyncClient') as mock_client_class:
                mock_client = AsyncMock()
                mock_client.get = AsyncMock(return_value=mock_response)
                mock_client_class.return_value = mock_client
                
                client = BraveSearchClient()
                async with client:
                    results = await client.search_person("John Doe", count=5)
                
                # Verify results are ranked properly
                assert len(results) <= 5
                assert any("mit.edu" in url for url in results)  # Academic sites should be prioritized
                
                # Verify API was called correctly
                mock_client.get.assert_called_once()
                call_args = mock_client.get.call_args
                assert "John Doe" in call_args[1]['params']['q']
    
    @pytest.mark.asyncio
    async def test_search_person_no_api_key(self):
        """Test search when no API key is available."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = None
            
            client = BraveSearchClient()
            results = await client.search_person("John Doe")
            
            assert results == []
    
    @pytest.mark.asyncio
    async def test_search_person_api_error(self):
        """Test search when API returns error."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = "test-key"
            mock_settings.timeout_seconds = 30
            mock_settings.user_agent = "test-agent"
            
            with patch('httpx.AsyncClient') as mock_client_class:
                mock_client = AsyncMock()
                mock_client.get = AsyncMock(side_effect=httpx.HTTPStatusError(
                    "API Error", request=MagicMock(), response=MagicMock()
                ))
                mock_client_class.return_value = mock_client
                
                client = BraveSearchClient()
                async with client:
                    results = await client.search_person("John Doe")
                
                assert results == []
    
    def test_is_relevant_result_academic_domains(self):
        """Test relevance filtering for academic domains."""
        client = BraveSearchClient()
        
        # Academic domains should be relevant
        assert client._is_relevant_result(
            "https://mit.edu/people/john-doe",
            "John Doe - MIT",
            "Professor at MIT",
            "John Doe"
        ) is True
        
        assert client._is_relevant_result(
            "https://stanford.edu/faculty/jane-smith",
            "Jane Smith - Stanford",
            "Research at Stanford",
            "Jane Smith"
        ) is True
    
    def test_is_relevant_result_skip_social_media(self):
        """Test that social media results are filtered out."""
        client = BraveSearchClient()
        
        # Social media should be filtered out
        assert client._is_relevant_result(
            "https://facebook.com/john.doe",
            "John Doe - Facebook",
            "Facebook profile",
            "John Doe"
        ) is False
        
        assert client._is_relevant_result(
            "https://twitter.com/johndoe",
            "John Doe - Twitter",
            "Twitter profile",
            "John Doe"
        ) is False
    
    def test_is_relevant_result_name_matching(self):
        """Test name matching in titles and descriptions."""
        client = BraveSearchClient()
        
        # Should match when name appears in title/description
        assert client._is_relevant_result(
            "https://example.com/profile",
            "Dr. John Doe Research",
            "John Doe is a researcher",
            "John Doe"
        ) is True
        
        # Should not match when name doesn't appear
        assert client._is_relevant_result(
            "https://example.com/profile",
            "Random Person",
            "Some other researcher",
            "John Doe"
        ) is False
    
    def test_rank_search_results(self):
        """Test search result ranking."""
        client = BraveSearchClient()
        
        urls = [
            "https://johndoe.com/personal",  # Personal site
            "https://mit.edu/people/john-doe",  # Academic institution
            "https://scholar.google.com/citations?user=johndoe",  # Academic profile
            "https://example.com/very-long-url-that-should-get-penalty" + "x" * 100,  # Long URL
        ]
        
        ranked = client._rank_search_results(urls, "John Doe")
        
        # Academic institution should be first
        assert "mit.edu" in ranked[0]
        # Long URL should be penalized
        assert ranked[-1].startswith("https://example.com/very-long")
    
    def test_rank_search_results_removes_duplicates(self):
        """Test that ranking removes duplicate URLs."""
        client = BraveSearchClient()
        
        urls = [
            "https://mit.edu/people/john-doe",
            "https://stanford.edu/faculty/jane",
            "https://mit.edu/people/john-doe",  # Duplicate
        ]
        
        ranked = client._rank_search_results(urls, "John Doe")
        
        assert len(ranked) == 2
        assert ranked.count("https://mit.edu/people/john-doe") == 1


class TestNullSearchClient:
    """Test cases for NullSearchClient."""
    
    def test_is_available(self):
        """Test that null client is never available."""
        client = NullSearchClient()
        assert client.is_available() is False
    
    @pytest.mark.asyncio
    async def test_search_person(self):
        """Test that null client returns empty results."""
        client = NullSearchClient()
        results = await client.search_person("John Doe", count=10)
        
        assert results == []


class TestSearchProviderFactory:
    """Test cases for SearchProviderFactory."""
    
    def test_create_search_client_with_brave_key(self):
        """Test factory creates Brave client when API key is available."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = "test-key"
            
            client = SearchProviderFactory.create_search_client()
            
            assert isinstance(client, BraveSearchClient)
            assert client.is_available() is True
    
    def test_create_search_client_without_keys(self):
        """Test factory creates null client when no API keys available."""
        with patch('src.ellis_scraper.search.settings') as mock_settings:
            mock_settings.brave_api_key = None
            
            client = SearchProviderFactory.create_search_client()
            
            assert isinstance(client, NullSearchClient)
            assert client.is_available() is False


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    @pytest.mark.asyncio
    async def test_search_for_person_with_brave(self):
        """Test convenience function with Brave Search."""
        with patch('src.ellis_scraper.search.SearchProviderFactory') as mock_factory:
            # Setup mock Brave client
            mock_client = AsyncMock(spec=BraveSearchClient)
            mock_client.search_person = AsyncMock(return_value=["https://example.com"])
            mock_factory.create_search_client.return_value = mock_client
            
            results = await search_for_person("John Doe", count=5)
            
            assert results == ["https://example.com"]
            mock_client.search_person.assert_called_once_with("John Doe", 5)
    
    @pytest.mark.asyncio
    async def test_search_for_person_with_null(self):
        """Test convenience function with null client."""
        with patch('src.ellis_scraper.search.SearchProviderFactory') as mock_factory:
            # Setup mock null client
            mock_client = AsyncMock(spec=NullSearchClient)
            mock_client.search_person = AsyncMock(return_value=[])
            mock_factory.create_search_client.return_value = mock_client
            
            results = await search_for_person("John Doe", count=5)
            
            assert results == []
            mock_client.search_person.assert_called_once_with("John Doe", 5)


class TestSearchClientInterface:
    """Test cases for SearchClient abstract interface."""
    
    def test_search_client_is_abstract(self):
        """Test that SearchClient cannot be instantiated directly."""
        with pytest.raises(TypeError):
            SearchClient()
    
    def test_concrete_implementations_follow_interface(self):
        """Test that concrete implementations follow the interface."""
        # BraveSearchClient should implement all abstract methods
        brave_client = BraveSearchClient()
        assert hasattr(brave_client, 'search_person')
        assert hasattr(brave_client, 'is_available')
        
        # NullSearchClient should implement all abstract methods
        null_client = NullSearchClient()
        assert hasattr(null_client, 'search_person')
        assert hasattr(null_client, 'is_available')