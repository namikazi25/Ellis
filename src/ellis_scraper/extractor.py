"""Content extraction with LLM and rule-based approaches."""

import re
import logging
from typing import Dict, Optional, Tuple
import httpx
from bs4 import BeautifulSoup
from openai import OpenAI
import orjson
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import settings

logger = logging.getLogger(__name__)


class DeepInfraClient:
    """Enhanced client for DeepInfra LLM API using OpenAI interface."""
    
    def __init__(self):
        """Initialize the DeepInfra client."""
        self.client = None
        if settings.deepinfra_api_key:
            self.client = OpenAI(
                api_key=settings.deepinfra_api_key,
                base_url="https://api.deepinfra.com/v1/openai"
            )
    
    def is_available(self) -> bool:
        """Check if the LLM client is available."""
        return self.client is not None
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    def extract_information(self, content: str, sections: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Extract structured information using Gemma 3 via DeepInfra.
        
        Args:
            content: The text content to analyze
            sections: Optional dictionary of identified sections
            
        Returns:
            Dictionary with extracted information
        """
        if not self.client:
            raise ValueError("DeepInfra client not available")
        
        # Create enhanced prompt with sections if available
        user_prompt = self._create_enhanced_prompt(content, sections)
        
        try:
            chat_completion = self.client.chat.completions.create(
                model=settings.deepinfra_model,
                messages=[
                    {"role": "system", "content": self._get_system_prompt()},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.2,
                max_tokens=800,  # Increased for better responses
                top_p=0.9,
                frequency_penalty=0.1
            )
            
            response_content = chat_completion.choices[0].message.content
            logger.info(f"LLM tokens used: {chat_completion.usage.prompt_tokens} prompt, {chat_completion.usage.completion_tokens} completion")
            
            # Parse response with multiple strategies
            return self._parse_llm_response(response_content)
                
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
            raise
    
    def _get_system_prompt(self) -> str:
        """Get the system prompt for the LLM."""
        return """You are an expert information extraction assistant specializing in academic profiles. 
Your task is to extract specific information about researchers from their web pages.

Guidelines:
- Be precise and conservative in your extractions
- Only extract information that is clearly stated
- Use "unknown" when information is ambiguous or missing
- Keep research interests concise and relevant
- Focus on academic/professional content

Return your response as valid JSON only."""
    
    def _create_enhanced_prompt(self, content: str, sections: Optional[Dict[str, str]] = None) -> str:
        """Create an enhanced prompt with structured content.
        
        Args:
            content: Full text content
            sections: Optional identified sections
            
        Returns:
            Enhanced prompt string
        """
        # Limit content length for token efficiency
        content_preview = content[:3000] if len(content) > 3000 else content
        
        prompt = f"""Extract the following information from this researcher's webpage:

REQUIRED OUTPUT FORMAT (JSON):
{{
    "research_interests": "comma-separated list of ≤12 specific research areas/topics",
    "is_recruiting_phd": "yes|no|unknown (only 'yes' if explicitly recruiting, 'no' if explicitly not recruiting)",
    "affiliation": "university/institution name and department if clearly stated"
}}

CONTENT TO ANALYZE:
{content_preview}"""
        
        # Add sections if available for better context
        if sections:
            prompt += "\n\nIDENTIFIED SECTIONS:"
            for section_name, section_content in sections.items():
                if section_content and len(section_content) > 10:
                    # Limit section content
                    section_preview = section_content[:500] if len(section_content) > 500 else section_content
                    prompt += f"\n\n{section_name.upper()}: {section_preview}"
        
        prompt += "\n\nExtract the information and return ONLY the JSON response:"
        
        return prompt
    
    def _parse_llm_response(self, response: str) -> Dict[str, str]:
        """Parse LLM response with multiple fallback strategies.
        
        Args:
            response: Raw LLM response
            
        Returns:
            Parsed information dictionary
        """
        # Strategy 1: Try direct JSON parsing
        json_result = self._try_json_parsing(response)
        if json_result:
            return self._validate_and_clean_result(json_result)
        
        # Strategy 2: Extract JSON from text
        json_result = self._extract_json_from_text(response)
        if json_result:
            return self._validate_and_clean_result(json_result)
        
        # Strategy 3: Parse structured text
        text_result = self._parse_structured_text(response)
        if text_result:
            return self._validate_and_clean_result(text_result)
        
        # Strategy 4: Fallback text parsing
        logger.warning(f"Using fallback parsing for LLM response: {response[:200]}...")
        return self._parse_text_response_enhanced(response)
    
    def _try_json_parsing(self, response: str) -> Optional[Dict[str, str]]:
        """Try to parse response as direct JSON."""
        try:
            # Clean response
            cleaned = response.strip()
            if cleaned.startswith('```json'):
                cleaned = cleaned[7:]
            if cleaned.endswith('```'):
                cleaned = cleaned[:-3]
            cleaned = cleaned.strip()
            
            return orjson.loads(cleaned)
        except (orjson.JSONDecodeError, ValueError):
            return None
    
    def _extract_json_from_text(self, response: str) -> Optional[Dict[str, str]]:
        """Extract JSON object from text response."""
        import re
        
        # Look for JSON-like patterns
        json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
        matches = re.findall(json_pattern, response, re.DOTALL)
        
        for match in matches:
            try:
                return orjson.loads(match)
            except (orjson.JSONDecodeError, ValueError):
                continue
        
        return None
    
    def _parse_structured_text(self, response: str) -> Optional[Dict[str, str]]:
        """Parse structured text response."""
        result = {}
        lines = response.split('\n')
        
        for line in lines:
            line = line.strip()
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip().lower().replace(' ', '_').replace('"', '')
                value = value.strip().strip('"').strip("'")
                
                if 'research' in key or 'interest' in key:
                    result['research_interests'] = value
                elif 'recruiting' in key or 'phd' in key:
                    result['is_recruiting_phd'] = value.lower()
                elif 'affiliation' in key or 'university' in key or 'institution' in key:
                    result['affiliation'] = value
        
        # Return only if we got at least one field
        return result if result else None
    
    def _parse_text_response_enhanced(self, response: str) -> Dict[str, str]:
        """Enhanced fallback text parsing."""
        result = {
            'research_interests': '',
            'is_recruiting_phd': 'unknown',
            'affiliation': ''
        }
        
        response_lower = response.lower()
        
        # Extract research interests
        interest_keywords = ['research', 'interest', 'focus', 'work', 'area']
        for keyword in interest_keywords:
            if keyword in response_lower:
                # Find the line containing the keyword
                lines = response.split('\n')
                for line in lines:
                    if keyword in line.lower() and ':' in line:
                        interests = line.split(':', 1)[1].strip()
                        if interests and len(interests) > 5:
                            result['research_interests'] = interests[:200]  # Limit length
                            break
                if result['research_interests']:
                    break
        
        # Extract recruiting status
        if any(phrase in response_lower for phrase in ['recruiting phd', 'phd position', 'phd opening', 'accepting students']):
            result['is_recruiting_phd'] = 'yes'
        elif any(phrase in response_lower for phrase in ['not recruiting', 'no positions', 'not accepting']):
            result['is_recruiting_phd'] = 'no'
        
        # Extract affiliation
        affiliation_keywords = ['university', 'institute', 'college', 'affiliation']
        for keyword in affiliation_keywords:
            if keyword in response_lower:
                lines = response.split('\n')
                for line in lines:
                    if keyword in line.lower():
                        # Try to extract institution name
                        if ':' in line:
                            affiliation = line.split(':', 1)[1].strip()
                        else:
                            affiliation = line.strip()
                        
                        if affiliation and len(affiliation) > 3:
                            result['affiliation'] = affiliation[:100]  # Limit length
                            break
                if result['affiliation']:
                    break
        
        return result
    
    def _validate_and_clean_result(self, result: Dict[str, str]) -> Dict[str, str]:
        """Validate and clean extracted result.
        
        Args:
            result: Raw extracted result
            
        Returns:
            Cleaned and validated result
        """
        cleaned = {
            'research_interests': '',
            'is_recruiting_phd': 'unknown',
            'affiliation': ''
        }
        
        # Clean research interests
        if 'research_interests' in result and result['research_interests']:
            interests = str(result['research_interests']).strip()
            # Remove quotes and clean up
            interests = interests.strip('"').strip("'")
            # Limit to 12 terms
            if ',' in interests:
                terms = [term.strip() for term in interests.split(',')]
                terms = [term for term in terms if term and len(term) > 2][:12]
                interests = ', '.join(terms)
            cleaned['research_interests'] = interests[:300]  # Reasonable length limit
        
        # Clean recruiting status
        if 'is_recruiting_phd' in result and result['is_recruiting_phd']:
            status = str(result['is_recruiting_phd']).lower().strip()
            if 'yes' in status:
                cleaned['is_recruiting_phd'] = 'yes'
            elif 'no' in status:
                cleaned['is_recruiting_phd'] = 'no'
            else:
                cleaned['is_recruiting_phd'] = 'unknown'
        
        # Clean affiliation
        if 'affiliation' in result and result['affiliation']:
            affiliation = str(result['affiliation']).strip()
            affiliation = affiliation.strip('"').strip("'")
            cleaned['affiliation'] = affiliation[:150]  # Reasonable length limit
        
        return cleaned


class RuleBasedExtractor:
    """Rule-based fallback extractor using keyword matching and regex."""
    
    # Predefined research interest keywords
    RESEARCH_KEYWORDS = [
        'multimodal', 'vision', 'language', 'nlp', 'interpretability', 
        'causal', 'safety', 'robustness', 'misinformation', 'graph', 
        'agent', 'reinforcement', 'health', 'climate', 'robotics', 
        'optimization', 'machine learning', 'deep learning', 'ai',
        'computer vision', 'natural language processing', 'neural networks',
        'transformer', 'attention', 'generative', 'supervised', 'unsupervised'
    ]
    
    # PhD recruitment patterns
    PHD_PATTERNS = [
        r'phd\s+positions?',
        r'phd\s+openings?',
        r'phd\s+vacancies',
        r'recruiting\s+phd',
        r'prospective\s+students?',
        r'graduate\s+positions?',
        r'doctoral\s+positions?',
        r'open\s+positions?.*phd',
        r'join\s+us.*phd',
        r'we\s+are\s+hiring.*phd'
    ]
    
    # Affiliation patterns
    AFFILIATION_PATTERNS = [
        r'university\s+of\s+\w+',
        r'\w+\s+university',
        r'universität\s+\w+',
        r'université\s+\w+',
        r'\w+\s+polytechnic',
        r'\w+\s+institute',
        r'epfl',
        r'eth\s+zurich',
        r'tu\s+\w+',
        r'mit\s+csail',
        r'stanford\s+university',
        r'carnegie\s+mellon'
    ]
    
    def extract_information(self, content: str, sections: Dict[str, str]) -> Dict[str, str]:
        """Extract information using rule-based approaches.
        
        Args:
            content: Full text content
            sections: Dictionary of identified sections
            
        Returns:
            Dictionary with extracted information
        """
        content_lower = content.lower()
        
        return {
            'research_interests': self._extract_research_interests(content_lower, sections),
            'is_recruiting_phd': self._extract_recruiting_status(content_lower, sections),
            'affiliation': self._extract_affiliation(content_lower, sections)
        }
    
    def _extract_research_interests(self, content: str, sections: Dict[str, str]) -> str:
        """Extract research interests using keyword matching."""
        found_interests = []
        
        # Check research-specific sections first
        research_sections = ['research', 'interests', 'about']
        for section_name in research_sections:
            if section_name in sections:
                section_content = sections[section_name].lower()
                for keyword in self.RESEARCH_KEYWORDS:
                    if keyword in section_content and keyword not in found_interests:
                        found_interests.append(keyword)
        
        # If not enough found, check full content
        if len(found_interests) < 3:
            for keyword in self.RESEARCH_KEYWORDS:
                if keyword in content and keyword not in found_interests:
                    found_interests.append(keyword)
        
        # Limit to 12 terms
        found_interests = found_interests[:12]
        return ', '.join(found_interests) if found_interests else ''
    
    def _extract_recruiting_status(self, content: str, sections: Dict[str, str]) -> str:
        """Extract PhD recruiting status using regex patterns."""
        # Check recruitment-specific sections first
        recruitment_sections = ['positions', 'openings', 'join', 'phd', 'vacancies']
        for section_name in recruitment_sections:
            if section_name in sections:
                section_content = sections[section_name].lower()
                for pattern in self.PHD_PATTERNS:
                    if re.search(pattern, section_content, re.IGNORECASE):
                        return 'yes'
        
        # Check full content
        for pattern in self.PHD_PATTERNS:
            if re.search(pattern, content, re.IGNORECASE):
                return 'yes'
        
        return 'unknown'
    
    def _extract_affiliation(self, content: str, sections: Dict[str, str]) -> str:
        """Extract affiliation using pattern matching."""
        # Check about/affiliation sections first
        affiliation_sections = ['about', 'affiliation', 'contact']
        for section_name in affiliation_sections:
            if section_name in sections:
                section_content = sections[section_name]
                for pattern in self.AFFILIATION_PATTERNS:
                    match = re.search(pattern, section_content, re.IGNORECASE)
                    if match:
                        return match.group(0).strip()
        
        # Check first few lines of content
        lines = content.split('\n')[:10]  # First 10 lines
        for line in lines:
            for pattern in self.AFFILIATION_PATTERNS:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    return match.group(0).strip()
        
        return ''


# HTTP client functionality moved to http_client.py
from .http_client import HTTPClient
from .cache import response_cache, extraction_cache


def extract_snippets(html: str) -> Tuple[str, Dict[str, str]]:
    """Extract text content and identify relevant sections.
    
    Args:
        html: HTML content
        
    Returns:
        Tuple of (full_text, sections_dict)
    """
    soup = BeautifulSoup(html, 'html.parser')
    
    # Remove script and style elements
    for script in soup(["script", "style"]):
        script.decompose()
    
    # Get full text
    full_text = soup.get_text()
    
    # Clean up text
    lines = (line.strip() for line in full_text.splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    full_text = ' '.join(chunk for chunk in chunks if chunk)
    
    # Identify sections by headings
    sections = {}
    section_keywords = {
        'research': ['research', 'interests', 'focus'],
        'positions': ['positions', 'openings', 'vacancies', 'opportunities'],
        'join': ['join us', 'join our', 'contact'],
        'phd': ['phd', 'doctoral', 'graduate'],
        'about': ['about', 'bio', 'biography'],
        'affiliation': ['affiliation', 'institution', 'university']
    }
    
    # Find headings and extract nearby content
    headings = soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
    for heading in headings:
        heading_text = heading.get_text().lower().strip()
        
        # Check if heading matches any section keywords
        for section_name, keywords in section_keywords.items():
            if any(keyword in heading_text for keyword in keywords):
                # Extract content after this heading
                content_parts = []
                next_element = heading.next_sibling
                
                # Collect content until next heading or end
                while next_element and len(content_parts) < 5:  # Limit to avoid too much content
                    if hasattr(next_element, 'name'):
                        if next_element.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                            break
                        if next_element.name in ['p', 'div', 'li']:
                            text = next_element.get_text().strip()
                            if text:
                                content_parts.append(text)
                    next_element = next_element.next_sibling
                
                if content_parts:
                    sections[section_name] = ' '.join(content_parts)
                break
    
    return full_text, sections


async def extract_member_information(content: str) -> Dict[str, str]:
    """Extract member information using enhanced LLM or rule-based fallback.
    
    Args:
        content: HTML or text content to analyze
        
    Returns:
        Dictionary with extracted information
    """
    # Extract text and sections
    full_text, sections = extract_snippets(content)
    
    # Try LLM extraction first if available
    deepinfra_client = DeepInfraClient()
    if deepinfra_client.is_available():
        try:
            logger.info("Using enhanced LLM extraction")
            # Pass sections to LLM for better context
            return deepinfra_client.extract_information(full_text, sections)
        except Exception as e:
            logger.warning(f"LLM extraction failed, falling back to rule-based: {e}")
    
    # Fallback to rule-based extraction
    logger.info("Using rule-based extraction")
    rule_extractor = RuleBasedExtractor()
    return rule_extractor.extract_information(full_text, sections)


def validate_extraction_result(result: Dict[str, str]) -> Dict[str, str]:
    """Validate and normalize extraction results.
    
    Args:
        result: Raw extraction result
        
    Returns:
        Validated and normalized result
    """
    validated = {
        'research_interests': '',
        'is_recruiting_phd': 'unknown',
        'affiliation': ''
    }
    
    # Validate research interests
    if result.get('research_interests'):
        interests = result['research_interests'].strip()
        if interests and len(interests) > 2:
            # Clean up common issues
            interests = re.sub(r'\s+', ' ', interests)  # Normalize whitespace
            interests = interests.replace(';', ',')  # Normalize separators
            validated['research_interests'] = interests
    
    # Validate recruiting status
    recruiting = result.get('is_recruiting_phd', 'unknown').lower().strip()
    if recruiting in ['yes', 'no', 'unknown']:
        validated['is_recruiting_phd'] = recruiting
    else:
        validated['is_recruiting_phd'] = 'unknown'
    
    # Validate affiliation
    if result.get('affiliation'):
        affiliation = result['affiliation'].strip()
        if affiliation and len(affiliation) > 2:
            validated['affiliation'] = affiliation
    
    return validated


async def fetch_and_extract_from_url(url: str) -> Dict[str, str]:
    """Fetch URL content and extract member information with caching.
    
    Args:
        url: URL to fetch and analyze
        
    Returns:
        Dictionary with extracted information
    """
    async with HTTPClient() as client:
        # Check if URL is likely to contain HTML content
        if not client.is_likely_html_content(url):
            logger.debug(f"Skipping non-HTML URL: {url}")
            return {'research_interests': '', 'is_recruiting_phd': 'unknown', 'affiliation': ''}
        
        # Try to get content from cache first
        content = response_cache.get(url)
        if not content:
            # Fetch content if not cached
            content = await client.fetch_url(url)
            if not content:
                logger.warning(f"Failed to fetch content from {url}")
                return {'research_interests': '', 'is_recruiting_phd': 'unknown', 'affiliation': ''}
            
            # Cache the response
            response_cache.set(url, content)
        else:
            logger.debug(f"Using cached content for {url}")
        
        # Check extraction cache
        cached_extraction = extraction_cache.get(url, content)
        if cached_extraction:
            logger.debug(f"Using cached extraction for {url}")
            return cached_extraction
        
        # Extract information
        extraction_result = await extract_member_information(content)
        
        # Cache the extraction result
        extraction_cache.set(url, content, extraction_result)
        
        return extraction_result


async def fetch_and_extract_from_multiple_urls(urls: list[str], max_concurrent: int = 3) -> Dict[str, Dict[str, str]]:
    """Fetch multiple URLs and extract information from each.
    
    Args:
        urls: List of URLs to process
        max_concurrent: Maximum concurrent requests
        
    Returns:
        Dictionary mapping URLs to extracted information
    """
    async with HTTPClient() as client:
        # Filter URLs to likely HTML content
        html_urls = [url for url in urls if client.is_likely_html_content(url)]
        
        if len(html_urls) < len(urls):
            logger.info(f"Filtered {len(urls) - len(html_urls)} non-HTML URLs")
        
        # Fetch all URLs concurrently
        url_content_map = await client.fetch_multiple_urls(html_urls, max_concurrent)
        
        # Extract information from each successful fetch
        results = {}
        for url, content in url_content_map.items():
            if content:
                try:
                    extracted_info = await extract_member_information(content)
                    results[url] = extracted_info
                except Exception as e:
                    logger.warning(f"Failed to extract information from {url}: {e}")
                    results[url] = {'research_interests': '', 'is_recruiting_phd': 'unknown', 'affiliation': ''}
            else:
                results[url] = {'research_interests': '', 'is_recruiting_phd': 'unknown', 'affiliation': ''}
        
        return results