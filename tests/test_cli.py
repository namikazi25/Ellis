"""Tests for command-line interface."""

import pytest
import tempfile
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from typer.testing import CliRunner

from src.ellis_scraper.cli import app
from src.ellis_scraper.models import Member, EnrichedMember


class TestCLI:
    """Test cases for CLI commands."""
    
    def setup_method(self):
        """Setup test environment."""
        self.runner = CliRunner()
        self.temp_dir = tempfile.mkdtemp()
        
    def teardown_method(self):
        """Cleanup test environment."""
        shutil.rmtree(self.temp_dir)
    
    def create_sample_members(self) -> list[Member]:
        """Create sample members for testing."""
        return [
            Member(name="John Doe", ellis_profile="https://ellis.eu/john"),
            Member(name="Jane Smith", ellis_profile="https://ellis.eu/jane")
        ]
    
    def create_sample_enriched_members(self) -> list[EnrichedMember]:
        """Create sample enriched members for testing."""
        return [
            EnrichedMember(
                name="John Doe",
                affiliation="MIT",
                research_interests="AI, ML",
                is_recruiting_phd="yes"
            ),
            EnrichedMember(
                name="Jane Smith",
                affiliation="Stanford",
                research_interests="NLP, DL",
                is_recruiting_phd="no"
            )
        ]
    
    def test_run_command_help(self):
        """Test run command help."""
        result = self.runner.invoke(app, ["run", "--help"])
        assert result.exit_code == 0
        assert "Run the ELLIS members scraper" in result.stdout
        assert "--max-members" in result.stdout
    
    @patch('src.ellis_scraper.cli.run_pipeline')
    @patch('src.ellis_scraper.cli.save_members_to_files')
    def test_run_command_success(self, mock_save, mock_pipeline):
        """Test successful run command."""
        # Setup mocks
        mock_pipeline.return_value = self.create_sample_enriched_members()
        mock_save.return_value = {
            'csv': f'{self.temp_dir}/ellis_members.csv',
            'jsonl': f'{self.temp_dir}/ellis_members.jsonl'
        }
        
        result = self.runner.invoke(app, [
            "run",
            "--max-members", "10",
            "--output-dir", self.temp_dir
        ])
        
        assert result.exit_code == 0
        assert "ELLIS Members Intelligence Scraper" in result.stdout
        assert "Scraping completed successfully" in result.stdout
        
        # Verify pipeline was called with correct parameters
        mock_pipeline.assert_called_once_with(
            max_members=10,
            only_names=None,
            keywords=None
        )
    
    @patch('src.ellis_scraper.cli.run_pipeline')
    def test_run_command_with_filters(self, mock_pipeline):
        """Test run command with name filter and keywords."""
        mock_pipeline.return_value = self.create_sample_enriched_members()
        
        with patch('src.ellis_scraper.cli.save_members_to_files') as mock_save:
            mock_save.return_value = {'csv': 'test.csv', 'jsonl': 'test.jsonl'}
            
            result = self.runner.invoke(app, [
                "run",
                "--max-members", "5",
                "--only-names", ".*Doe.*",
                "--keywords", "AI,ML",
                "--output-dir", self.temp_dir
            ])
            
            assert result.exit_code == 0
            
            # Verify pipeline was called with filters
            mock_pipeline.assert_called_once_with(
                max_members=5,
                only_names=".*Doe.*",
                keywords="AI,ML"
            )
    
    @patch('src.ellis_scraper.cli.run_pipeline')
    def test_run_command_pipeline_error(self, mock_pipeline):
        """Test run command when pipeline fails."""
        mock_pipeline.side_effect = Exception("Pipeline failed")
        
        result = self.runner.invoke(app, [
            "run",
            "--max-members", "10",
            "--output-dir", self.temp_dir
        ])
        
        assert result.exit_code == 1
        assert "Error: Pipeline failed" in result.stdout
    
    @patch('src.ellis_scraper.cli.scrape_ellis_members')
    def test_dry_run_command(self, mock_scrape):
        """Test dry-run command."""
        mock_scrape.return_value = self.create_sample_members()
        
        result = self.runner.invoke(app, ["dry-run", "--max-members", "5"])
        
        assert result.exit_code == 0
        assert "ELLIS Members Dry Run" in result.stdout
        assert "John Doe" in result.stdout
        assert "Jane Smith" in result.stdout
        
        mock_scrape.assert_called_once_with(5)
    
    @patch('src.ellis_scraper.cli.scrape_ellis_members')
    def test_dry_run_command_error(self, mock_scrape):
        """Test dry-run command when scraping fails."""
        mock_scrape.side_effect = Exception("Scraping failed")
        
        result = self.runner.invoke(app, ["dry-run"])
        
        assert result.exit_code == 1
        assert "Error: Scraping failed" in result.stdout
    
    def test_validate_command_missing_files(self):
        """Test validate command with missing files."""
        result = self.runner.invoke(app, [
            "validate",
            "--output-dir", self.temp_dir
        ])
        
        assert result.exit_code == 1
        assert "No output files found" in result.stdout
    
    def test_validate_command_with_files(self):
        """Test validate command with existing files."""
        # Create test files
        csv_path = Path(self.temp_dir) / "ellis_members.csv"
        jsonl_path = Path(self.temp_dir) / "ellis_members.jsonl"
        
        # Create minimal valid CSV
        csv_path.write_text("name,affiliation,research_interests,is_recruiting_phd\nJohn Doe,MIT,AI,yes\n")
        
        # Create minimal valid JSONL
        jsonl_path.write_text('{"name": "John Doe", "affiliation": "MIT"}\n')
        
        result = self.runner.invoke(app, [
            "validate",
            "--output-dir", self.temp_dir
        ])
        
        assert result.exit_code == 0
        assert "Validation Results" in result.stdout
        assert "CSV Records" in result.stdout
        assert "JSONL Records" in result.stdout
    
    @patch('src.ellis_scraper.cli.validate_output_files')
    def test_validate_command_with_errors(self, mock_validate):
        """Test validate command when validation finds errors."""
        mock_validate.return_value = {
            'csv_records': 1,
            'jsonl_records': 1,
            'errors': ['Test error'],
            'warnings': []
        }
        
        # Create dummy files
        csv_path = Path(self.temp_dir) / "ellis_members.csv"
        jsonl_path = Path(self.temp_dir) / "ellis_members.jsonl"
        csv_path.touch()
        jsonl_path.touch()
        
        result = self.runner.invoke(app, [
            "validate",
            "--output-dir", self.temp_dir
        ])
        
        assert result.exit_code == 1
        assert "Validation failed" in result.stdout
        assert "Test error" in result.stdout
    
    def test_app_help(self):
        """Test main app help."""
        result = self.runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "ELLIS Members Intelligence Scraper" in result.stdout
        assert "run" in result.stdout
        assert "dry-run" in result.stdout
        assert "validate" in result.stdout
    
    def test_verbose_logging(self):
        """Test verbose logging option."""
        with patch('src.ellis_scraper.cli.scrape_ellis_members') as mock_scrape:
            mock_scrape.return_value = []
            
            result = self.runner.invoke(app, [
                "dry-run",
                "--verbose"
            ])
            
            # Should not crash with verbose logging
            assert result.exit_code == 0
    
    @patch('src.ellis_scraper.cli.run_pipeline')
    @patch('src.ellis_scraper.cli.save_members_to_files')
    def test_configuration_display(self, mock_save, mock_pipeline):
        """Test that configuration is displayed correctly."""
        mock_pipeline.return_value = []
        mock_save.return_value = {}
        
        with patch('src.ellis_scraper.cli.settings') as mock_settings:
            mock_settings.brave_api_key = "test_key"
            mock_settings.deepinfra_api_key = None
            mock_settings.max_concurrency = 6
            mock_settings.request_delay_seconds = 0.6
            
            result = self.runner.invoke(app, [
                "run",
                "--max-members", "1",
                "--output-dir", self.temp_dir
            ])
            
            assert "Configuration:" in result.stdout
            assert "Brave Search API: ✓ Available" in result.stdout
            assert "DeepInfra LLM API: ✗ Not configured" in result.stdout
            assert "Max Concurrency: 6" in result.stdout


