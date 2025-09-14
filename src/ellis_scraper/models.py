"""Data models for ELLIS Members Intelligence Scraper."""

from typing import List, Optional
from pydantic import BaseModel, Field, validator
import orjson


class Member(BaseModel):
    """Basic member information scraped from ELLIS directory."""
    
    name: str = Field(..., description="Full name of the ELLIS member")
    ellis_profile: Optional[str] = Field(None, description="URL to ELLIS profile page")
    ellis_aff_hint: Optional[str] = Field(None, description="Affiliation hint from ELLIS page")
    
    @validator('name')
    def name_must_not_be_empty(cls, v):
        """Ensure name is not empty or just whitespace."""
        if not v or not v.strip():
            raise ValueError('Name cannot be empty')
        return v.strip()
    
    @validator('ellis_profile')
    def validate_ellis_profile_url(cls, v):
        """Validate ELLIS profile URL format."""
        if v is not None and v.strip():
            v = v.strip()
            if not (v.startswith('http://') or v.startswith('https://')):
                raise ValueError('ELLIS profile must be a valid URL')
        return v


class EnrichedMember(Member):
    """Enriched member information with extracted research data."""
    
    affiliation: Optional[str] = Field(None, description="University/department affiliation")
    research_interests: Optional[str] = Field(
        None, 
        description="Comma-separated research interests (max 12 terms)"
    )
    is_recruiting_phd: str = Field(
        "unknown", 
        description="PhD recruitment status: yes, no, or unknown"
    )
    searched_links: List[str] = Field(
        default_factory=list, 
        description="URLs that were searched for this member"
    )
    errors: List[str] = Field(
        default_factory=list, 
        description="Errors encountered during processing"
    )
    
    @validator('is_recruiting_phd')
    def validate_recruiting_status(cls, v):
        """Ensure recruiting status is one of the allowed values."""
        allowed_values = {'yes', 'no', 'unknown'}
        if v.lower() not in allowed_values:
            raise ValueError(f'Recruiting status must be one of: {allowed_values}')
        return v.lower()
    
    @validator('research_interests')
    def validate_research_interests(cls, v):
        """Validate research interests format and length."""
        if v is not None and v.strip():
            v = v.strip()
            # Split by comma and check count
            interests = [interest.strip() for interest in v.split(',') if interest.strip()]
            if len(interests) > 12:
                # Truncate to 12 terms
                interests = interests[:12]
                v = ', '.join(interests)
        return v
    
    @validator('searched_links')
    def validate_searched_links(cls, v):
        """Validate that searched links are proper URLs."""
        validated_links = []
        for link in v:
            if link and link.strip():
                link = link.strip()
                if link.startswith('http://') or link.startswith('https://'):
                    validated_links.append(link)
        return validated_links
    
    def to_csv_dict(self) -> dict:
        """Convert to dictionary suitable for CSV output."""
        return {
            'name': self.name,
            'affiliation': self.affiliation or '',
            'research_interests': self.research_interests or '',
            'is_recruiting_phd': self.is_recruiting_phd,
            'ellis_aff_hint': self.ellis_aff_hint or '',
            'ellis_profile': self.ellis_profile or '',
            'searched_links': '|'.join(self.searched_links) if self.searched_links else ''
        }
    
    def to_jsonl_bytes(self) -> bytes:
        """Convert to JSONL bytes using orjson for efficient serialization."""
        return orjson.dumps(self.dict())
    
    @classmethod
    def from_jsonl_bytes(cls, data: bytes) -> 'EnrichedMember':
        """Create instance from JSONL bytes."""
        return cls(**orjson.loads(data))
    
    def add_error(self, error: str) -> None:
        """Add an error message to the errors list."""
        if error and error.strip():
            self.errors.append(error.strip())
    
    def has_complete_data(self) -> bool:
        """Check if all key fields have been populated."""
        return all([
            self.affiliation is not None and self.affiliation.strip(),
            self.research_interests is not None and self.research_interests.strip(),
            self.is_recruiting_phd != "unknown"
        ])
    
    class Config:
        """Pydantic configuration."""
        json_encoders = {
            # Custom JSON encoding if needed
        }
        validate_assignment = True  # Validate on assignment
        use_enum_values = True