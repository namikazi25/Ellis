"""Data storage and output generation."""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
import pandas as pd
import orjson
from datetime import datetime

from .models import Member, EnrichedMember

logger = logging.getLogger(__name__)


class DataStorage:
    """Handles data storage and output generation."""
    
    def __init__(self, output_dir: str = "out"):
        """Initialize data storage.
        
        Args:
            output_dir: Directory to save output files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
    def save_csv(self, members: List[EnrichedMember], filename: str = "ellis_members.csv") -> str:
        """Save members data to CSV file.
        
        Args:
            members: List of enriched members
            filename: Output filename
            
        Returns:
            Path to saved file
        """
        csv_path = self.output_dir / filename
        
        try:
            # Convert members to CSV-compatible dictionaries
            csv_data = []
            for member in members:
                csv_dict = member.to_csv_dict()
                csv_data.append(csv_dict)
            
            # Create DataFrame and save to CSV
            df = pd.DataFrame(csv_data)
            
            # Ensure proper column order
            column_order = [
                'name', 'affiliation', 'research_interests', 'is_recruiting_phd',
                'ellis_aff_hint', 'ellis_profile', 'searched_links'
            ]
            
            # Reorder columns, keeping any extra columns at the end
            existing_columns = [col for col in column_order if col in df.columns]
            extra_columns = [col for col in df.columns if col not in column_order]
            df = df[existing_columns + extra_columns]
            
            # Save with proper encoding
            df.to_csv(csv_path, index=False, encoding='utf-8')
            
            logger.info(f"Saved {len(members)} members to CSV: {csv_path}")
            return str(csv_path)
            
        except Exception as e:
            logger.error(f"Failed to save CSV file: {e}")
            raise
    
    def save_jsonl(self, members: List[EnrichedMember], filename: str = "ellis_members.jsonl") -> str:
        """Save members data to JSONL file.
        
        Args:
            members: List of enriched members
            filename: Output filename
            
        Returns:
            Path to saved file
        """
        jsonl_path = self.output_dir / filename
        
        try:
            with open(jsonl_path, 'wb') as f:
                for member in members:
                    # Use orjson for efficient serialization
                    json_bytes = member.to_jsonl_bytes()
                    f.write(json_bytes)
                    f.write(b'\n')
            
            logger.info(f"Saved {len(members)} members to JSONL: {jsonl_path}")
            return str(jsonl_path)
            
        except Exception as e:
            logger.error(f"Failed to save JSONL file: {e}")
            raise
    
    def save_both_formats(self, members: List[EnrichedMember], 
                         csv_filename: str = "ellis_members.csv",
                         jsonl_filename: str = "ellis_members.jsonl") -> Dict[str, str]:
        """Save members data in both CSV and JSONL formats.
        
        Args:
            members: List of enriched members
            csv_filename: CSV output filename
            jsonl_filename: JSONL output filename
            
        Returns:
            Dictionary with paths to saved files
        """
        if not members:
            logger.warning("No members to save")
            return {}
        
        results = {}
        
        try:
            # Save CSV
            csv_path = self.save_csv(members, csv_filename)
            results['csv'] = csv_path
            
            # Save JSONL
            jsonl_path = self.save_jsonl(members, jsonl_filename)
            results['jsonl'] = jsonl_path
            
            # Save metadata
            metadata_path = self.save_metadata(members)
            results['metadata'] = metadata_path
            
            logger.info(f"Successfully saved {len(members)} members in multiple formats")
            return results
            
        except Exception as e:
            logger.error(f"Failed to save data: {e}")
            raise
    
    def save_metadata(self, members: List[EnrichedMember], 
                     filename: str = "scraping_metadata.json") -> str:
        """Save scraping metadata.
        
        Args:
            members: List of enriched members
            filename: Metadata filename
            
        Returns:
            Path to saved metadata file
        """
        metadata_path = self.output_dir / filename
        
        try:
            # Calculate statistics
            total_members = len(members)
            members_with_interests = sum(1 for m in members if m.research_interests)
            members_with_affiliation = sum(1 for m in members if m.affiliation)
            members_recruiting = sum(1 for m in members if m.is_recruiting_phd == 'yes')
            members_not_recruiting = sum(1 for m in members if m.is_recruiting_phd == 'no')
            members_with_errors = sum(1 for m in members if m.errors)
            
            # Create metadata
            metadata = {
                'scraping_timestamp': datetime.now().isoformat(),
                'total_members': total_members,
                'statistics': {
                    'members_with_research_interests': members_with_interests,
                    'members_with_affiliation': members_with_affiliation,
                    'members_recruiting_phd': members_recruiting,
                    'members_not_recruiting_phd': members_not_recruiting,
                    'members_with_errors': members_with_errors,
                    'completion_rates': {
                        'research_interests': (members_with_interests / total_members * 100) if total_members > 0 else 0,
                        'affiliation': (members_with_affiliation / total_members * 100) if total_members > 0 else 0,
                        'recruiting_status': ((members_recruiting + members_not_recruiting) / total_members * 100) if total_members > 0 else 0
                    }
                },
                'sample_members': [
                    {
                        'name': member.name,
                        'has_research_interests': bool(member.research_interests),
                        'has_affiliation': bool(member.affiliation),
                        'recruiting_status': member.is_recruiting_phd,
                        'error_count': len(member.errors)
                    }
                    for member in members[:5]  # First 5 members as sample
                ]
            }
            
            # Save metadata
            with open(metadata_path, 'wb') as f:
                f.write(orjson.dumps(metadata, option=orjson.OPT_INDENT_2))
            
            logger.info(f"Saved metadata: {metadata_path}")
            return str(metadata_path)
            
        except Exception as e:
            logger.error(f"Failed to save metadata: {e}")
            raise
    
    def load_csv(self, filename: str = "ellis_members.csv") -> List[EnrichedMember]:
        """Load members from CSV file.
        
        Args:
            filename: CSV filename to load
            
        Returns:
            List of enriched members
        """
        csv_path = self.output_dir / filename
        
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {csv_path}")
        
        try:
            df = pd.read_csv(csv_path, encoding='utf-8')
            members = []
            
            for _, row in df.iterrows():
                # Convert searched_links back to list
                searched_links = []
                if pd.notna(row.get('searched_links')) and row['searched_links']:
                    searched_links = row['searched_links'].split('|')
                
                member = EnrichedMember(
                    name=row['name'],
                    affiliation=row.get('affiliation') or None,
                    research_interests=row.get('research_interests') or None,
                    is_recruiting_phd=row.get('is_recruiting_phd', 'unknown'),
                    ellis_aff_hint=row.get('ellis_aff_hint') or None,
                    ellis_profile=row.get('ellis_profile') or None,
                    searched_links=searched_links
                )
                members.append(member)
            
            logger.info(f"Loaded {len(members)} members from CSV: {csv_path}")
            return members
            
        except Exception as e:
            logger.error(f"Failed to load CSV file: {e}")
            raise
    
    def load_jsonl(self, filename: str = "ellis_members.jsonl") -> List[EnrichedMember]:
        """Load members from JSONL file.
        
        Args:
            filename: JSONL filename to load
            
        Returns:
            List of enriched members
        """
        jsonl_path = self.output_dir / filename
        
        if not jsonl_path.exists():
            raise FileNotFoundError(f"JSONL file not found: {jsonl_path}")
        
        try:
            members = []
            
            with open(jsonl_path, 'rb') as f:
                for line_num, line in enumerate(f, 1):
                    line = line.strip()
                    if not line:
                        continue
                    
                    try:
                        member = EnrichedMember.from_jsonl_bytes(line)
                        members.append(member)
                    except Exception as e:
                        logger.warning(f"Failed to parse line {line_num} in JSONL: {e}")
                        continue
            
            logger.info(f"Loaded {len(members)} members from JSONL: {jsonl_path}")
            return members
            
        except Exception as e:
            logger.error(f"Failed to load JSONL file: {e}")
            raise


def validate_output_files(csv_path: str, jsonl_path: str) -> Dict[str, Any]:
    """Validate output files for consistency and correctness.
    
    Args:
        csv_path: Path to CSV file
        jsonl_path: Path to JSONL file
        
    Returns:
        Validation results dictionary
    """
    results = {
        'csv_records': 0,
        'jsonl_records': 0,
        'errors': [],
        'warnings': []
    }
    
    try:
        # Validate CSV
        if Path(csv_path).exists():
            try:
                df = pd.read_csv(csv_path, encoding='utf-8')
                results['csv_records'] = len(df)
                
                # Check required columns
                required_columns = ['name', 'research_interests', 'is_recruiting_phd', 'affiliation']
                missing_columns = [col for col in required_columns if col not in df.columns]
                if missing_columns:
                    results['errors'].append(f"CSV missing required columns: {missing_columns}")
                
                # Check for empty names
                empty_names = df['name'].isna().sum()
                if empty_names > 0:
                    results['errors'].append(f"CSV has {empty_names} records with empty names")
                
            except Exception as e:
                results['errors'].append(f"Failed to validate CSV: {e}")
        else:
            results['warnings'].append(f"CSV file not found: {csv_path}")
        
        # Validate JSONL
        if Path(jsonl_path).exists():
            try:
                jsonl_count = 0
                with open(jsonl_path, 'rb') as f:
                    for line_num, line in enumerate(f, 1):
                        line = line.strip()
                        if not line:
                            continue
                        
                        try:
                            data = orjson.loads(line)
                            if 'name' not in data:
                                results['errors'].append(f"JSONL line {line_num} missing 'name' field")
                            jsonl_count += 1
                        except Exception as e:
                            results['errors'].append(f"JSONL line {line_num} invalid JSON: {e}")
                
                results['jsonl_records'] = jsonl_count
                
            except Exception as e:
                results['errors'].append(f"Failed to validate JSONL: {e}")
        else:
            results['warnings'].append(f"JSONL file not found: {jsonl_path}")
        
        # Cross-validate record counts
        if results['csv_records'] > 0 and results['jsonl_records'] > 0:
            if results['csv_records'] != results['jsonl_records']:
                results['warnings'].append(
                    f"Record count mismatch: CSV has {results['csv_records']}, "
                    f"JSONL has {results['jsonl_records']}"
                )
        
        logger.info(f"Validation completed: {len(results['errors'])} errors, {len(results['warnings'])} warnings")
        return results
        
    except Exception as e:
        results['errors'].append(f"Validation failed: {e}")
        return results


# Convenience functions
async def save_members_to_files(members: List[EnrichedMember], output_dir: str = "out") -> Dict[str, str]:
    """Save members to both CSV and JSONL files.
    
    Args:
        members: List of enriched members
        output_dir: Output directory
        
    Returns:
        Dictionary with paths to saved files
    """
    storage = DataStorage(output_dir)
    return storage.save_both_formats(members)


def load_members_from_csv(csv_path: str) -> List[EnrichedMember]:
    """Load members from CSV file.
    
    Args:
        csv_path: Path to CSV file
        
    Returns:
        List of enriched members
    """
    output_dir = str(Path(csv_path).parent)
    filename = Path(csv_path).name
    storage = DataStorage(output_dir)
    return storage.load_csv(filename)


def load_members_from_jsonl(jsonl_path: str) -> List[EnrichedMember]:
    """Load members from JSONL file.
    
    Args:
        jsonl_path: Path to JSONL file
        
    Returns:
        List of enriched members
    """
    output_dir = str(Path(jsonl_path).parent)
    filename = Path(jsonl_path).name
    storage = DataStorage(output_dir)
    return storage.load_jsonl(filename)