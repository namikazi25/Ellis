"""Tests for data storage and output generation."""

import pytest
import tempfile
import shutil
from pathlib import Path
import pandas as pd
import orjson

from src.ellis_scraper.storage import (
    DataStorage, validate_output_files, save_members_to_files,
    load_members_from_csv, load_members_from_jsonl
)
from src.ellis_scraper.models import EnrichedMember


class TestDataStorage:
    """Test cases for DataStorage class."""
    
    def setup_method(self):
        """Setup test environment."""
        self.temp_dir = tempfile.mkdtemp()
        self.storage = DataStorage(self.temp_dir)
        
    def teardown_method(self):
        """Cleanup test environment."""
        shutil.rmtree(self.temp_dir)
    
    def create_sample_members(self) -> list[EnrichedMember]:
        """Create sample enriched members for testing."""
        return [
            EnrichedMember(
                name="John Doe",
                affiliation="MIT CSAIL",
                research_interests="machine learning, computer vision",
                is_recruiting_phd="yes",
                ellis_profile="https://ellis.eu/john",
                searched_links=["https://mit.edu/john", "https://scholar.google.com/john"]
            ),
            EnrichedMember(
                name="Jane Smith",
                affiliation="Stanford University",
                research_interests="natural language processing, deep learning",
                is_recruiting_phd="no",
                ellis_profile="https://ellis.eu/jane",
                searched_links=["https://stanford.edu/jane"]
            ),
            EnrichedMember(
                name="Bob Wilson",
                affiliation="",
                research_interests="",
                is_recruiting_phd="unknown",
                ellis_profile="https://ellis.eu/bob",
                searched_links=[],
                errors=["Failed to extract information"]
            )
        ]
    
    def test_save_csv(self):
        """Test CSV file saving."""
        members = self.create_sample_members()
        
        csv_path = self.storage.save_csv(members)
        
        # Verify file was created
        assert Path(csv_path).exists()
        
        # Verify content
        df = pd.read_csv(csv_path)
        assert len(df) == 3
        assert "John Doe" in df['name'].values
        assert "Jane Smith" in df['name'].values
        assert "Bob Wilson" in df['name'].values
        
        # Check specific data
        john_row = df[df['name'] == 'John Doe'].iloc[0]
        assert john_row['affiliation'] == "MIT CSAIL"
        assert "machine learning" in john_row['research_interests']
        assert john_row['is_recruiting_phd'] == "yes"
        assert "https://mit.edu/john|https://scholar.google.com/john" == john_row['searched_links']
    
    def test_save_jsonl(self):
        """Test JSONL file saving."""
        members = self.create_sample_members()
        
        jsonl_path = self.storage.save_jsonl(members)
        
        # Verify file was created
        assert Path(jsonl_path).exists()
        
        # Verify content
        with open(jsonl_path, 'rb') as f:
            lines = f.readlines()
        
        assert len(lines) == 3
        
        # Parse first line
        first_member = orjson.loads(lines[0])
        assert first_member['name'] == "John Doe"
        assert first_member['affiliation'] == "MIT CSAIL"
        assert "machine learning" in first_member['research_interests']
    
    def test_save_both_formats(self):
        """Test saving in both CSV and JSONL formats."""
        members = self.create_sample_members()
        
        results = self.storage.save_both_formats(members)
        
        # Verify both files were created
        assert 'csv' in results
        assert 'jsonl' in results
        assert 'metadata' in results
        
        assert Path(results['csv']).exists()
        assert Path(results['jsonl']).exists()
        assert Path(results['metadata']).exists()
        
        # Verify CSV content
        df = pd.read_csv(results['csv'])
        assert len(df) == 3
        
        # Verify JSONL content
        with open(results['jsonl'], 'rb') as f:
            lines = f.readlines()
        assert len(lines) == 3
    
    def test_save_metadata(self):
        """Test metadata saving."""
        members = self.create_sample_members()
        
        metadata_path = self.storage.save_metadata(members)
        
        # Verify file was created
        assert Path(metadata_path).exists()
        
        # Verify content
        with open(metadata_path, 'rb') as f:
            metadata = orjson.loads(f.read())
        
        assert metadata['total_members'] == 3
        assert 'statistics' in metadata
        assert 'scraping_timestamp' in metadata
        assert 'sample_members' in metadata
        
        # Check statistics
        stats = metadata['statistics']
        assert stats['members_with_research_interests'] == 2  # John and Jane
        assert stats['members_with_affiliation'] == 2  # John and Jane
        assert stats['members_recruiting_phd'] == 1  # John
        assert stats['members_not_recruiting_phd'] == 1  # Jane
        assert stats['members_with_errors'] == 1  # Bob
    
    def test_save_empty_members_list(self):
        """Test saving empty members list."""
        results = self.storage.save_both_formats([])
        
        # Should return empty results
        assert results == {}
    
    def test_load_csv(self):
        """Test loading members from CSV."""
        members = self.create_sample_members()
        
        # Save first
        csv_path = self.storage.save_csv(members)
        
        # Load back
        loaded_members = self.storage.load_csv()
        
        assert len(loaded_members) == 3
        
        # Check first member
        john = next(m for m in loaded_members if m.name == "John Doe")
        assert john.affiliation == "MIT CSAIL"
        assert "machine learning" in john.research_interests
        assert john.is_recruiting_phd == "yes"
        assert len(john.searched_links) == 2
        assert "https://mit.edu/john" in john.searched_links
    
    def test_load_jsonl(self):
        """Test loading members from JSONL."""
        members = self.create_sample_members()
        
        # Save first
        jsonl_path = self.storage.save_jsonl(members)
        
        # Load back
        loaded_members = self.storage.load_jsonl()
        
        assert len(loaded_members) == 3
        
        # Check first member
        john = next(m for m in loaded_members if m.name == "John Doe")
        assert john.affiliation == "MIT CSAIL"
        assert "machine learning" in john.research_interests
        assert john.is_recruiting_phd == "yes"
        assert len(john.searched_links) == 2
        assert len(john.errors) == 0
        
        # Check member with errors
        bob = next(m for m in loaded_members if m.name == "Bob Wilson")
        assert len(bob.errors) == 1
        assert "Failed to extract information" in bob.errors[0]
    
    def test_load_nonexistent_file(self):
        """Test loading from nonexistent file."""
        with pytest.raises(FileNotFoundError):
            self.storage.load_csv("nonexistent.csv")
        
        with pytest.raises(FileNotFoundError):
            self.storage.load_jsonl("nonexistent.jsonl")
    
    def test_roundtrip_csv(self):
        """Test CSV save and load roundtrip."""
        original_members = self.create_sample_members()
        
        # Save and load
        self.storage.save_csv(original_members)
        loaded_members = self.storage.load_csv()
        
        # Compare
        assert len(loaded_members) == len(original_members)
        
        for orig, loaded in zip(original_members, loaded_members):
            assert orig.name == loaded.name
            assert orig.affiliation == loaded.affiliation
            assert orig.research_interests == loaded.research_interests
            assert orig.is_recruiting_phd == loaded.is_recruiting_phd
    
    def test_roundtrip_jsonl(self):
        """Test JSONL save and load roundtrip."""
        original_members = self.create_sample_members()
        
        # Save and load
        self.storage.save_jsonl(original_members)
        loaded_members = self.storage.load_jsonl()
        
        # Compare
        assert len(loaded_members) == len(original_members)
        
        for orig, loaded in zip(original_members, loaded_members):
            assert orig.name == loaded.name
            assert orig.affiliation == loaded.affiliation
            assert orig.research_interests == loaded.research_interests
            assert orig.is_recruiting_phd == loaded.is_recruiting_phd
            assert orig.searched_links == loaded.searched_links
            assert orig.errors == loaded.errors


