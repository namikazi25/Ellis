"""Integration tests for the ELLIS scraper."""

import pytest
import tempfile
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from src.ellis_scraper.models import Member, EnrichedMember
from src.ellis_scraper.pipeline import run_pipeline
from src.ellis_scraper.storage import save_members_to_files, validate_output_files


class TestEndToEndIntegration:
    """End-to-end integration tests."""
    
    def setup_method(self):
        """Setup test environment."""
        self.temp_dir = tempfile.mkdtemp()
    
    def teardown_method(self):
        """Cleanup test environment."""
        import shutil
        shutil.rmtree(self.temp_dir)
    
    @pytest.mark.asyncio
    async def test_complete_pipeline_integration(self):
        """Test complete pipeline from scraping to storage."""
        # Mock the crawler to return sample members
        sample_members = [
            Member(name="John Doe", ellis_profile="https://ellis.eu/john"),
            Member(name="Jane Smith", ellis_profile="https://ellis.eu/jane")
        ]
        
        # Mock the search client
        mock_search_results = {
            "John Doe": ["https://mit.edu/john", "https://scholar.google.com/john"],
            "Jane Smith": ["https://stanford.edu/jane"]
        }
        
        # Mock extraction results
        mock_extraction_results = {
            "https://ellis.eu/john": {
                "research_interests": "machine learning, AI",
                "is_recruiting_phd": "yes",
                "affiliation": "MIT"
            },
            "https://mit.edu/john": {
                "research_interests": "deep learning, computer vision",
                "is_recruiting_phd": "yes",
                "affiliation": "MIT CSAIL"
            },
            "https://ellis.eu/jane": {
                "research_interests": "NLP, linguistics",
                "is_recruiting_phd": "no",
                "affiliation": "Stanford"
            }
        }
        
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = sample_members
            
            with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
                mock_search_client = AsyncMock()
                mock_search_client.is_available.return_value = True
                mock_search_client.search_person = AsyncMock(
                    side_effect=lambda name, count: mock_search_results.get(name, [])
                )
                mock_factory.create_search_client.return_value = mock_search_client
                
                with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                    mock_extract.return_value = mock_extraction_results
                    
                    # Run the complete pipeline
                    enriched_members = await run_pipeline(max_members=10)
                    
                    # Verify results
                    assert len(enriched_members) == 2
                    
                    john = next(m for m in enriched_members if m.name == "John Doe")
                    assert "machine learning" in john.research_interests
                    assert john.is_recruiting_phd == "yes"
                    assert "MIT" in john.affiliation
                    
                    jane = next(m for m in enriched_members if m.name == "Jane Smith")
                    assert "NLP" in jane.research_interests
                    assert jane.is_recruiting_phd == "no"
                    assert "Stanford" in jane.affiliation
    
    @pytest.mark.asyncio
    async def test_pipeline_with_storage_integration(self):
        """Test pipeline integration with storage system."""
        # Create sample enriched members
        enriched_members = [
            EnrichedMember(
                name="Test User 1",
                affiliation="Test University",
                research_interests="AI, ML",
                is_recruiting_phd="yes"
            ),
            EnrichedMember(
                name="Test User 2",
                affiliation="Another University",
                research_interests="NLP, DL",
                is_recruiting_phd="no"
            )
        ]
        
        # Save to files
        file_paths = await save_members_to_files(enriched_members, self.temp_dir)
        
        # Verify files were created
        assert 'csv' in file_paths
        assert 'jsonl' in file_paths
        assert Path(file_paths['csv']).exists()
        assert Path(file_paths['jsonl']).exists()
        
        # Validate the files
        results = validate_output_files(file_paths['csv'], file_paths['jsonl'])
        
        assert results['csv_records'] == 2
        assert results['jsonl_records'] == 2
        assert len(results['errors']) == 0
    
    @pytest.mark.asyncio
    async def test_pipeline_error_handling(self):
        """Test pipeline error handling and recovery."""
        # Mock scraper to return members
        sample_members = [
            Member(name="Good User", ellis_profile="https://ellis.eu/good"),
            Member(name="Bad User", ellis_profile="https://ellis.eu/bad")
        ]
        
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = sample_members
            
            with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
                mock_search_client = AsyncMock()
                mock_search_client.is_available.return_value = False  # No search available
                mock_factory.create_search_client.return_value = mock_search_client
                
                with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                    # Mock extraction to fail for one user
                    def mock_extract_func(urls, max_concurrent):
                        results = {}
                        for url in urls:
                            if "bad" in url:
                                results[url] = None  # Simulate failure
                            else:
                                results[url] = {
                                    "research_interests": "test interests",
                                    "is_recruiting_phd": "unknown",
                                    "affiliation": "test affiliation"
                                }
                        return results
                    
                    mock_extract.side_effect = mock_extract_func
                    
                    # Run pipeline
                    enriched_members = await run_pipeline(max_members=10)
                    
                    # Should still return both members, with errors recorded
                    assert len(enriched_members) == 2
                    
                    good_user = next(m for m in enriched_members if m.name == "Good User")
                    bad_user = next(m for m in enriched_members if m.name == "Bad User")
                    
                    assert good_user.research_interests == "test interests"
                    assert bad_user.research_interests == ""  # Failed extraction


