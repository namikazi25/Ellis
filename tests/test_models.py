"""Tests for data models."""

import pytest
from pydantic import ValidationError
import orjson

from src.ellis_scraper.models import Member, EnrichedMember


class TestMember:
    """Test cases for Member model."""
    
    def test_valid_member_creation(self):
        """Test creating a valid member."""
        member = Member(
            name="John Doe",
            ellis_profile="https://ellis.eu/members/john-doe",
            ellis_aff_hint="University of Example"
        )
        assert member.name == "John Doe"
        assert member.ellis_profile == "https://ellis.eu/members/john-doe"
        assert member.ellis_aff_hint == "University of Example"
    
    def test_member_with_minimal_data(self):
        """Test creating member with only required fields."""
        member = Member(name="Jane Smith")
        assert member.name == "Jane Smith"
        assert member.ellis_profile is None
        assert member.ellis_aff_hint is None
    
    def test_empty_name_validation(self):
        """Test that empty names are rejected."""
        with pytest.raises(ValidationError):
            Member(name="")
        
        with pytest.raises(ValidationError):
            Member(name="   ")
    
    def test_name_whitespace_trimming(self):
        """Test that names are trimmed of whitespace."""
        member = Member(name="  John Doe  ")
        assert member.name == "John Doe"
    
    def test_invalid_url_validation(self):
        """Test that invalid URLs are rejected."""
        with pytest.raises(ValidationError):
            Member(name="John", ellis_profile="not-a-url")
        
        with pytest.raises(ValidationError):
            Member(name="John", ellis_profile="ftp://example.com")
    
    def test_valid_url_formats(self):
        """Test that valid URLs are accepted."""
        member1 = Member(name="John", ellis_profile="http://example.com")
        member2 = Member(name="Jane", ellis_profile="https://example.com")
        
        assert member1.ellis_profile == "http://example.com"
        assert member2.ellis_profile == "https://example.com"


