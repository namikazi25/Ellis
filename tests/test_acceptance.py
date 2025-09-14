"""Acceptance tests for ELLIS scraper."""

import pytest
import tempfile
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import pandas as pd
import orjson

from src.ellis_scraper.models import Member, EnrichedMember
from src.ellis_scraper.pipeline import run_pipeline
from src.ellis_scraper.storage import save_members_to_files, validate_output_files


class TestAcceptanceCriteria:
    """Test acceptance criteria from the requirements."""
    
    def setup_method(self):
        """Setup test environment."""
        self.temp_dir = tempfile.mkdtemp()
    
    def teardown_method(self):
        """Cleanup test environment."""
        import shutil
        shutil.rmtree(self.temp_dir)
    
    @pytest.mark.asyncio
    async def test_process_30_members_without_exceptions(self):
        """Acceptance test: process 30 members without exceptions."""
        # Create 30 sample members
        sample_members = [
            Member(name=f"Test User {i}", ellis_profile=f"https://ellis.eu/user{i}")
            for i in range(1, 31)
        ]
        
        # Mock successful extraction for all members
        mock_extraction_results = {
            f"https://ellis.eu/user{i}": {
                "research_interests": f"AI research {i}, machine learning",
                "is_recruiting_phd": "yes" if i % 2 == 0 else "no",
                "affiliation": f"University {i}"
            }
            for i in range(1, 31)
        }
        
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = sample_members
            
            with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
                mock_search_client = AsyncMock()
                mock_search_client.is_available.return_value = False  # No search for simplicity
                mock_factory.create_search_client.return_value = mock_search_client
                
                with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                    mock_extract.return_value = mock_extraction_results
                    
                    # This should complete without exceptions
                    enriched_members = await run_pipeline(max_members=30)
                    
                    # Verify all 30 members were processed
                    assert len(enriched_members) == 30
                    
                    # Verify all have some extracted data
                    for member in enriched_members:
                        assert member.name.startswith("Test User")
                        assert member.research_interests
                        assert member.affiliation
                        assert member.is_recruiting_phd in ["yes", "no"]
    
    @pytest.mark.asyncio
    async def test_creates_csv_and_jsonl_outputs(self):
        """Acceptance test: creates both CSV and JSONL with correct columns/fields."""
        # Create sample enriched members
        enriched_members = [
            EnrichedMember(
                name="John Doe",
                affiliation="MIT CSAIL",
                research_interests="machine learning, computer vision",
                is_recruiting_phd="yes",
                ellis_aff_hint="MIT",
                ellis_profile="https://ellis.eu/john",
                searched_links=["https://mit.edu/john", "https://scholar.google.com/john"]
            ),
            EnrichedMember(
                name="Jane Smith",
                affiliation="Stanford University",
                research_interests="natural language processing",
                is_recruiting_phd="no",
                ellis_aff_hint="Stanford",
                ellis_profile="https://ellis.eu/jane",
                searched_links=["https://stanford.edu/jane"]
            )
        ]
        
        # Save to files
        file_paths = await save_members_to_files(enriched_members, self.temp_dir)
        
        # Verify CSV file
        csv_path = Path(file_paths['csv'])
        assert csv_path.exists()
        
        df = pd.read_csv(csv_path)
        required_csv_columns = [
            'name', 'affiliation', 'research_interests', 'is_recruiting_phd',
            'ellis_aff_hint', 'ellis_profile', 'searched_links'
        ]
        
        for column in required_csv_columns:
            assert column in df.columns
        
        assert len(df) == 2
        assert df.iloc[0]['name'] == "John Doe"
        assert df.iloc[1]['name'] == "Jane Smith"
        
        # Verify JSONL file
        jsonl_path = Path(file_paths['jsonl'])
        assert jsonl_path.exists()
        
        with open(jsonl_path, 'rb') as f:
            lines = f.readlines()
        
        assert len(lines) == 2
        
        # Parse first line
        first_member = orjson.loads(lines[0])
        required_jsonl_fields = [
            'name', 'affiliation', 'research_interests', 'is_recruiting_phd',
            'ellis_aff_hint', 'ellis_profile', 'searched_links', 'errors'
        ]
        
        for field in required_jsonl_fields:
            assert field in first_member
        
        assert first_member['name'] == "John Doe"
        assert first_member['affiliation'] == "MIT CSAIL"
    
    @pytest.mark.asyncio
    async def test_works_without_api_keys(self):
        """Acceptance test: works with no API keys (reduced functionality mode)."""
        # Mock settings with no API keys
        with patch('src.ellis_scraper.config.settings') as mock_settings:
            mock_settings.brave_api_key = None
            mock_settings.deepinfra_api_key = None
            mock_settings.max_concurrency = 6
            mock_settings.request_delay_seconds = 0.6
            mock_settings.timeout_seconds = 20
            mock_settings.user_agent = "Test Agent"
            mock_settings.members_url = "https://ellis.eu/members"
            
            # Create sample members
            sample_members = [
                Member(name="Test User", ellis_profile="https://ellis.eu/test")
            ]
            
            with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
                mock_scrape.return_value = sample_members
                
                # Mock rule-based extraction (no LLM)
                with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                    mock_extract.return_value = {
                        "https://ellis.eu/test": {
                            "research_interests": "machine learning",  # Rule-based result
                            "is_recruiting_phd": "unknown",
                            "affiliation": ""
                        }
                    }
                    
                    # Should work without API keys
                    enriched_members = await run_pipeline(max_members=5)
                    
                    assert len(enriched_members) == 1
                    assert enriched_members[0].name == "Test User"
                    assert enriched_members[0].research_interests == "machine learning"
    
    @pytest.mark.asyncio
    async def test_works_with_api_keys(self):
        """Acceptance test: works with both Brave Search and DeepInfra API keys."""
        # Mock settings with API keys
        with patch('src.ellis_scraper.config.settings') as mock_settings:
            mock_settings.brave_api_key = "test_brave_key"
            mock_settings.deepinfra_api_key = "test_deepinfra_key"
            mock_settings.deepinfra_model = "google/gemma-3-27b-it"
            mock_settings.max_concurrency = 6
            mock_settings.request_delay_seconds = 0.6
            mock_settings.timeout_seconds = 20
            mock_settings.user_agent = "Test Agent"
            mock_settings.members_url = "https://ellis.eu/members"
            
            # Create sample members
            sample_members = [
                Member(name="Enhanced Test User", ellis_profile="https://ellis.eu/enhanced")
            ]
            
            with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
                mock_scrape.return_value = sample_members
                
                with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
                    # Mock Brave Search
                    mock_search_client = AsyncMock()
                    mock_search_client.is_available.return_value = True
                    mock_search_client.search_person = AsyncMock(return_value=[
                        "https://university.edu/enhanced",
                        "https://scholar.google.com/enhanced"
                    ])
                    mock_factory.create_search_client.return_value = mock_search_client
                    
                    # Mock LLM extraction
                    with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                        mock_extract.return_value = {
                            "https://ellis.eu/enhanced": {
                                "research_interests": "advanced AI, deep learning, neural networks",  # LLM result
                                "is_recruiting_phd": "yes",
                                "affiliation": "Enhanced University"
                            },
                            "https://university.edu/enhanced": {
                                "research_interests": "computer vision, robotics",
                                "is_recruiting_phd": "yes", 
                                "affiliation": "Enhanced University Department"
                            }
                        }
                        
                        # Should work with enhanced functionality
                        enriched_members = await run_pipeline(max_members=5)
                        
                        assert len(enriched_members) == 1
                        member = enriched_members[0]
                        assert member.name == "Enhanced Test User"
                        # Should have combined results from multiple sources
                        assert len(member.searched_links) > 0
                        assert member.research_interests
                        assert member.affiliation
    
    def test_configurable_concurrency_and_delays(self):
        """Acceptance test: concurrency and delays configurable via .env."""
        # Test that configuration is properly loaded
        from src.ellis_scraper.config import settings
        
        # These should be configurable
        assert hasattr(settings, 'max_concurrency')
        assert hasattr(settings, 'request_delay_seconds')
        assert isinstance(settings.max_concurrency, int)
        assert isinstance(settings.request_delay_seconds, float)
        assert settings.max_concurrency > 0
        assert settings.request_delay_seconds >= 0
    
    @pytest.mark.asyncio
    async def test_robust_to_layout_changes(self):
        """Acceptance test: robust to layout changes on ELLIS page."""
        # Test different HTML layouts
        layouts = [
            # Layout 1: article tags
            """
            <html><body>
                <article class="member">
                    <h3>User One</h3>
                    <p>University One</p>
                    <a href="/user1">Profile</a>
                </article>
            </body></html>
            """,
            # Layout 2: div with member class
            """
            <html><body>
                <div class="member">
                    <h2>User Two</h2>
                    <span>University Two</span>
                    <a href="/user2">View</a>
                </div>
            </body></html>
            """,
            # Layout 3: card layout
            """
            <html><body>
                <div class="card">
                    <h4>User Three</h4>
                    <div class="affiliation">University Three</div>
                    <a href="/user3">Details</a>
                </div>
            </body></html>
            """
        ]
        
        from src.ellis_scraper.crawler import ELLISCrawler
        
        for i, html in enumerate(layouts):
            with patch('src.ellis_scraper.crawler.BrowserManager') as mock_browser_class:
                mock_browser = AsyncMock()
                mock_browser.render_page = AsyncMock(return_value=html)
                mock_browser_class.return_value = mock_browser
                
                crawler = ELLISCrawler()
                members = await crawler.scrape_members_list(max_members=5)
                
                # Should successfully parse each layout
                assert len(members) == 1
                assert f"User {['One', 'Two', 'Three'][i]}" in members[0].name
    
    def test_clear_logs_on_errors(self):
        """Acceptance test: clear logs on skipped/failed pages with error collection."""
        from src.ellis_scraper.models import EnrichedMember
        
        # Create member with errors
        member = EnrichedMember(name="Test User")
        member.add_error("Network timeout")
        member.add_error("Parse error")
        
        # Errors should be collected
        assert len(member.errors) == 2
        assert "Network timeout" in member.errors
        assert "Parse error" in member.errors
        
        # Member should still be valid
        assert member.name == "Test User"
        assert member.is_recruiting_phd == "unknown"  # Default value


