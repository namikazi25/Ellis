"""Tests for web crawler."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from bs4 import BeautifulSoup

from src.ellis_scraper.crawler import ELLISCrawler, scrape_ellis_members, with_rate_limit
from src.ellis_scraper.models import Member


class TestELLISCrawler:
    """Test cases for ELLISCrawler."""
    
    def create_mock_html(self) -> str:
        """Create mock HTML for testing."""
        return """
        <html>
        <body>
            <div class="members-grid">
                <article class="member-card">
                    <h3>Dr. John Doe</h3>
                    <p class="affiliation">MIT CSAIL</p>
                    <a href="/members/john-doe">View Profile</a>
                </article>
                <article class="member-card">
                    <h3>Prof. Jane Smith</h3>
                    <p class="affiliation">Stanford University</p>
                    <a href="/members/jane-smith">View Profile</a>
                </article>
                <article class="member-card">
                    <h3>Alice Johnson</h3>
                    <p class="affiliation">Oxford University</p>
                    <a href="/members/alice-johnson">View Profile</a>
                </article>
            </div>
        </body>
        </html>
        """
    
    @pytest.mark.asyncio
    async def test_scrape_members_list_success(self):
        """Test successful member list scraping."""
        with patch('src.ellis_scraper.crawler.BrowserManager') as mock_browser_class:
            # Setup mock browser
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(return_value=self.create_mock_html())
            mock_browser_class.return_value = mock_browser
            
            # Test scraping
            crawler = ELLISCrawler()
            members = await crawler.scrape_members_list()
            
            # Verify results
            assert len(members) == 3
            assert all(isinstance(member, Member) for member in members)
            
            # Check first member
            assert members[0].name == "John Doe"  # Should remove "Dr." prefix
            assert members[0].ellis_aff_hint == "MIT CSAIL"
            assert "/members/john-doe" in members[0].ellis_profile
            
            # Verify browser was called correctly
            mock_browser.render_page.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_scrape_members_list_with_limit(self):
        """Test member list scraping with max_members limit."""
        with patch('src.ellis_scraper.crawler.BrowserManager') as mock_browser_class:
            # Setup mock browser
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(return_value=self.create_mock_html())
            mock_browser_class.return_value = mock_browser
            
            # Test scraping with limit
            crawler = ELLISCrawler()
            members = await crawler.scrape_members_list(max_members=2)
            
            # Verify limit was applied
            assert len(members) == 2
            assert members[0].name == "John Doe"
            assert members[1].name == "Jane Smith"
    
    @pytest.mark.asyncio
    async def test_scrape_members_list_browser_failure(self):
        """Test handling of browser failure."""
        with patch('src.ellis_scraper.crawler.BrowserManager') as mock_browser_class:
            # Setup mock browser to fail
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(side_effect=Exception("Network error"))
            mock_browser_class.return_value = mock_browser
            
            # Test scraping failure
            crawler = ELLISCrawler()
            with pytest.raises(Exception):
                await crawler.scrape_members_list()
    
    def test_parse_members_html_article_selector(self):
        """Test HTML parsing with article selector."""
        crawler = ELLISCrawler()
        html = self.create_mock_html()
        
        members = crawler._parse_members_html(html)
        
        assert len(members) == 3
        assert members[0].name == "John Doe"
        assert members[1].name == "Jane Smith"
        assert members[2].name == "Alice Johnson"
    
    def test_parse_members_html_fallback_selector(self):
        """Test HTML parsing with fallback selectors."""
        # HTML without article tags
        html = """
        <html>
        <body>
            <div class="card">
                <h2>Dr. Bob Wilson</h2>
                <span class="institution">Cambridge University</span>
                <a href="/profile/bob">Profile</a>
            </div>
            <div class="card">
                <h2>Carol Brown</h2>
                <span class="institution">ETH Zurich</span>
                <a href="/profile/carol">Profile</a>
            </div>
        </body>
        </html>
        """
        
        crawler = ELLISCrawler()
        members = crawler._parse_members_html(html)
        
        assert len(members) == 2
        assert members[0].name == "Bob Wilson"
        assert members[1].name == "Carol Brown"
    
    def test_parse_members_html_no_elements_found(self):
        """Test handling when no member elements are found."""
        html = "<html><body><p>No members here</p></body></html>"
        
        crawler = ELLISCrawler()
        with pytest.raises(Exception, match="Could not find any member elements"):
            crawler._parse_members_html(html)
    
    def test_extract_member_name_heading(self):
        """Test name extraction from heading tags."""
        html = "<div><h3>Dr. Sarah Connor</h3></div>"
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        name = crawler._extract_member_name(element)
        
        assert name == "Sarah Connor"  # Should remove "Dr." prefix
    
    def test_extract_member_name_class_selector(self):
        """Test name extraction using class selectors."""
        html = '<div><span class="name">Michael Jordan</span></div>'
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        name = crawler._extract_member_name(element)
        
        assert name == "Michael Jordan"
    
    def test_extract_member_name_link_fallback(self):
        """Test name extraction from link text as fallback."""
        html = '<div><a href="/profile">Emma Watson</a></div>'
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        name = crawler._extract_member_name(element)
        
        assert name == "Emma Watson"
    
    def test_extract_profile_link_relative_url(self):
        """Test profile link extraction with relative URL."""
        html = '<div><a href="/members/john-doe">John Doe</a></div>'
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        link = crawler._extract_profile_link(element)
        
        assert link is not None
        assert "/members/john-doe" in link
        assert link.startswith("http")  # Should be converted to absolute URL
    
    def test_extract_profile_link_absolute_url(self):
        """Test profile link extraction with absolute URL."""
        html = '<div><a href="https://ellis.eu/members/jane-smith">Jane Smith</a></div>'
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        link = crawler._extract_profile_link(element)
        
        assert link == "https://ellis.eu/members/jane-smith"
    
    def test_extract_affiliation_hint_class_selector(self):
        """Test affiliation extraction using class selectors."""
        html = '<div><span class="affiliation">Harvard University</span></div>'
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        affiliation = crawler._extract_affiliation_hint(element)
        
        assert affiliation == "Harvard University"
    
    def test_extract_affiliation_hint_text_analysis(self):
        """Test affiliation extraction from text analysis."""
        html = """
        <div>
            <h3>John Doe</h3>
            <p>Professor at MIT</p>
            <p>Research interests include AI</p>
        </div>
        """
        element = BeautifulSoup(html, 'html.parser').find('div')
        
        crawler = ELLISCrawler()
        affiliation = crawler._extract_affiliation_hint(element)
        
        assert affiliation == "Professor at MIT"
    
    def test_clean_name_removes_prefixes(self):
        """Test name cleaning removes common prefixes."""
        crawler = ELLISCrawler()
        
        assert crawler._clean_name("Dr. John Doe") == "John Doe"
        assert crawler._clean_name("Prof. Jane Smith") == "Jane Smith"
        assert crawler._clean_name("Professor Alice Johnson") == "Alice Johnson"
        assert crawler._clean_name("Mr. Bob Wilson") == "Bob Wilson"
    
    def test_clean_name_normalizes_whitespace(self):
        """Test name cleaning normalizes whitespace."""
        crawler = ELLISCrawler()
        
        assert crawler._clean_name("  John   Doe  ") == "John Doe"
        assert crawler._clean_name("Jane\n\tSmith") == "Jane Smith"
    
    def test_is_profile_link_url_patterns(self):
        """Test profile link detection using URL patterns."""
        crawler = ELLISCrawler()
        
        assert crawler._is_profile_link("/members/john-doe", "John Doe") is True
        assert crawler._is_profile_link("/people/jane-smith", "Jane Smith") is True
        assert crawler._is_profile_link("/profile/alice", "Alice") is True
        assert crawler._is_profile_link("/news/article", "Read more") is False
    
    def test_is_profile_link_text_analysis(self):
        """Test profile link detection using text analysis."""
        crawler = ELLISCrawler()
        
        assert crawler._is_profile_link("/some/path", "John Doe") is True
        assert crawler._is_profile_link("/some/path", "Click here") is False
        assert crawler._is_profile_link("/some/path", "http://example.com") is False
    
    def test_looks_like_affiliation(self):
        """Test affiliation detection."""
        crawler = ELLISCrawler()
        
        assert crawler._looks_like_affiliation("MIT University") is True
        assert crawler._looks_like_affiliation("Stanford Research Institute") is True
        assert crawler._looks_like_affiliation("Computer Science Department") is True
        assert crawler._looks_like_affiliation("AI Laboratory") is True
        assert crawler._looks_like_affiliation("Random text") is False
        assert crawler._looks_like_affiliation("") is False


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    @pytest.mark.asyncio
    async def test_scrape_ellis_members(self):
        """Test convenience function for scraping."""
        with patch('src.ellis_scraper.crawler.ELLISCrawler') as mock_crawler_class:
            # Setup mock
            mock_crawler = AsyncMock()
            mock_members = [Member(name="Test User")]
            mock_crawler.scrape_members_list = AsyncMock(return_value=mock_members)
            mock_crawler_class.return_value = mock_crawler
            
            # Test function
            result = await scrape_ellis_members(max_members=10)
            
            assert result == mock_members
            mock_crawler.scrape_members_list.assert_called_once_with(10)
    
    @pytest.mark.asyncio
    async def test_with_rate_limit_success(self):
        """Test rate limiting with successful function."""
        async def test_func(x):
            return x * 2
        
        with patch('src.ellis_scraper.crawler.settings') as mock_settings:
            mock_settings.request_delay_seconds = 0.1
            
            with patch('asyncio.sleep') as mock_sleep:
                result = await with_rate_limit(test_func, 5)
                
                assert result == 10
                mock_sleep.assert_called_once_with(0.1)
    
    @pytest.mark.asyncio
    async def test_with_rate_limit_exception(self):
        """Test rate limiting with function that raises exception."""
        async def failing_func():
            raise ValueError("Test error")
        
        with patch('src.ellis_scraper.crawler.settings') as mock_settings:
            mock_settings.request_delay_seconds = 0.1
            
            with patch('asyncio.sleep') as mock_sleep:
                with pytest.raises(ValueError):
                    await with_rate_limit(failing_func)
                
                # Should still apply delay even on error
                mock_sleep.assert_called_once_with(0.1)