class TestValidateOutputFiles:
    """Test cases for output file validation."""
    
    def setup_method(self):
        """Setup test environment."""
        self.temp_dir = tempfile.mkdtemp()
        
    def teardown_method(self):
        """Cleanup test environment."""
        shutil.rmtree(self.temp_dir)
    
    def create_valid_csv(self, path: str):
        """Create a valid CSV file for testing."""
        data = {
            'name': ['John Doe', 'Jane Smith'],
            'affiliation': ['MIT', 'Stanford'],
            'research_interests': ['AI, ML', 'NLP, DL'],
            'is_recruiting_phd': ['yes', 'no'],
            'ellis_profile': ['https://ellis.eu/john', 'https://ellis.eu/jane'],
            'searched_links': ['https://mit.edu/john', 'https://stanford.edu/jane']
        }
        df = pd.DataFrame(data)
        df.to_csv(path, index=False)
    
    def create_valid_jsonl(self, path: str):
        """Create a valid JSONL file for testing."""
        members = [
            {'name': 'John Doe', 'affiliation': 'MIT', 'research_interests': 'AI, ML'},
            {'name': 'Jane Smith', 'affiliation': 'Stanford', 'research_interests': 'NLP, DL'}
        ]
        
        with open(path, 'wb') as f:
            for member in members:
                f.write(orjson.dumps(member))
                f.write(b'\n')
    
    def test_validate_valid_files(self):
        """Test validation of valid files."""
        csv_path = Path(self.temp_dir) / "test.csv"
        jsonl_path = Path(self.temp_dir) / "test.jsonl"
        
        self.create_valid_csv(str(csv_path))
        self.create_valid_jsonl(str(jsonl_path))
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        assert results['csv_records'] == 2
        assert results['jsonl_records'] == 2
        assert len(results['errors']) == 0
        assert len(results['warnings']) == 0
    
    def test_validate_missing_files(self):
        """Test validation when files are missing."""
        csv_path = Path(self.temp_dir) / "missing.csv"
        jsonl_path = Path(self.temp_dir) / "missing.jsonl"
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        assert results['csv_records'] == 0
        assert results['jsonl_records'] == 0
        assert len(results['warnings']) == 2  # Both files missing
    
    def test_validate_invalid_csv(self):
        """Test validation of invalid CSV."""
        csv_path = Path(self.temp_dir) / "invalid.csv"
        jsonl_path = Path(self.temp_dir) / "test.jsonl"
        
        # Create CSV missing required columns
        data = {'wrong_column': ['value1', 'value2']}
        df = pd.DataFrame(data)
        df.to_csv(csv_path, index=False)
        
        self.create_valid_jsonl(str(jsonl_path))
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        assert len(results['errors']) > 0
        assert any('missing required columns' in error for error in results['errors'])
    
    def test_validate_invalid_jsonl(self):
        """Test validation of invalid JSONL."""
        csv_path = Path(self.temp_dir) / "test.csv"
        jsonl_path = Path(self.temp_dir) / "invalid.jsonl"
        
        self.create_valid_csv(str(csv_path))
        
        # Create invalid JSONL
        with open(jsonl_path, 'w') as f:
            f.write('{"name": "John"}\n')
            f.write('invalid json line\n')  # Invalid JSON
            f.write('{"missing_name": "value"}\n')  # Missing name field
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        assert len(results['errors']) >= 2  # Invalid JSON and missing name
    
    def test_validate_record_count_mismatch(self):
        """Test validation when record counts don't match."""
        csv_path = Path(self.temp_dir) / "test.csv"
        jsonl_path = Path(self.temp_dir) / "test.jsonl"
        
        # Create CSV with 2 records
        self.create_valid_csv(str(csv_path))
        
        # Create JSONL with 1 record
        with open(jsonl_path, 'wb') as f:
            f.write(orjson.dumps({'name': 'John Doe'}))
            f.write(b'\n')
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        assert results['csv_records'] == 2
        assert results['jsonl_records'] == 1
        assert len(results['warnings']) > 0
        assert any('Record count mismatch' in warning for warning in results['warnings'])


