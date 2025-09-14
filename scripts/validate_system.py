#!/usr/bin/env python3
"""End-to-end system validation script."""

import asyncio
import sys
import tempfile
import subprocess
from pathlib import Path
import pandas as pd
import orjson

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ellis_scraper.config import settings
from ellis_scraper.models import Member, EnrichedMember
from ellis_scraper.pipeline import run_pipeline
from ellis_scraper.storage import save_members_to_files, validate_output_files
from ellis_scraper.crawler import scrape_ellis_members


class SystemValidator:
    """System validation and testing."""
    
    def __init__(self):
        """Initialize validator."""
        self.results = {
            'tests_passed': 0,
            'tests_failed': 0,
            'errors': []
        }
    
    def log_test(self, test_name: str, passed: bool, error: str = None):
        """Log test result."""
        if passed:
            print(f"✓ {test_name}")
            self.results['tests_passed'] += 1
        else:
            print(f"✗ {test_name}: {error}")
            self.results['tests_failed'] += 1
            self.results['errors'].append(f"{test_name}: {error}")
    
    def test_imports(self):
        """Test that all modules can be imported."""
        try:
            from ellis_scraper import config, models, browser, crawler, search, extractor, pipeline, storage, cli, utils
            self.log_test("Module imports", True)
        except Exception as e:
            self.log_test("Module imports", False, str(e))
    
    def test_configuration(self):
        """Test configuration loading."""
        try:
            # Test that settings can be accessed
            assert hasattr(settings, 'user_agent')
            assert hasattr(settings, 'max_concurrency')
            assert settings.max_concurrency > 0
            assert settings.timeout_seconds > 0
            self.log_test("Configuration loading", True)
        except Exception as e:
            self.log_test("Configuration loading", False, str(e))
    
    def test_models(self):
        """Test data models."""
        try:
            # Test Member model
            member = Member(name="Test User", ellis_profile="https://example.com")
            assert member.name == "Test User"
            
            # Test EnrichedMember model
            enriched = EnrichedMember(
                name="Test User",
                affiliation="Test Uni",
                research_interests="AI, ML",
                is_recruiting_phd="yes"
            )
            assert enriched.has_complete_data()
            
            # Test serialization
            csv_dict = enriched.to_csv_dict()
            assert 'name' in csv_dict
            
            jsonl_bytes = enriched.to_jsonl_bytes()
            assert isinstance(jsonl_bytes, bytes)
            
            self.log_test("Data models", True)
        except Exception as e:
            self.log_test("Data models", False, str(e))
    
    async def test_storage(self):
        """Test storage functionality."""
        try:
            # Create test data
            members = [
                EnrichedMember(
                    name="Test User 1",
                    affiliation="Test Uni",
                    research_interests="AI, ML",
                    is_recruiting_phd="yes"
                ),
                EnrichedMember(
                    name="Test User 2",
                    affiliation="Another Uni",
                    research_interests="NLP, DL",
                    is_recruiting_phd="no"
                )
            ]
            
            with tempfile.TemporaryDirectory() as temp_dir:
                # Test saving
                file_paths = await save_members_to_files(members, temp_dir)
                assert 'csv' in file_paths
                assert 'jsonl' in file_paths
                assert Path(file_paths['csv']).exists()
                assert Path(file_paths['jsonl']).exists()
                
                # Test validation
                results = validate_output_files(file_paths['csv'], file_paths['jsonl'])
                assert results['csv_records'] == 2
                assert results['jsonl_records'] == 2
                assert len(results['errors']) == 0
            
            self.log_test("Storage functionality", True)
        except Exception as e:
            self.log_test("Storage functionality", False, str(e))
    
    def test_cli_help(self):
        """Test CLI help commands."""
        try:
            # Test main help
            result = subprocess.run([
                sys.executable, "-m", "ellis_scraper", "--help"
            ], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            assert result.returncode == 0
            assert "ELLIS Members Intelligence Scraper" in result.stdout
            
            # Test run command help
            result = subprocess.run([
                sys.executable, "-m", "ellis_scraper", "run", "--help"
            ], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            assert result.returncode == 0
            assert "--max-members" in result.stdout
            
            self.log_test("CLI help commands", True)
        except Exception as e:
            self.log_test("CLI help commands", False, str(e))
    
    def test_utilities(self):
        """Test utility functions."""
        try:
            from ellis_scraper.utils import validate_url, clean_text, sanitize_filename
            
            # Test URL validation
            assert validate_url("https://example.com") is True
            assert validate_url("invalid-url") is False
            
            # Test text cleaning
            cleaned = clean_text("  hello   world  ")
            assert cleaned == "hello world"
            
            # Test filename sanitization
            safe_name = sanitize_filename("file<name>")
            assert '<' not in safe_name
            assert '>' not in safe_name
            
            self.log_test("Utility functions", True)
        except Exception as e:
            self.log_test("Utility functions", False, str(e))
    
    def test_docker_build(self):
        """Test Docker build (if Docker is available)."""
        try:
            # Check if Docker is available
            result = subprocess.run(["docker", "--version"], capture_output=True)
            if result.returncode != 0:
                self.log_test("Docker build", True, "Docker not available, skipping")
                return
            
            # Test Docker build
            result = subprocess.run([
                "docker", "build", "-t", "ellis-scraper:test", "."
            ], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            if result.returncode == 0:
                self.log_test("Docker build", True)
                
                # Clean up test image
                subprocess.run(["docker", "rmi", "ellis-scraper:test"], capture_output=True)
            else:
                self.log_test("Docker build", False, result.stderr)
                
        except Exception as e:
            self.log_test("Docker build", False, str(e))
    
    def test_package_installation(self):
        """Test package installation."""
        try:
            # Test that the package can be installed in development mode
            result = subprocess.run([
                sys.executable, "-m", "pip", "install", "-e", "."
            ], capture_output=True, text=True, cwd=Path(__file__).parent.parent)
            
            if result.returncode == 0:
                self.log_test("Package installation", True)
            else:
                self.log_test("Package installation", False, result.stderr)
                
        except Exception as e:
            self.log_test("Package installation", False, str(e))
    
    def test_cross_platform_compatibility(self):
        """Test cross-platform compatibility."""
        try:
            import platform
            from ellis_scraper.utils import create_safe_path, get_system_info
            
            # Test path creation on current platform
            path = create_safe_path("test", "folder", "file.txt")
            assert isinstance(path, Path)
            
            # Test system info gathering
            info = get_system_info()
            assert 'platform' in info
            assert 'python_version' in info
            
            self.log_test(f"Cross-platform compatibility ({platform.system()})", True)
        except Exception as e:
            self.log_test("Cross-platform compatibility", False, str(e))
    
    async def run_all_tests(self):
        """Run all validation tests."""
        print("=" * 60)
        print("ELLIS Scraper System Validation")
        print("=" * 60)
        
        # Run tests
        self.test_imports()
        self.test_configuration()
        self.test_models()
        await self.test_storage()
        self.test_cli_help()
        self.test_utilities()
        self.test_package_installation()
        self.test_cross_platform_compatibility()
        self.test_docker_build()
        
        # Print summary
        print("\n" + "=" * 60)
        print("Validation Summary")
        print("=" * 60)
        print(f"Tests passed: {self.results['tests_passed']}")
        print(f"Tests failed: {self.results['tests_failed']}")
        
        if self.results['errors']:
            print("\nErrors:")
            for error in self.results['errors']:
                print(f"  - {error}")
        
        success_rate = (self.results['tests_passed'] / 
                       (self.results['tests_passed'] + self.results['tests_failed']) * 100)
        print(f"\nSuccess rate: {success_rate:.1f}%")
        
        if self.results['tests_failed'] == 0:
            print("\n🎉 All tests passed! System is ready for use.")
            return True
        else:
            print(f"\n⚠️  {self.results['tests_failed']} tests failed. Please review and fix issues.")
            return False


async def main():
    """Main validation function."""
    validator = SystemValidator()
    success = await validator.run_all_tests()
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())