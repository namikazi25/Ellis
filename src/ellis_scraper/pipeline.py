"""Processing pipeline orchestration."""

import asyncio
import logging
from typing import List, Dict, Optional
from datetime import datetime
import re

from .models import Member, EnrichedMember
from .crawler import scrape_ellis_members
from .search import SearchProviderFactory
from .extractor import fetch_and_extract_from_multiple_urls
from .config import settings

logger = logging.getLogger(__name__)


class MemberEnrichmentPipeline:
    """Pipeline for enriching ELLIS members with research information."""
    
    def __init__(self):
        """Initialize the pipeline."""
        self.search_client = SearchProviderFactory.create_search_client()
        self.stats = {
            'total_members': 0,
            'processed_members': 0,
            'successful_extractions': 0,
            'failed_extractions': 0,
            'search_results_found': 0,
            'start_time': None,
            'end_time': None
        }
    
    async def enrich_member(self, member: Member, keywords: Optional[str] = None) -> EnrichedMember:
        """Enrich a single member with research information.
        
        Args:
            member: Basic member information
            keywords: Optional keywords to bias search and extraction
            
        Returns:
            Enriched member with research data
        """
        logger.info(f"Enriching member: {member.name}")
        
        # Create enriched member from base member
        enriched = EnrichedMember(
            name=member.name,
            ellis_profile=member.ellis_profile,
            ellis_aff_hint=member.ellis_aff_hint
        )
        
        try:
            # Step 1: Search for additional pages
            search_urls = await self._search_for_member_pages(member, keywords)
            enriched.searched_links = search_urls
            
            # Step 2: Collect all URLs to process (ELLIS profile + search results)
            urls_to_process = []
            if member.ellis_profile:
                urls_to_process.append(member.ellis_profile)
            urls_to_process.extend(search_urls[:6])  # Limit to top 6 search results
            
            if not urls_to_process:
                logger.warning(f"No URLs to process for {member.name}")
                enriched.add_error("No URLs found to process")
                return enriched
            
            # Step 3: Fetch and extract from all URLs
            extraction_results = await fetch_and_extract_from_multiple_urls(
                urls_to_process, 
                max_concurrent=min(3, settings.max_concurrency)
            )
            
            # Step 4: Combine and prioritize extraction results
            combined_data = self._combine_extraction_results(extraction_results)
            
            # Step 5: Update enriched member with extracted data
            enriched.affiliation = combined_data.get('affiliation', '')
            enriched.research_interests = combined_data.get('research_interests', '')
            enriched.is_recruiting_phd = combined_data.get('is_recruiting_phd', 'unknown')
            
            # Step 6: Apply keyword biasing if provided
            if keywords:
                enriched.research_interests = self._apply_keyword_bias(
                    enriched.research_interests, keywords
                )
            
            # Check if we have complete data for early stopping
            if enriched.has_complete_data():
                logger.info(f"Complete data found for {member.name}")
            
            self.stats['successful_extractions'] += 1
            logger.info(f"Successfully enriched {member.name}")
            
        except Exception as e:
            logger.error(f"Failed to enrich {member.name}: {e}")
            enriched.add_error(f"Enrichment failed: {str(e)}")
            self.stats['failed_extractions'] += 1
        
        return enriched
    
    async def _search_for_member_pages(self, member: Member, keywords: Optional[str] = None) -> List[str]:
        """Search for additional pages about the member.
        
        Args:
            member: Member to search for
            keywords: Optional keywords to include in search
            
        Returns:
            List of URLs found
        """
        if not self.search_client.is_available():
            logger.debug(f"No search client available for {member.name}")
            return []
        
        try:
            # Construct search query
            search_query = member.name
            if keywords:
                search_query += f" {keywords}"
            
            # Perform search
            if hasattr(self.search_client, '__aenter__'):
                # BraveSearchClient needs async context
                async with self.search_client:
                    urls = await self.search_client.search_person(search_query, count=8)
            else:
                # NullSearchClient doesn't need context
                urls = await self.search_client.search_person(search_query, count=8)
            
            if urls:
                self.stats['search_results_found'] += len(urls)
                logger.info(f"Found {len(urls)} search results for {member.name}")
            
            return urls
            
        except Exception as e:
            logger.warning(f"Search failed for {member.name}: {e}")
            return []
    
    def _combine_extraction_results(self, extraction_results: Dict[str, Dict[str, str]]) -> Dict[str, str]:
        """Combine extraction results from multiple URLs with prioritization.
        
        Args:
            extraction_results: Dictionary mapping URLs to extracted data
            
        Returns:
            Combined extraction data
        """
        combined = {
            'research_interests': '',
            'is_recruiting_phd': 'unknown',
            'affiliation': ''
        }
        
        # Collect all non-empty results
        all_interests = []
        recruiting_votes = {'yes': 0, 'no': 0, 'unknown': 0}
        affiliations = []
        
        for url, data in extraction_results.items():
            if not data:
                continue
            
            # Collect research interests
            if data.get('research_interests'):
                interests = data['research_interests'].strip()
                if interests:
                    all_interests.append(interests)
            
            # Vote on recruiting status
            recruiting_status = data.get('is_recruiting_phd', 'unknown')
            if recruiting_status in recruiting_votes:
                recruiting_votes[recruiting_status] += 1
            
            # Collect affiliations
            if data.get('affiliation'):
                affiliation = data['affiliation'].strip()
                if affiliation:
                    affiliations.append(affiliation)
        
        # Combine research interests
        if all_interests:
            # Merge and deduplicate interests
            all_terms = []
            for interests in all_interests:
                terms = [term.strip() for term in interests.split(',')]
                all_terms.extend(terms)
            
            # Remove duplicates while preserving order
            unique_terms = []
            seen = set()
            for term in all_terms:
                term_lower = term.lower()
                if term_lower not in seen and len(term) > 2:
                    seen.add(term_lower)
                    unique_terms.append(term)
            
            # Limit to 12 terms
            combined['research_interests'] = ', '.join(unique_terms[:12])
        
        # Determine recruiting status by majority vote
        max_votes = max(recruiting_votes.values())
        if max_votes > 0:
            for status, votes in recruiting_votes.items():
                if votes == max_votes:
                    combined['is_recruiting_phd'] = status
                    break
        
        # Choose best affiliation (prefer longer, more specific ones)
        if affiliations:
            # Sort by length (longer is usually more specific)
            affiliations.sort(key=len, reverse=True)
            combined['affiliation'] = affiliations[0]
        
        return combined
    
    def _apply_keyword_bias(self, research_interests: str, keywords: str) -> str:
        """Apply keyword bias to research interests.
        
        Args:
            research_interests: Current research interests
            keywords: Keywords to bias towards
            
        Returns:
            Biased research interests
        """
        if not research_interests or not keywords:
            return research_interests
        
        keyword_list = [k.strip().lower() for k in keywords.split(',')]
        current_terms = [term.strip() for term in research_interests.split(',')]
        
        # Promote matching keywords to the front
        promoted_terms = []
        other_terms = []
        
        for term in current_terms:
            term_lower = term.lower()
            if any(keyword in term_lower for keyword in keyword_list):
                promoted_terms.append(term)
            else:
                other_terms.append(term)
        
        # Combine with promoted terms first
        all_terms = promoted_terms + other_terms
        return ', '.join(all_terms[:12])  # Limit to 12 terms
    
    async def run(self, max_members: int = 100, only_names: Optional[str] = None, 
                  keywords: Optional[str] = None) -> List[EnrichedMember]:
        """Run the complete enrichment pipeline.
        
        Args:
            max_members: Maximum number of members to process
            only_names: Regex pattern to filter member names
            keywords: Keywords to bias search and extraction
            
        Returns:
            List of enriched members
        """
        self.stats['start_time'] = datetime.now()
        logger.info(f"Starting pipeline for up to {max_members} members")
        
        try:
            # Step 1: Scrape members list
            logger.info("Scraping ELLIS members directory...")
            members = await scrape_ellis_members(max_members)
            
            if not members:
                raise Exception("No members found in ELLIS directory")
            
            # Step 2: Apply name filtering if specified
            if only_names:
                pattern = re.compile(only_names, re.IGNORECASE)
                filtered_members = [m for m in members if pattern.search(m.name)]
                logger.info(f"Filtered {len(members)} members to {len(filtered_members)} using pattern: {only_names}")
                members = filtered_members
            
            if not members:
                raise Exception("No members match the specified filter")
            
            self.stats['total_members'] = len(members)
            logger.info(f"Processing {len(members)} members")
            
            # Step 3: Process members with concurrency control
            semaphore = asyncio.Semaphore(settings.max_concurrency)
            
            async def process_member_with_semaphore(member: Member) -> EnrichedMember:
                async with semaphore:
                    # Apply rate limiting
                    if settings.request_delay_seconds > 0:
                        await asyncio.sleep(settings.request_delay_seconds)
                    
                    enriched = await self.enrich_member(member, keywords)
                    self.stats['processed_members'] += 1
                    
                    # Log progress
                    progress = (self.stats['processed_members'] / self.stats['total_members']) * 100
                    logger.info(f"Progress: {self.stats['processed_members']}/{self.stats['total_members']} ({progress:.1f}%)")
                    
                    return enriched
            
            # Process all members concurrently
            tasks = [process_member_with_semaphore(member) for member in members]
            enriched_members = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Filter out exceptions and log them
            valid_members = []
            for i, result in enumerate(enriched_members):
                if isinstance(result, Exception):
                    logger.error(f"Failed to process member {members[i].name}: {result}")
                    # Create a basic enriched member with error
                    error_member = EnrichedMember(
                        name=members[i].name,
                        ellis_profile=members[i].ellis_profile,
                        ellis_aff_hint=members[i].ellis_aff_hint
                    )
                    error_member.add_error(f"Processing failed: {str(result)}")
                    valid_members.append(error_member)
                else:
                    valid_members.append(result)
            
            self.stats['end_time'] = datetime.now()
            self._log_final_stats()
            
            return valid_members
            
        except Exception as e:
            logger.error(f"Pipeline failed: {e}")
            raise
    
    def _log_final_stats(self) -> None:
        """Log final pipeline statistics."""
        duration = self.stats['end_time'] - self.stats['start_time']
        
        logger.info("Pipeline completed!")
        logger.info(f"Total members: {self.stats['total_members']}")
        logger.info(f"Processed members: {self.stats['processed_members']}")
        logger.info(f"Successful extractions: {self.stats['successful_extractions']}")
        logger.info(f"Failed extractions: {self.stats['failed_extractions']}")
        logger.info(f"Search results found: {self.stats['search_results_found']}")
        logger.info(f"Total duration: {duration}")
        
        if self.stats['processed_members'] > 0:
            success_rate = (self.stats['successful_extractions'] / self.stats['processed_members']) * 100
            logger.info(f"Success rate: {success_rate:.1f}%")


# Convenience function for running the pipeline
async def run_pipeline(max_members: int = 100, only_names: Optional[str] = None, 
                      keywords: Optional[str] = None) -> List[EnrichedMember]:
    """Run the member enrichment pipeline.
    
    Args:
        max_members: Maximum number of members to process
        only_names: Regex pattern to filter member names
        keywords: Keywords to bias search and extraction
        
    Returns:
        List of enriched members
    """
    pipeline = MemberEnrichmentPipeline()
    return await pipeline.run(max_members, only_names, keywords)