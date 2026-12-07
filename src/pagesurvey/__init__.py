"""Public-page summaries with a bounded browser crawl."""
from .crawler import CrawlOptions, crawl
from .export import to_json, to_markdown

__version__ = "0.1.0"
__all__ = ["CrawlOptions", "crawl", "to_json", "to_markdown"]
