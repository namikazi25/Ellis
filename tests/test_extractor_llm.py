"""Tests for LLM-based content extraction."""

import pytest
from unittest.mock import MagicMock, patch
import orjson

from src.ellis_scraper.extractor import (
    DeepInfraClient, extract_member_information, validate_extraction_result,
    extract_snippets
)


class TestDeepInfraClient:
    """Test cases for enhanced DeepInfraClient."""
    
    def create_mock_openai_response(self, content: str) -> MagicMock:
        """Create mock OpenAI API response."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = content
        mock_response.usage.prompt_tokens = 100
        mock_response.usage.completion_tokens = 50
        return mock_response
    
    def test_is_available_with_api_key(self):
        """Test availability check with API key."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            
            client = DeepInfraClient()
            assert client.is_available() is True
    
    def test_is_available_without_api_key(self):
        """Test availability check without API key."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = None
            
            client = DeepInfraClient()
            assert client.is_available() is False
    
    def test_extract_information_json_response(self):
        """Test extraction with valid JSON response."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            mock_settings.deepinfra_model = "test-model"
            
            # Mock OpenAI client
            with patch('src.ellis_scraper.extractor.OpenAI') as mock_openai:
                mock_client = MagicMock()
                mock_openai.return_value = mock_client
                
                # Mock successful JSON response
                json_response = {
                    "research_interests": "machine learning, computer vision, NLP",
                    "is_recruiting_phd": "yes",
                    "affiliation": "MIT CSAIL"
                }
                mock_response = self.create_mock_openai_response(orjson.dumps(json_response).decode())
                mock_client.chat.completions.create.return_value = mock_response
                
                client = DeepInfraClient()
                result = client.extract_information("Test content about AI research")
                
                assert result['research_interests'] == "machine learning, computer vision, NLP"
                assert result['is_recruiting_phd'] == "yes"
                assert result['affiliation'] == "MIT CSAIL"
    
    def test_extract_information_json_in_markdown(self):
        """Test extraction with JSON wrapped in markdown."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            mock_settings.deepinfra_model = "test-model"
            
            with patch('src.ellis_scraper.extractor.OpenAI') as mock_openai:
                mock_client = MagicMock()
                mock_openai.return_value = mock_client
                
                # Mock JSON in markdown response
                json_data = {
                    "research_interests": "deep learning, robotics",
                    "is_recruiting_phd": "no",
                    "affiliation": "Stanford University"
                }
                markdown_response = f"```json\n{orjson.dumps(json_data).decode()}\n```"
                mock_response = self.create_mock_openai_response(markdown_response)
                mock_client.chat.completions.create.return_value = mock_response
                
                client = DeepInfraClient()
                result = client.extract_information("Test content")
                
                assert result['research_interests'] == "deep learning, robotics"
                assert result['is_recruiting_phd'] == "no"
                assert result['affiliation'] == "Stanford University"
    
    def test_extract_information_structured_text(self):
        """Test extraction with structured text response."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            mock_settings.deepinfra_model = "test-model"
            
            with patch('src.ellis_scraper.extractor.OpenAI') as mock_openai:
                mock_client = MagicMock()
                mock_openai.return_value = mock_client
                
                # Mock structured text response
                text_response = """
                Research Interests: natural language processing, machine translation
                Is Recruiting PhD: yes
                Affiliation: Carnegie Mellon University
                """
                mock_response = self.create_mock_openai_response(text_response)
                mock_client.chat.completions.create.return_value = mock_response
                
                client = DeepInfraClient()
                result = client.extract_information("Test content")
                
                assert "natural language processing" in result['research_interests']
                assert result['is_recruiting_phd'] == "yes"
                assert "Carnegie Mellon" in result['affiliation']
    
    def test_extract_information_with_sections(self):
        """Test extraction with section context."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            mock_settings.deepinfra_model = "test-model"
            
            with patch('src.ellis_scraper.extractor.OpenAI') as mock_openai:
                mock_client = MagicMock()
                mock_openai.return_value = mock_client
                
                json_response = {
                    "research_interests": "computer vision, deep learning",
                    "is_recruiting_phd": "unknown",
                    "affiliation": "Oxford University"
                }
                mock_response = self.create_mock_openai_response(orjson.dumps(json_response).decode())
                mock_client.chat.completions.create.return_value = mock_response
                
                client = DeepInfraClient()
                sections = {
                    'research': 'I work on computer vision and deep learning',
                    'about': 'Professor at Oxford University'
                }
                result = client.extract_information("Full content", sections)
                
                # Verify the prompt included sections
                call_args = mock_client.chat.completions.create.call_args
                user_message = call_args[1]['messages'][1]['content']
                assert 'IDENTIFIED SECTIONS' in user_message
                assert 'RESEARCH:' in user_message
                assert 'ABOUT:' in user_message
    
    def test_validate_and_clean_result(self):
        """Test result validation and cleaning."""
        client = DeepInfraClient()
        
        # Test with messy input
        raw_result = {
            'research_interests': '"machine learning, computer vision, nlp, deep learning, ai, robotics, optimization, neural networks, transformers, attention, generative models, supervised learning, unsupervised learning, reinforcement learning"',
            'is_recruiting_phd': 'YES',
            'affiliation': '"MIT Computer Science and Artificial Intelligence Laboratory"'
        }
        
        cleaned = client._validate_and_clean_result(raw_result)
        
        # Should remove quotes
        assert not cleaned['research_interests'].startswith('"')
        assert not cleaned['affiliation'].startswith('"')
        
        # Should normalize recruiting status
        assert cleaned['is_recruiting_phd'] == 'yes'
        
        # Should limit research interests to 12 terms
        interests_count = len(cleaned['research_interests'].split(','))
        assert interests_count <= 12
    
    def test_parse_text_response_enhanced(self):
        """Test enhanced text response parsing."""
        client = DeepInfraClient()
        
        response = """
        The researcher works on machine learning and computer vision.
        Research interests include deep learning and neural networks.
        Currently recruiting PhD students for fall 2024.
        Affiliated with Stanford University Computer Science Department.
        """
        
        result = client._parse_text_response_enhanced(response)
        
        assert 'deep learning' in result['research_interests']
        assert result['is_recruiting_phd'] == 'yes'
        assert 'Stanford' in result['affiliation']
    
    def test_extract_information_api_error(self):
        """Test handling of API errors."""
        with patch('src.ellis_scraper.extractor.settings') as mock_settings:
            mock_settings.deepinfra_api_key = "test-key"
            
            with patch('src.ellis_scraper.extractor.OpenAI') as mock_openai:
                mock_client = MagicMock()
                mock_openai.return_value = mock_client
                
                # Mock API error
                mock_client.chat.completions.create.side_effect = Exception("API Error")
                
                client = DeepInfraClient()
                
                with pytest.raises(Exception):
                    client.extract_information("Test content")


class TestExtractSnippets:
    """Test cases for HTML snippet extraction."""
    
    def test_extract_snippets_with_sections(self):
        """Test snippet extraction with identifiable sections."""
        html = """
        <html>
        <body>
            <h1>Dr. John Doe</h1>
            <h2>Research Interests</h2>
            <p>I work on machine learning and computer vision.</p>
            <h2>Open Positions</h2>
            <p>We are recruiting PhD students.</p>
            <h2>About</h2>
            <p>Professor at MIT CSAIL.</p>
        </body>
        </html>
        """
        
        full_text, sections = extract_snippets(html)
        
        assert 'Dr. John Doe' in full_text
        assert 'research' in sections
        assert 'positions' in sections
        assert 'about' in sections
        
        assert 'machine learning' in sections['research']
        assert 'recruiting PhD' in sections['positions']
        assert 'MIT CSAIL' in sections['about']
    
    def test_extract_snippets_clean_text(self):
        """Test that snippets are properly cleaned."""
        html = """
        <html>
        <head>
            <script>console.log('test');</script>
            <style>body { color: red; }</style>
        </head>
        <body>
            <h1>   John   Doe   </h1>
            <p>Research    interests    include    AI.</p>
        </body>
        </html>
        """
        
        full_text, sections = extract_snippets(html)
        
        # Should not contain script or style content
        assert 'console.log' not in full_text
        assert 'color: red' not in full_text
        
        # Should normalize whitespace
        assert 'John Doe' in full_text
        assert 'Research interests include AI' in full_text


class TestValidateExtractionResult:
    """Test cases for extraction result validation."""
    
    def test_validate_normal_result(self):
        """Test validation of normal result."""
        result = {
            'research_interests': 'machine learning, computer vision',
            'is_recruiting_phd': 'yes',
            'affiliation': 'MIT CSAIL'
        }
        
        validated = validate_extraction_result(result)
        
        assert validated['research_interests'] == 'machine learning, computer vision'
        assert validated['is_recruiting_phd'] == 'yes'
        assert validated['affiliation'] == 'MIT CSAIL'
    
    def test_validate_messy_result(self):
        """Test validation of messy result."""
        result = {
            'research_interests': '  machine learning;   computer vision  ',
            'is_recruiting_phd': 'YES',
            'affiliation': '  MIT CSAIL  '
        }
        
        validated = validate_extraction_result(result)
        
        # Should normalize separators and whitespace
        assert validated['research_interests'] == 'machine learning, computer vision'
        # Should normalize case
        assert validated['is_recruiting_phd'] == 'yes'
        # Should trim whitespace
        assert validated['affiliation'] == 'MIT CSAIL'
    
    def test_validate_invalid_recruiting_status(self):
        """Test validation with invalid recruiting status."""
        result = {
            'research_interests': 'AI',
            'is_recruiting_phd': 'maybe',
            'affiliation': 'MIT'
        }
        
        validated = validate_extraction_result(result)
        
        # Should default to unknown for invalid status
        assert validated['is_recruiting_phd'] == 'unknown'
    
    def test_validate_empty_fields(self):
        """Test validation with empty fields."""
        result = {
            'research_interests': '',
            'is_recruiting_phd': '',
            'affiliation': ''
        }
        
        validated = validate_extraction_result(result)
        
        assert validated['research_interests'] == ''
        assert validated['is_recruiting_phd'] == 'unknown'
        assert validated['affiliation'] == ''


class TestExtractMemberInformation:
    """Test cases for the main extraction function."""
    
    @pytest.mark.asyncio
    async def test_extract_with_llm_available(self):
        """Test extraction when LLM is available."""
        with patch('src.ellis_scraper.extractor.DeepInfraClient') as mock_client_class:
            mock_client = MagicMock()
            mock_client.is_available.return_value = True
            mock_client.extract_information.return_value = {
                'research_interests': 'AI, ML',
                'is_recruiting_phd': 'yes',
                'affiliation': 'MIT'
            }
            mock_client_class.return_value = mock_client
            
            content = "<html><body><h1>Test</h1><p>AI research</p></body></html>"
            result = await extract_member_information(content)
            
            assert result['research_interests'] == 'AI, ML'
            assert result['is_recruiting_phd'] == 'yes'
            assert result['affiliation'] == 'MIT'
            
            # Verify LLM was called with sections
            mock_client.extract_information.assert_called_once()
            call_args = mock_client.extract_information.call_args
            assert len(call_args[0]) == 2  # content and sections
    
    @pytest.mark.asyncio
    async def test_extract_with_llm_fallback(self):
        """Test extraction when LLM fails and falls back to rules."""
        with patch('src.ellis_scraper.extractor.DeepInfraClient') as mock_client_class:
            mock_client = MagicMock()
            mock_client.is_available.return_value = True
            mock_client.extract_information.side_effect = Exception("LLM Error")
            mock_client_class.return_value = mock_client
            
            with patch('src.ellis_scraper.extractor.RuleBasedExtractor') as mock_rule_class:
                mock_rule_extractor = MagicMock()
                mock_rule_extractor.extract_information.return_value = {
                    'research_interests': 'machine learning',
                    'is_recruiting_phd': 'unknown',
                    'affiliation': ''
                }
                mock_rule_class.return_value = mock_rule_extractor
                
                content = "<html><body><p>machine learning research</p></body></html>"
                result = await extract_member_information(content)
                
                assert result['research_interests'] == 'machine learning'
                # Verify fallback was used
                mock_rule_extractor.extract_information.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_extract_without_llm(self):
        """Test extraction when LLM is not available."""
        with patch('src.ellis_scraper.extractor.DeepInfraClient') as mock_client_class:
            mock_client = MagicMock()
            mock_client.is_available.return_value = False
            mock_client_class.return_value = mock_client
            
            with patch('src.ellis_scraper.extractor.RuleBasedExtractor') as mock_rule_class:
                mock_rule_extractor = MagicMock()
                mock_rule_extractor.extract_information.return_value = {
                    'research_interests': 'computer vision',
                    'is_recruiting_phd': 'unknown',
                    'affiliation': ''
                }
                mock_rule_class.return_value = mock_rule_extractor
                
                content = "<html><body><p>computer vision research</p></body></html>"
                result = await extract_member_information(content)
                
                assert result['research_interests'] == 'computer vision'
                # Verify LLM was not called
                mock_client.extract_information.assert_not_called()
                # Verify rule-based was used
                mock_rule_extractor.extract_information.assert_called_once()