class TestConvenienceFunctions:
    """Test cases for convenience functions."""
    
    def setup_method(self):
        """Setup test environment."""
        self.temp_dir = tempfile.mkdtemp()
        
    def teardown_method(self):
        """Cleanup test environment."""
        shutil.rmtree(self.temp_dir)
    
    @pytest.mark.asyncio
    async def test_save_members_to_files(self):
        """Test convenience function for saving members."""
        members = [
            EnrichedMember(name="John Doe", research_interests="AI"),
            EnrichedMember(name="Jane Smith", research_interests="ML")
        ]
        
        results = await save_members_to_files(members, self.temp_dir)
        
        assert 'csv' in results
        assert 'jsonl' in results
        assert Path(results['csv']).exists()
        assert Path(results['jsonl']).exists()
    
    def test_load_members_from_csv(self):
        """Test convenience function for loading from CSV."""
        # Create test CSV
        csv_path = Path(self.temp_dir) / "test.csv"
        data = {
            'name': ['John Doe'],
            'affiliation': ['MIT'],
            'research_interests': ['AI'],
            'is_recruiting_phd': ['yes'],
            'ellis_profile': ['https://ellis.eu/john'],
            'searched_links': ['https://mit.edu/john']
        }
        df = pd.DataFrame(data)
        df.to_csv(csv_path, index=False)
        
        # Load using convenience function
        members = load_members_from_csv(str(csv_path))
        
        assert len(members) == 1
        assert members[0].name == "John Doe"
        assert members[0].affiliation == "MIT"
    
    def test_load_members_from_jsonl(self):
        """Test convenience function for loading from JSONL."""
        # Create test JSONL
        jsonl_path = Path(self.temp_dir) / "test.jsonl"
        member_data = {
            'name': 'John Doe',
            'affiliation': 'MIT',
            'research_interests': 'AI',
            'is_recruiting_phd': 'yes',
            'ellis_profile': 'https://ellis.eu/john',
            'searched_links': ['https://mit.edu/john'],
            'errors': []
        }
        
        with open(jsonl_path, 'wb') as f:
            f.write(orjson.dumps(member_data))
            f.write(b'\n')
        
        # Load using convenience function
        members = load_members_from_jsonl(str(jsonl_path))
        
        assert len(members) == 1
        assert members[0].name == "John Doe"
        assert members[0].affiliation == "MIT"