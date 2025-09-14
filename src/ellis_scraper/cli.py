"""Command-line interface."""

import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .config import settings
from .crawler import scrape_ellis_members
from .storage import validate_output_files
from .cache import response_cache, extraction_cache, graceful_shutdown, ConfigValidator, optimize_for_large_datasets

# Setup rich console
console = Console()
app = typer.Typer(
    name="ellis-scraper",
    help="ELLIS Members Intelligence Scraper - Extract research information from ELLIS member profiles",
    add_completion=False
)


def setup_logging(verbose: bool = False) -> None:
    """Setup logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    
    logging.basicConfig(
        level=level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)]
    )
    
    # Reduce noise from external libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("playwright").setLevel(logging.WARNING)


@app.command()
def run(
    max_members: int = typer.Option(100, "--max-members", "-m", help="Maximum number of members to scrape"),
    only_names: Optional[str] = typer.Option(None, "--only-names", help="Regex pattern to filter member names"),
    keywords: Optional[str] = typer.Option(None, "--keywords", help="Comma-separated keywords to bias extraction"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging"),
    output_dir: str = typer.Option("out", "--output-dir", "-o", help="Output directory for results"),
    no_cache: bool = typer.Option(False, "--no-cache", help="Disable caching"),
    clear_cache: bool = typer.Option(False, "--clear-cache", help="Clear cache before running")
) -> None:
    """Run the ELLIS members scraper."""
    setup_logging(verbose)
    
    # Validate configuration
    try:
        ConfigValidator.validate_startup_config()
    except ValueError as e:
        console.print(f"[red]Configuration Error:[/red]\n{e}")
        sys.exit(1)
    
    console.print(f"[bold blue]ELLIS Members Intelligence Scraper[/bold blue]")
    console.print(f"Scraping up to {max_members} members...")
    
    if only_names:
        console.print(f"Filtering names with pattern: {only_names}")
    if keywords:
        console.print(f"Using keywords: {keywords}")
    
    # Handle cache options
    if clear_cache:
        console.print("Clearing cache...")
        response_cache.clear_all()
        extraction_cache.clear_expired()
    
    if no_cache:
        console.print("Caching disabled for this run")
    
    # Apply optimizations for large datasets
    if max_members > 500:
        console.print("Applying optimizations for large dataset...")
        optimize_for_large_datasets()
    
    # Show configuration status
    console.print("\n[bold]Configuration:[/bold]")
    console.print(f"• Brave Search API: {'✓ Available' if settings.brave_api_key else '✗ Not configured'}")
    console.print(f"• DeepInfra LLM API: {'✓ Available' if settings.deepinfra_api_key else '✗ Not configured'}")
    console.print(f"• Max Concurrency: {settings.max_concurrency}")
    console.print(f"• Request Delay: {settings.request_delay_seconds}s")
    console.print(f"• Caching: {'✗ Disabled' if no_cache else '✓ Enabled'}")
    
    try:
        # Run the pipeline
        asyncio.run(_run_pipeline(max_members, only_names, keywords, output_dir))
        
        console.print(f"\n[bold green]✓ Scraping completed successfully![/bold green]")
        console.print(f"Results saved to:")
        console.print(f"• {output_dir}/ellis_members.csv")
        console.print(f"• {output_dir}/ellis_members.jsonl")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Scraping interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Error: {e}[/bold red]")
        if verbose:
            console.print_exception()
        sys.exit(1)


@app.command("dry-run")
def dry_run(
    max_members: int = typer.Option(10, "--max-members", "-m", help="Maximum number of members to list"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging")
) -> None:
    """List members that would be scraped without actually scraping them."""
    setup_logging(verbose)
    
    console.print("[bold blue]ELLIS Members Dry Run[/bold blue]")
    console.print(f"Listing up to {max_members} members...\n")
    
    try:
        asyncio.run(_dry_run_members(max_members))
    except KeyboardInterrupt:
        console.print("\n[yellow]Dry run interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Error: {e}[/bold red]")
        if verbose:
            console.print_exception()
        sys.exit(1)


@app.command()
def validate(
    output_dir: str = typer.Option("out", "--output-dir", "-o", help="Output directory to validate"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging")
) -> None:
    """Validate existing output files."""
    setup_logging(verbose)
    
    console.print("[bold blue]Validating Output Files[/bold blue]")
    
    try:
        csv_path = Path(output_dir) / "ellis_members.csv"
        jsonl_path = Path(output_dir) / "ellis_members.jsonl"
        
        if not csv_path.exists() and not jsonl_path.exists():
            console.print(f"[red]No output files found in {output_dir}/[/red]")
            sys.exit(1)
        
        results = validate_output_files(str(csv_path), str(jsonl_path))
        
        # Create validation results table
        table = Table(title="Validation Results")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="magenta")
        
        table.add_row("CSV Records", str(results.get('csv_records', 0)))
        table.add_row("JSONL Records", str(results.get('jsonl_records', 0)))
        table.add_row("Errors", str(len(results.get('errors', []))))
        table.add_row("Warnings", str(len(results.get('warnings', []))))
        
        console.print(table)
        
        if results.get('errors'):
            console.print("\n[red]Validation Errors:[/red]")
            for error in results['errors']:
                console.print(f"• {error}")
        
        if results.get('warnings'):
            console.print("\n[yellow]Warnings:[/yellow]")
            for warning in results['warnings']:
                console.print(f"• {warning}")
        
        # Overall status
        if not results.get('errors'):
            console.print(f"\n[green]✓ Validation passed successfully![/green]")
        else:
            console.print(f"\n[red]✗ Validation failed with {len(results['errors'])} errors[/red]")
            sys.exit(1)
        
    except Exception as e:
        console.print(f"[bold red]Validation failed: {e}[/bold red]")
        if verbose:
            console.print_exception()
        sys.exit(1)


async def _run_pipeline(max_members: int, only_names: Optional[str], keywords: Optional[str], output_dir: str) -> None:
    """Run the scraping pipeline."""
    from .pipeline import run_pipeline
    from .storage import save_members_to_files
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        
        # Step 1: Run the complete pipeline
        task1 = progress.add_task("Running ELLIS members pipeline...", total=None)
        
        try:
            enriched_members = await run_pipeline(
                max_members=max_members,
                only_names=only_names,
                keywords=keywords
            )
            
            progress.update(task1, description=f"Processed {len(enriched_members)} members")
            progress.remove_task(task1)
            
            if not enriched_members:
                raise Exception("No members were processed")
            
            # Step 2: Save results
            task2 = progress.add_task("Saving results...", total=None)
            
            # Create output directory
            Path(output_dir).mkdir(exist_ok=True)
            
            # Save to files
            file_paths = await save_members_to_files(enriched_members, output_dir)
            
            progress.update(task2, description=f"Saved to {len(file_paths)} files")
            progress.remove_task(task2)
            
            # Log summary statistics
            successful = sum(1 for m in enriched_members if m.research_interests or m.affiliation)
            with_interests = sum(1 for m in enriched_members if m.research_interests)
            recruiting = sum(1 for m in enriched_members if m.is_recruiting_phd == 'yes')
            
            console.print(f"\n[bold]Results Summary:[/bold]")
            console.print(f"• Total members processed: {len(enriched_members)}")
            console.print(f"• Members with extracted data: {successful}")
            console.print(f"• Members with research interests: {with_interests}")
            console.print(f"• Members recruiting PhD students: {recruiting}")
            
        except Exception as e:
            progress.remove_task(task1)
            raise


async def _dry_run_members(max_members: int) -> None:
    """Perform dry run to list members."""
    members = await scrape_ellis_members(max_members)
    
    console.print(f"Found {len(members)} members")
    
    # Create members table
    table = Table(title="ELLIS Members")
    table.add_column("#", style="cyan", width=4)
    table.add_column("Name", style="bold")
    table.add_column("Affiliation Hint", style="dim")
    table.add_column("Profile URL", style="blue", overflow="ellipsis", max_width=50)
    
    for i, member in enumerate(members, 1):
        table.add_row(
            str(i),
            member.name,
            member.ellis_aff_hint or "",
            member.ellis_profile or ""
        )
    
    console.print(table)


@app.command()
def cache(
    action: str = typer.Argument(..., help="Action: stats, clear, or clear-expired"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging")
) -> None:
    """Manage cache (stats, clear, clear-expired)."""
    setup_logging(verbose)
    
    if action == "stats":
        # Show cache statistics
        response_stats = response_cache.get_stats()
        
        table = Table(title="Cache Statistics")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="magenta")
        
        table.add_row("Hits", str(response_stats.get('hits', 0)))
        table.add_row("Misses", str(response_stats.get('misses', 0)))
        table.add_row("Hit Rate", f"{response_stats.get('hit_rate_percent', 0):.1f}%")
        table.add_row("Total Entries", str(response_stats.get('total_entries', 0)))
        table.add_row("Total Size", f"{response_stats.get('total_size_bytes', 0):,} bytes")
        
        console.print(table)
        
    elif action == "clear":
        # Clear all cache
        response_cleared = response_cache.clear_all()
        console.print(f"[green]Cleared {response_cleared} cache entries[/green]")
        
    elif action == "clear-expired":
        # Clear expired cache entries
        response_cleared = response_cache.clear_expired()
        console.print(f"[green]Cleared {response_cleared} expired cache entries[/green]")
        
    else:
        console.print(f"[red]Unknown action: {action}[/red]")
        console.print("Available actions: stats, clear, clear-expired")
        sys.exit(1)


def main() -> None:
    """Main entry point."""
    app()


if __name__ == "__main__":
    main()