class TestCLIIntegration:
    """Integration tests for CLI."""
    
    def test_main_function_exists(self):
        """Test that main function exists and is callable."""
        from src.ellis_scraper.cli import main
        assert callable(main)
    
    def test_main_module_execution(self):
        """Test that __main__.py exists and imports correctly."""
        from src.ellis_scraper import __main__
        assert hasattr(__main__, '__file__')
    
    def test_typer_app_configuration(self):
        """Test that Typer app is configured correctly."""
        assert app.info.name == "ellis-scraper"
        assert "ELLIS Members Intelligence Scraper" in app.info.help
        
        # Check that commands are registered
        command_names = [cmd.name for cmd in app.registered_commands.values()]
        assert "run" in command_names
        assert "dry-run" in command_names
        assert "validate" in command_names


class TestCLIErrorHandling:
    """Test CLI error handling scenarios."""
    
    def setup_method(self):
        """Setup test environment."""
        self.runner = CliRunner()
    
    def test_keyboard_interrupt_handling(self):
        """Test handling of keyboard interrupt."""
        with patch('src.ellis_scraper.cli.scrape_ellis_members') as mock_scrape:
            mock_scrape.side_effect = KeyboardInterrupt()
            
            result = self.runner.invoke(app, ["dry-run"])
            
            assert result.exit_code == 1
            assert "interrupted by user" in result.stdout
    
    @patch('src.ellis_scraper.cli.run_pipeline')
    def test_pipeline_keyboard_interrupt(self, mock_pipeline):
        """Test handling of keyboard interrupt during pipeline."""
        mock_pipeline.side_effect = KeyboardInterrupt()
        
        result = self.runner.invoke(app, ["run", "--max-members", "1"])
        
        assert result.exit_code == 1
        assert "interrupted by user" in result.stdout
    
    def test_invalid_regex_pattern(self):
        """Test handling of invalid regex pattern."""
        with patch('src.ellis_scraper.cli.run_pipeline') as mock_pipeline:
            # Simulate regex error in pipeline
            mock_pipeline.side_effect = Exception("Invalid regex pattern")
            
            result = self.runner.invoke(app, [
                "run",
                "--max-members", "1",
                "--only-names", "[invalid"
            ])
            
            assert result.exit_code == 1
            assert "Error:" in result.stdout