class TestEnrichedMember:
    """Test cases for EnrichedMember model."""
    
    def test_valid_enriched_member_creation(self):
        """Test creating a valid enriched member."""
        member = EnrichedMember(
            name="John Doe",
            ellis_profile="https://ellis.eu/members/john-doe",
            affiliation="MIT CSAIL",
            research_interests="machine learning, computer vision, NLP",
            is_recruiting_phd="yes",
            searched_links=["https://example.com/john", "https://mit.edu/john"]
        )
        
        assert member.name == "John Doe"
        assert member.affiliation == "MIT CSAIL"
        assert member.research_interests == "machine learning, computer vision, NLP"
        assert member.is_recruiting_phd == "yes"
        assert len(member.searched_links) == 2
        assert len(member.errors) == 0
    
    def test_recruiting_status_validation(self):
        """Test recruiting status validation."""
        # Valid values
        member1 = EnrichedMember(name="John", is_recruiting_phd="yes")
        member2 = EnrichedMember(name="Jane", is_recruiting_phd="no")
        member3 = EnrichedMember(name="Bob", is_recruiting_phd="unknown")
        
        assert member1.is_recruiting_phd == "yes"
        assert member2.is_recruiting_phd == "no"
        assert member3.is_recruiting_phd == "unknown"
        
        # Invalid value
        with pytest.raises(ValidationError):
            EnrichedMember(name="John", is_recruiting_phd="maybe")
    
    def test_recruiting_status_case_insensitive(self):
        """Test that recruiting status is case insensitive."""
        member = EnrichedMember(name="John", is_recruiting_phd="YES")
        assert member.is_recruiting_phd == "yes"
    
    def test_research_interests_length_limit(self):
        """Test that research interests are limited to 12 terms."""
        long_interests = ", ".join([f"interest{i}" for i in range(15)])
        member = EnrichedMember(name="John", research_interests=long_interests)
        
        interests_list = member.research_interests.split(", ")
        assert len(interests_list) == 12
    
    def test_searched_links_validation(self):
        """Test that only valid URLs are kept in searched_links."""
        member = EnrichedMember(
            name="John",
            searched_links=[
                "https://valid.com",
                "http://also-valid.com",
                "not-a-url",
                "",
                "ftp://invalid.com"
            ]
        )
        
        assert len(member.searched_links) == 2
        assert "https://valid.com" in member.searched_links
        assert "http://also-valid.com" in member.searched_links
    
    def test_csv_dict_conversion(self):
        """Test conversion to CSV dictionary format."""
        member = EnrichedMember(
            name="John Doe",
            affiliation="MIT",
            research_interests="ML, AI",
            is_recruiting_phd="yes",
            ellis_profile="https://ellis.eu/john",
            searched_links=["https://mit.edu/john", "https://scholar.google.com/john"]
        )
        
        csv_dict = member.to_csv_dict()
        
        assert csv_dict['name'] == "John Doe"
        assert csv_dict['affiliation'] == "MIT"
        assert csv_dict['research_interests'] == "ML, AI"
        assert csv_dict['is_recruiting_phd'] == "yes"
        assert csv_dict['ellis_profile'] == "https://ellis.eu/john"
        assert csv_dict['searched_links'] == "https://mit.edu/john|https://scholar.google.com/john"
    
    def test_csv_dict_with_empty_fields(self):
        """Test CSV conversion with empty fields."""
        member = EnrichedMember(name="John Doe")
        csv_dict = member.to_csv_dict()
        
        assert csv_dict['name'] == "John Doe"
        assert csv_dict['affiliation'] == ""
        assert csv_dict['research_interests'] == ""
        assert csv_dict['is_recruiting_phd'] == "unknown"
        assert csv_dict['searched_links'] == ""
    
    def test_jsonl_serialization_roundtrip(self):
        """Test JSONL serialization and deserialization."""
        original = EnrichedMember(
            name="John Doe",
            affiliation="MIT",
            research_interests="ML, AI",
            is_recruiting_phd="yes",
            searched_links=["https://mit.edu/john"],
            errors=["Some error"]
        )
        
        # Serialize to JSONL bytes
        jsonl_bytes = original.to_jsonl_bytes()
        assert isinstance(jsonl_bytes, bytes)
        
        # Deserialize back
        restored = EnrichedMember.from_jsonl_bytes(jsonl_bytes)
        
        assert restored.name == original.name
        assert restored.affiliation == original.affiliation
        assert restored.research_interests == original.research_interests
        assert restored.is_recruiting_phd == original.is_recruiting_phd
        assert restored.searched_links == original.searched_links
        assert restored.errors == original.errors
    
    def test_add_error_method(self):
        """Test adding errors to the member."""
        member = EnrichedMember(name="John")
        
        member.add_error("Network timeout")
        member.add_error("  Parse error  ")
        member.add_error("")  # Should be ignored
        
        assert len(member.errors) == 2
        assert "Network timeout" in member.errors
        assert "Parse error" in member.errors
    
    def test_has_complete_data(self):
        """Test checking for complete data."""
        # Incomplete data
        member1 = EnrichedMember(name="John")
        assert not member1.has_complete_data()
        
        # Complete data
        member2 = EnrichedMember(
            name="John",
            affiliation="MIT",
            research_interests="ML, AI",
            is_recruiting_phd="yes"
        )
        assert member2.has_complete_data()
        
        # Partial data
        member3 = EnrichedMember(
            name="John",
            affiliation="MIT",
            is_recruiting_phd="unknown"  # Still unknown
        )
        assert not member3.has_complete_data()
    
    def test_inheritance_from_member(self):
        """Test that EnrichedMember properly inherits from Member."""
        enriched = EnrichedMember(
            name="John Doe",
            ellis_profile="https://ellis.eu/john"
        )
        
        # Should have Member fields
        assert enriched.name == "John Doe"
        assert enriched.ellis_profile == "https://ellis.eu/john"
        
        # Should have EnrichedMember fields with defaults
        assert enriched.affiliation is None
        assert enriched.is_recruiting_phd == "unknown"
        assert enriched.searched_links == []
        assert enriched.errors == []