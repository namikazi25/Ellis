#!/usr/bin/env python3
"""Integration test script for ELLIS scraper."""

import asyncio
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ellis_scraper.models import Member, EnrichedMember
from ellis_scraper.pipeline import run_pipeline
from ellis_scraper.storage import save_members_to_files, validate_output_files


async def test_complete_pipeline():
    """Test the complete pipeline with mocked data."""
    print("Testing complete pipeline...")
    
    # Mock data
    sample_members = [
        Member(name="Dr. Alice Johnson", ellis_profile="https://ellis.eu/alice"),
        Member(name="Prof. Bob Smith", ellis_profile="https://ellis.eu/bob"),
        Member(name="Carol Williams", ellis_profile="https://ellis.eu/carol")
    ]
    
    mock_search_results = {
        "Dr. Alice Johnson": ["https://mit.edu/alice", "https://scholar.google.com/alice"],
        "Prof. Bob Smith": ["https://stanford.edu/bob"],
        "Carol Williams": ["https://oxford.ac.uk/carol", "https://researchgate.net/carol"]
    }
    
    mock_extraction_results = {
        "https://ellis.eu/alice": {
            "research_interests": "machine learning, computer vision",
            "is_recruiting_phd": "yes",
            "affiliation": "MIT CSAIL"
        },
        "https://mit.edu/alice": {
            "research_interests": "deep learning, neural networks",
            "is_recruiting_phd": "yes",
            "affiliation": "Massachusetts Institute of Technology"
        },
        "https://ellis.eu/bob": {
            "research_interests": "natural language processing",
            "is_recruiting_phd": "no",
            "affiliation": "Stanford University"
        },
        "https://stanford.edu/bob": {
            "research_interests": "NLP, computational linguistics",
            "is_recruiting_phd": "no",
            "affiliation": "Stanford NLP Group"
        },
        "https://ellis.eu/carol": {
            "research_interests": "robotics, AI safety",
            "is_recruiting_phd": "unknown",
            "affiliation": "Oxford University"
        }
    }
    
    with patch('ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
        mock_scrape.return_value = sample_members
        
        with patch('ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            mock_search_client = AsyncMock()
            mock_search_client.is_available.return_value = True
            
            async def mock_search_person(name, count):
                return mock_search_results.get(name, [])
            
            mock_search_client.search_person = mock_search_person
            mock_factory.create_search_client.return_value = mock_search_client
            
            with patch('ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                def mock_extract_func(urls, max_concurrent):
                    return {url: mock_extraction_results.get(url) for url in urls}
                
                mock_extract.side_effect = mock_extract_func
                
                # Run the pipeline
                enriched_members = await run_pipeline(max_members=10)
                
                # Validate results
                assert len(enriched_members) == 3, f"Expected 3 members, got {len(enriched_members)}"
                
                # Check Alice
                alice = next(m for m in enriched_members if "Alice" in m.name)
                assert "machine learning" in alice.research_interests
                assert alice.is_recruiting_phd == "yes"
                assert "MIT" in alice.affiliation
                assert len(alice.searched_links) > 0
                
                # Check Bob
                bob = next(m for m in enriched_members if "Bob" in m.name)
                assert "natural language processing" in bob.research_interests or "NLP" in bob.research_interests
                assert bob.is_recruiting_phd == "no"
                assert "Stanford" in bob.affiliation
                
                # Check Carol
                carol = next(m for m in enriched_members if "Carol" in m.name)
                assert "robotics" in carol.research_interests
                assert "Oxford" in carol.affiliation
                
                print("✓ Pipeline test passed")
                return enriched_members


async def test_storage_integration(enriched_members):
    """Test storage integration."""
    print("Testing storage integration...")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        # Save to files
        file_paths = await save_members_to_files(enriched_members, temp_dir)
        
        # Validate files exist
        assert 'csv' in file_paths
        assert 'jsonl' in file_paths
        assert Path(file_paths['csv']).exists()
        assert Path(file_paths['jsonl']).exists()
        
        # Validate file contents
        results = validate_output_files(file_paths['csv'], file_paths['jsonl'])
        assert results['csv_records'] == len(enriched_members)
        assert results['jsonl_records'] == len(enriched_members)
        assert len(results['errors']) == 0
        
        # Test CSV content
        import pandas as pd
        df = pd.read_csv(file_paths['csv'])
        assert len(df) == len(enriched_members)
        assert 'name' in df.columns
        assert 'research_interests' in df.columns
        assert 'is_recruiting_phd' in df.columns
        assert 'affiliation' in df.columns
        
        # Test JSONL content
        import orjson
        with open(file_paths['jsonl'], 'rb') as f:
            lines = f.readlines()
        
        assert len(lines) == len(enriched_members)
        
        for line in lines:
            member_data = orjson.loads(line)
            assert 'name' in member_data
            assert 'research_interests' in member_data
            assert 'is_recruiting_phd' in member_data
            assert 'affiliation' in member_data
        
        print("✓ Storage integration test passed")


async def test_error_handling():
    """Test error handling and recovery."""
    print("Testing error handling...")
    
    # Test with some failing members
    sample_members = [
        Member(name="Good User", ellis_profile="https://ellis.eu/good"),
        Member(name="Bad User", ellis_profile="https://ellis.eu/bad"),
        Member(name="Another Good User", ellis_profile="https://ellis.eu/good2")
    ]
    
    with patch('ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
        mock_scrape.return_value = sample_members
        
        with patch('ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            mock_search_client = AsyncMock()
            mock_search_client.is_available.return_value = False  # No search
            mock_factory.create_search_client.return_value = mock_search_client
            
            with patch('ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                def mock_extract_with_failures(urls, max_concurrent):
                    results = {}
                    for url in urls:
                        if "bad" in url:
                            results[url] = None  # Simulate failure
                        else:
                            results[url] = {
                                "research_interests": "test research",
                                "is_recruiting_phd": "unknown",
                                "affiliation": "test university"
                            }
                    return results
                
                mock_extract.side_effect = mock_extract_with_failures
                
                # Run pipeline - should handle failures gracefully
                enriched_members = await run_pipeline(max_members=10)
                
                # Should still return all members
                assert len(enriched_members) == 3
                
                # Good users should have data
                good_users = [m for m in enriched_members if "Good" in m.name]
                for user in good_users:
                    assert user.research_interests == "test research"
                    assert user.affiliation == "test university"
                
                # Bad user should have empty data but no crash
                bad_user = next(m for m in enriched_members if "Bad" in m.name)
                assert bad_user.research_interests == ""
                assert bad_user.affiliation == ""
                
                print("✓ Error handling test passed")


async def test_configuration_scenarios():
    """Test different configuration scenarios."""
    print("Testing configuration scenarios...")
    
    # Test with no API keys
    with patch('ellis_scraper.config.settings') as mock_settings:
        mock_settings.brave_api_key = None
        mock_settings.deepinfra_api_key = None
        mock_settings.max_concurrency = 3
        mock_settings.request_delay_seconds = 0.1
        mock_settings.timeout_seconds = 10
        mock_settings.user_agent = "Test Agent"
        mock_settings.members_url = "https://ellis.eu/members"
        
        sample_members = [Member(name="Test User", ellis_profile="https://ellis.eu/test")]
        
        with patch('ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = sample_members
            
            with patch('ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                mock_extract.return_value = {
                    "https://ellis.eu/test": {
                        "research_interests": "rule-based extraction",
                        "is_recruiting_phd": "unknown",
                        "affiliation": ""
                    }
                }
                
                # Should work without API keys
                enriched_members = await run_pipeline(max_members=5)
                assert len(enriched_members) == 1
                assert enriched_members[0].research_interests == "rule-based extraction"
    
    print("✓ Configuration scenarios test passed")


async def main():
    """Run all integration tests."""
    print("=" * 60)
    print("ELLIS Scraper Integration Tests")
    print("=" * 60)
    
    try:
        # Run tests in sequence
        enriched_members = await test_complete_pipeline()
        await test_storage_integration(enriched_members)
        await test_error_handling()
        await test_configuration_scenarios()
        
        print("\n" + "=" * 60)
        print("🎉 All integration tests passed!")
        print("=" * 60)
        
        return True
        
    except Exception as e:
        print(f"\n❌ Integration test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)