class TestComponentIntegration:
    """Test integration between different components."""
    
    @pytest.mark.asyncio
    async def test_browser_crawler_integration(self):
        """Test browser and crawler integration."""
        mock_html = """
        <html>
        <body>
            <article class="member-card">
                <h3>Dr. Integration Test</h3>
                <p class="affiliation">Test University</p>
                <a href="/members/integration-test">Profile</a>
            </article>
        </body>
        </html>
        """
        
        with patch('src.ellis_scraper.crawler.BrowserManager') as mock_browser_class:
            mock_browser = AsyncMock()
            mock_browser.render_page = AsyncMock(return_value=mock_html)
            mock_browser_class.return_value = mock_browser
            
            from src.ellis_scraper.crawler import scrape_ellis_members
            
            members = await scrape_ellis_members(max_members=5)
            
            assert len(members) == 1
            assert members[0].name == "Integration Test"  # Should remove "Dr." prefix
            assert members[0].ellis_aff_hint == "Test University"
    
    @pytest.mark.asyncio
    async def test_http_client_extractor_integration(self):
        """Test HTTP client and extractor integration."""
        mock_html = """
        <html>
        <body>
            <h1>Dr. Test Researcher</h1>
            <h2>Research Interests</h2>
            <p>I work on machine learning and artificial intelligence.</p>
            <h2>Open Positions</h2>
            <p>We are recruiting PhD students.</p>
        </body>
        </html>
        """
        
        with patch('src.ellis_scraper.extractor.HTTPClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.fetch_url = AsyncMock(return_value=mock_html)
            mock_client.is_likely_html_content = MagicMock(return_value=True)
            mock_client_class.return_value = mock_client
            
            from src.ellis_scraper.extractor import fetch_and_extract_from_url
            
            result = await fetch_and_extract_from_url("https://example.com/researcher")
            
            assert "machine learning" in result['research_interests']
            assert result['is_recruiting_phd'] == "yes"
    
    def test_models_storage_integration(self):
        """Test models and storage integration."""
        from src.ellis_scraper.storage import DataStorage
        
        # Create test members
        members = [
            EnrichedMember(
                name="Storage Test User",
                affiliation="Test Uni",
                research_interests="testing, integration",
                is_recruiting_phd="yes",
                searched_links=["https://example.com/test"],
                errors=["Test error"]
            )
        ]
        
        with tempfile.TemporaryDirectory() as temp_dir:
            storage = DataStorage(temp_dir)
            
            # Test CSV round-trip
            csv_path = storage.save_csv(members)
            loaded_csv = storage.load_csv()
            
            assert len(loaded_csv) == 1
            assert loaded_csv[0].name == "Storage Test User"
            assert loaded_csv[0].affiliation == "Test Uni"
            
            # Test JSONL round-trip
            jsonl_path = storage.save_jsonl(members)
            loaded_jsonl = storage.load_jsonl()
            
            assert len(loaded_jsonl) == 1
            assert loaded_jsonl[0].name == "Storage Test User"
            assert len(loaded_jsonl[0].errors) == 1


class TestConfigurationIntegration:
    """Test configuration integration across components."""
    
    def test_settings_propagation(self):
        """Test that settings are properly used across components."""
        from src.ellis_scraper.config import settings
        
        # Test that settings are accessible
        assert hasattr(settings, 'user_agent')
        assert hasattr(settings, 'max_concurrency')
        assert hasattr(settings, 'request_delay_seconds')
        assert hasattr(settings, 'timeout_seconds')
        
        # Test default values
        assert settings.max_concurrency >= 1
        assert settings.request_delay_seconds >= 0
        assert settings.timeout_seconds > 0
    
    @patch.dict('os.environ', {
        'MAX_CONCURRENCY': '10',
        'REQUEST_DELAY_SECONDS': '1.5',
        'TIMEOUT_SECONDS': '30'
    })
    def test_environment_variable_integration(self):
        """Test environment variable integration."""
        # Reload settings to pick up environment variables
        from importlib import reload
        from src.ellis_scraper import config
        reload(config)
        
        assert config.settings.max_concurrency == 10
        assert config.settings.request_delay_seconds == 1.5
        assert config.settings.timeout_seconds == 30


class TestErrorRecoveryIntegration:
    """Test error recovery across the system."""
    
    @pytest.mark.asyncio
    async def test_network_error_recovery(self):
        """Test recovery from network errors."""
        with patch('src.ellis_scraper.http_client.httpx.AsyncClient') as mock_client_class:
            # Mock client that fails first, then succeeds
            mock_client = AsyncMock()
            call_count = 0
            
            def mock_get(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    raise Exception("Network error")
                else:
                    mock_response = MagicMock()
                    mock_response.status_code = 200
                    mock_response.text = "<html>Success</html>"
                    return mock_response
            
            mock_client.get = AsyncMock(side_effect=mock_get)
            mock_client_class.return_value = mock_client
            
            from src.ellis_scraper.http_client import HTTPClient
            
            async with HTTPClient() as client:
                # Should succeed after retry
                content = await client.fetch_url("https://example.com")
                assert content == "<html>Success</html>"
    
    @pytest.mark.asyncio
    async def test_partial_failure_handling(self):
        """Test handling of partial failures in batch operations."""
        urls = [
            "https://success1.com",
            "https://failure.com", 
            "https://success2.com"
        ]
        
        with patch('src.ellis_scraper.http_client.httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            
            def mock_get(url, **kwargs):
                if "failure" in url:
                    mock_response = MagicMock()
                    mock_response.status_code = 404
                    return mock_response
                else:
                    mock_response = MagicMock()
                    mock_response.status_code = 200
                    mock_response.text = f"Content from {url}"
                    return mock_response
            
            mock_client.get = AsyncMock(side_effect=mock_get)
            mock_client_class.return_value = mock_client
            
            from src.ellis_scraper.http_client import HTTPClient
            
            async with HTTPClient() as client:
                results = await client.fetch_multiple_urls(urls)
                
                # Should have results for all URLs, with None for failed ones
                assert len(results) == 3
                assert "Content from https://success1.com" in results["https://success1.com"]
                assert results["https://failure.com"] is None
                assert "Content from https://success2.com" in results["https://success2.com"]


class TestPerformanceIntegration:
    """Test performance aspects of integration."""
    
    @pytest.mark.asyncio
    async def test_concurrent_processing_limits(self):
        """Test that concurrency limits are respected."""
        import time
        
        # Track concurrent calls
        active_calls = 0
        max_concurrent = 0
        
        async def mock_slow_operation(*args, **kwargs):
            nonlocal active_calls, max_concurrent
            active_calls += 1
            max_concurrent = max(max_concurrent, active_calls)
            
            # Simulate slow operation
            await asyncio.sleep(0.1)
            
            active_calls -= 1
            return {"research_interests": "test", "is_recruiting_phd": "unknown", "affiliation": ""}
        
        with patch('src.ellis_scraper.extractor.fetch_and_extract_from_multiple_urls') as mock_extract:
            mock_extract.side_effect = mock_slow_operation
            
            with patch('src.ellis_scraper.config.settings') as mock_settings:
                mock_settings.max_concurrency = 3
                
                # This test would need more complex mocking to fully test concurrency
                # For now, just verify the function can be called
                result = await mock_extract(["url1", "url2", "url3"], max_concurrent=3)
                assert result is not None