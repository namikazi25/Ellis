"""Tests for processing pipeline."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from src.ellis_scraper.pipeline import MemberEnrichmentPipeline, run_pipeline
from src.ellis_scraper.models import Member, EnrichedMember


class TestMemberEnrichmentPipeline:
    """Test cases for MemberEnrichmentPipeline."""
    
    def create_sample_member(self) -> Member:
        """Create a sample member for testing."""
        return Member(
            name="John Doe",
            ellis_profile="https://ellis.eu/members/john-doe",
            ellis_aff_hint="MIT"
        )
    
    def create_sample_extraction_results(self) -> dict:
        """Create sample extraction results."""
        return {
            "https://mit.edu/people/john-doe": {
                "research_interests": "machine learning, computer vision",
                "is_recruiting_phd": "yes",
                "affiliation": "MIT CSAIL"
            },
            "https://scholar.google.com/citations?user=johndoe": {
                "research_interests": "deep learning, neural networks",
                "is_recruiting_phd": "unknown",
                "affiliation": "Massachusetts Institute of Technology"
            }
        }
    
    @pytest.mark.asyncio
    async def test_enrich_member_success(self):
        """Test successful member enrichment."""
        with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            # Setup mock search client
            mock_search_client = AsyncMock()
            mock_search_client.is_available.return_value = True
            mock_search_client.search_person = AsyncMock(return_value=[
                "https://mit.edu/people/john-doe",
                "https://scholar.google.com/citations?user=johndoe"
            ])
            mock_factory.create_search_client.return_value = mock_search_client
            
            # Mock extraction function
            with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                mock_extract.return_value = self.create_sample_extraction_results()
                
                pipeline = MemberEnrichmentPipeline()
                member = self.create_sample_member()
                
                enriched = await pipeline.enrich_member(member)
                
                assert enriched.name == "John Doe"
                assert "machine learning" in enriched.research_interests
                assert enriched.is_recruiting_phd == "yes"
                assert "MIT" in enriched.affiliation
                assert len(enriched.searched_links) == 2
    
    @pytest.mark.asyncio
    async def test_enrich_member_no_search_client(self):
        """Test member enrichment when search client is not available."""
        with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            # Setup mock search client that's not available
            mock_search_client = MagicMock()
            mock_search_client.is_available.return_value = False
            mock_factory.create_search_client.return_value = mock_search_client
            
            # Mock extraction function
            with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                mock_extract.return_value = {
                    "https://ellis.eu/members/john-doe": {
                        "research_interests": "AI research",
                        "is_recruiting_phd": "unknown",
                        "affiliation": "MIT"
                    }
                }
                
                pipeline = MemberEnrichmentPipeline()
                member = self.create_sample_member()
                
                enriched = await pipeline.enrich_member(member)
                
                assert enriched.name == "John Doe"
                assert enriched.searched_links == []  # No search results
                assert enriched.research_interests == "AI research"
    
    @pytest.mark.asyncio
    async def test_enrich_member_with_keywords(self):
        """Test member enrichment with keyword biasing."""
        with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            mock_search_client = AsyncMock()
            mock_search_client.is_available.return_value = True
            mock_search_client.search_person = AsyncMock(return_value=[])
            mock_factory.create_search_client.return_value = mock_search_client
            
            with patch('src.ellis_scraper.pipeline.fetch_and_extract_from_multiple_urls') as mock_extract:
                mock_extract.return_value = {
                    "https://ellis.eu/members/john-doe": {
                        "research_interests": "robotics, computer vision, machine learning",
                        "is_recruiting_phd": "yes",
                        "affiliation": "MIT"
                    }
                }
                
                pipeline = MemberEnrichmentPipeline()
                member = self.create_sample_member()
                
                # Test with computer vision keyword bias
                enriched = await pipeline.enrich_member(member, keywords="computer vision")
                
                # Computer vision should be promoted to the front
                interests = enriched.research_interests.split(', ')
                assert "computer vision" in interests[0] or "computer vision" in interests[1]
    
    @pytest.mark.asyncio
    async def test_enrich_member_error_handling(self):
        """Test error handling during member enrichment."""
        with patch('src.ellis_scraper.pipeline.SearchProviderFactory') as mock_factory:
            mock_search_client = AsyncMock()
            mock_search_client.is_available.return_value = True
            mock_search_client.search_person = AsyncMock(side_effect=Exception("Search failed"))
            mock_factory.create_search_client.return_value = mock_search_client
            
            pipeline = MemberEnrichmentPipeline()
            member = self.create_sample_member()
            
            enriched = await pipeline.enrich_member(member)
            
            # Should still return an enriched member with error recorded
            assert enriched.name == "John Doe"
            assert len(enriched.errors) > 0
            assert "Enrichment failed" in enriched.errors[0]
    
    def test_combine_extraction_results(self):
        """Test combining extraction results from multiple URLs."""
        pipeline = MemberEnrichmentPipeline()
        
        extraction_results = {
            "url1": {
                "research_interests": "machine learning, AI",
                "is_recruiting_phd": "yes",
                "affiliation": "MIT CSAIL"
            },
            "url2": {
                "research_interests": "deep learning, neural networks",
                "is_recruiting_phd": "yes",
                "affiliation": "Massachusetts Institute of Technology Computer Science"
            },
            "url3": {
                "research_interests": "computer vision",
                "is_recruiting_phd": "no",
                "affiliation": "MIT"
            }
        }
        
        combined = pipeline._combine_extraction_results(extraction_results)
        
        # Should combine interests and remove duplicates
        assert "machine learning" in combined['research_interests']
        assert "deep learning" in combined['research_interests']
        assert "computer vision" in combined['research_interests']
        
        # Should use majority vote for recruiting (2 yes, 1 no)
        assert combined['is_recruiting_phd'] == "yes"
        
        # Should use longest/most specific affiliation
        assert "Massachusetts Institute of Technology Computer Science" in combined['affiliation']
    
    def test_apply_keyword_bias(self):
        """Test keyword biasing functionality."""
        pipeline = MemberEnrichmentPipeline()
        
        interests = "robotics, machine learning, computer vision, NLP"
        keywords = "computer vision, NLP"
        
        biased = pipeline._apply_keyword_bias(interests, keywords)
        
        # Keywords should be promoted to front
        terms = biased.split(', ')
        assert "computer vision" in terms[:2]
        assert "NLP" in terms[:2]
    
    @pytest.mark.asyncio
    async def test_run_pipeline_success(self):
        """Test successful pipeline run."""
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = [
                Member(name="John Doe", ellis_profile="https://ellis.eu/john"),
                Member(name="Jane Smith", ellis_profile="https://ellis.eu/jane")
            ]
            
            with patch.object(MemberEnrichmentPipeline, 'enrich_member') as mock_enrich:
                mock_enrich.side_effect = [
                    EnrichedMember(name="John Doe", research_interests="AI"),
                    EnrichedMember(name="Jane Smith", research_interests="ML")
                ]
                
                pipeline = MemberEnrichmentPipeline()
                results = await pipeline.run(max_members=10)
                
                assert len(results) == 2
                assert results[0].name == "John Doe"
                assert results[1].name == "Jane Smith"
                assert pipeline.stats['total_members'] == 2
                assert pipeline.stats['processed_members'] == 2
    
    @pytest.mark.asyncio
    async def test_run_pipeline_with_name_filter(self):
        """Test pipeline run with name filtering."""
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = [
                Member(name="John Doe", ellis_profile="https://ellis.eu/john"),
                Member(name="Jane Smith", ellis_profile="https://ellis.eu/jane"),
                Member(name="Bob Wilson", ellis_profile="https://ellis.eu/bob")
            ]
            
            with patch.object(MemberEnrichmentPipeline, 'enrich_member') as mock_enrich:
                mock_enrich.return_value = EnrichedMember(name="John Doe")
                
                pipeline = MemberEnrichmentPipeline()
                results = await pipeline.run(max_members=10, only_names=".*Doe.*")
                
                # Should only process John Doe
                assert len(results) == 1
                assert results[0].name == "John Doe"
    
    @pytest.mark.asyncio
    async def test_run_pipeline_no_members_found(self):
        """Test pipeline when no members are found."""
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = []
            
            pipeline = MemberEnrichmentPipeline()
            
            with pytest.raises(Exception, match="No members found"):
                await pipeline.run(max_members=10)
    
    @pytest.mark.asyncio
    async def test_run_pipeline_with_exceptions(self):
        """Test pipeline handling of member processing exceptions."""
        with patch('src.ellis_scraper.pipeline.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = [
                Member(name="John Doe", ellis_profile="https://ellis.eu/john"),
                Member(name="Jane Smith", ellis_profile="https://ellis.eu/jane")
            ]
            
            with patch.object(MemberEnrichmentPipeline, 'enrich_member') as mock_enrich:
                # First member succeeds, second fails
                mock_enrich.side_effect = [
                    EnrichedMember(name="John Doe", research_interests="AI"),
                    Exception("Processing failed")
                ]
                
                pipeline = MemberEnrichmentPipeline()
                results = await pipeline.run(max_members=10)
                
                # Should still return 2 results, with error member having errors
                assert len(results) == 2
                assert results[0].name == "John Doe"
                assert results[1].name == "Jane Smith"
                assert len(results[1].errors) > 0


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    @pytest.mark.asyncio
    async def test_run_pipeline_convenience(self):
        """Test the convenience run_pipeline function."""
        with patch('src.ellis_scraper.pipeline.MemberEnrichmentPipeline') as mock_pipeline_class:
            mock_pipeline = AsyncMock()
            mock_pipeline.run = AsyncMock(return_value=[
                EnrichedMember(name="Test Member")
            ])
            mock_pipeline_class.return_value = mock_pipeline
            
            results = await run_pipeline(max_members=5, keywords="AI")
            
            assert len(results) == 1
            assert results[0].name == "Test Member"
            mock_pipeline.run.assert_called_once_with(5, None, "AI")