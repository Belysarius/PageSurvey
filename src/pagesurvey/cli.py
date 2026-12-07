import argparse
import asyncio
from pathlib import Path
import sys

from .crawler import CrawlOptions, crawl
from .export import to_json, to_markdown
from .urls import PolicyError


def main(argv=None):
    parser = argparse.ArgumentParser(description="Crawl public pages into JSON or Markdown.")
    parser.add_argument("url", help="Canonical public HTTP(S) URL; use the final URL after redirects.")
    parser.add_argument("--max-pages", type=int, default=5)
    parser.add_argument("--max-depth", type=int, default=1)
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds between documents; robots.txt may require more.")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument("--output", type=Path, help="Create a new output file; existing files are never overwritten.")
    args = parser.parse_args(argv)
    try:
        if args.output and args.output.exists():
            parser.exit(2, "pagesurvey: output_exists\n")
        options = CrawlOptions(max_pages=args.max_pages, max_depth=args.max_depth, delay=args.delay)
        result = asyncio.run(crawl(args.url, options))
        output = to_json(result) if args.format == "json" else to_markdown(result)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(output)
        else:
            sys.stdout.write(output)
        return 1 if result["stop_reason"] == "time_limit" or any(page.get("error") for page in result["pages"]) else 0
    except (PolicyError, ValueError) as error:
        parser.exit(2, f"pagesurvey: {error}\n")
    except FileExistsError:
        parser.exit(2, "pagesurvey: output_exists\n")
    except ImportError:
        parser.exit(2, "pagesurvey: install_dependencies_and_chromium\n")
    except Exception:
        parser.exit(2, "pagesurvey: crawl_failed; check browser installation and the destination\n")