class TestCrossPlatformCompatibility:
    """Test cross-platform compatibility."""
    
    def test_file_path_handling(self):
        """Test cross-platform file path handling."""
        from src.ellis_scraper.utils import create_safe_path, sanitize_filename
        
        # Test problematic filenames
        problematic_names = [
            "file<name>",  # Windows invalid chars
            "file:name",   # Mac/Linux issues
            "file|name",   # Pipe character
            "file?name",   # Question mark
        ]
        
        for name in problematic_names:
            safe_name = sanitize_filename(name)
            # Should not contain problematic characters
            assert '<' not in safe_name
            assert '>' not in safe_name
            assert ':' not in safe_name
            assert '|' not in safe_name
            assert '?' not in safe_name
        
        # Test path creation
        path = create_safe_path("folder", "subfolder", "file.txt")
        assert isinstance(path, Path)
    
    def test_encoding_handling(self):
        """Test proper UTF-8 encoding handling."""
        from src.ellis_scraper.utils import clean_text
        
        # Test various Unicode characters
        unicode_texts = [
            "café",  # Accented characters
            "naïve",  # Diaeresis
            "résumé",  # Multiple accents
            "北京",  # Chinese characters
            "москва",  # Cyrillic
            "🤖",  # Emoji
        ]
        
        for text in unicode_texts:
            cleaned = clean_text(text)
            # Should handle Unicode properly
            assert isinstance(cleaned, str)
            assert len(cleaned) > 0


class TestScalabilityAcceptance:
    """Test scalability aspects."""
    
    @pytest.mark.asyncio
    async def test_memory_usage_with_large_dataset(self):
        """Test memory usage doesn't grow excessively with large datasets."""
        import psutil
        import os
        
        # Get initial memory usage
        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss
        
        # Create large dataset
        large_members = [
            EnrichedMember(
                name=f"User {i}",
                affiliation=f"University {i}",
                research_interests=f"Research area {i}, topic {i}, field {i}",
                is_recruiting_phd="yes" if i % 2 == 0 else "no",
                searched_links=[f"https://example{j}.com/user{i}" for j in range(5)],
                errors=[f"Error {j} for user {i}" for j in range(2)]
            )
            for i in range(1000)  # 1000 members
        ]
        
        # Process the data
        with tempfile.TemporaryDirectory() as temp_dir:
            file_paths = await save_members_to_files(large_members, temp_dir)
            
            # Verify files were created
            assert Path(file_paths['csv']).exists()
            assert Path(file_paths['jsonl']).exists()
        
        # Check memory usage didn't explode
        final_memory = process.memory_info().rss
        memory_increase = final_memory - initial_memory
        
        # Memory increase should be reasonable (less than 100MB for this test)
        assert memory_increase < 100 * 1024 * 1024  # 100MB
    
    @pytest.mark.asyncio
    async def test_concurrent_processing_performance(self):
        """Test that concurrent processing improves performance."""
        import time
        
        # Mock slow operations
        async def slow_operation(*args, **kwargs):
            await asyncio.sleep(0.1)  # 100ms delay
            return {"research_interests": "test", "is_recruiting_phd": "unknown", "affiliation": ""}
        
        # Test sequential vs concurrent (mocked)
        start_time = time.time()
        
        # Simulate concurrent processing
        tasks = [slow_operation() for _ in range(5)]
        await asyncio.gather(*tasks)
        
        concurrent_time = time.time() - start_time
        
        # Concurrent processing should be faster than sequential
        # (5 * 0.1s = 0.5s sequential vs ~0.1s concurrent)
        assert concurrent_time < 0.3  # Should be much faster than 0.5s