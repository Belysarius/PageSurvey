"""Same-origin breadth-first crawling of public pages."""
import asyncio
from collections import deque
from dataclasses import dataclass

from .browser import Browser
from .urls import PolicyError, normalize_url, origin


@dataclass(frozen=True)
class CrawlOptions:
    max_pages: int = 5
    max_depth: int = 1
    delay: float = 1.0
    page_timeout: float = 20.0
    total_timeout: float = 120.0
    text_limit: int = 20000

    def __post_init__(self):
        limits = {"max_pages": (1, 50), "max_depth": (0, 5), "delay": (0, 30),
                  "page_timeout": (1, 60), "total_timeout": (1, 600), "text_limit": (100, 100000)}
        for name, (lower, upper) in limits.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not lower <= value <= upper:
                raise ValueError(f"invalid_{name}")
        if any(not isinstance(getattr(self, name), int) for name in ("max_pages", "max_depth", "text_limit")):
            raise ValueError("integer_limit_required")


def _links(items, base):
    seen, output = set(), []
    for item in items[:200]:
        try:
            url = normalize_url(item.get("url", ""), base)
        except PolicyError:
            continue
        if url in seen:
            continue
        seen.add(url)
        output.append({"url": url, "text": str(item.get("text", ""))[:500],
                       "internal": origin(url) == origin(base)})
    return output


def _images(items, base):
    output, seen = [], set()
    for item in items[:100]:
        try:
            url = normalize_url(item.get("url", ""), base)
        except PolicyError:
            continue
        if url not in seen:
            seen.add(url)
            output.append({"url": url, "alt": str(item.get("alt", ""))[:500],
                           "width": item.get("width", 0), "height": item.get("height", 0)})
    return output


async def crawl(url: str, options: CrawlOptions | None = None) -> dict:
    """Return public page summaries. Network/browser failures use fixed error codes."""
    options = options or CrawlOptions()
    start = normalize_url(url)
    result = {"schema_version": "1.0", "start_url": start, "pages": [],
              "skipped_robots": 0, "stop_reason": "complete"}
    queue, seen = deque([(start, 0)]), {start}
    try:
        async with asyncio.timeout(options.total_timeout):
            async with Browser(start, options) as browser:
                delay = max(options.delay, await browser.load_robots())
                while queue and len(result["pages"]) < options.max_pages:
                    current, depth = queue.popleft()
                    if not browser.can_fetch(current):
                        result["skipped_robots"] += 1
                        continue
                    # Include the first document request after robots.txt in the delay.
                    await asyncio.sleep(delay)
                    page = {"url": current, "depth": depth}
                    try:
                        data = await browser.render(current)
                        allowed = ("status_code", "title", "description", "language", "text", "headings", "text_truncated", "error")
                        page.update({key: data[key] for key in allowed if key in data})
                        page["links"] = _links(data.get("links", []), current)
                        page["images"] = _images(data.get("images", []), current)
                        if depth < options.max_depth:
                            for link in page["links"]:
                                if (link["internal"] and link["url"] not in seen
                                        and len(seen) < options.max_pages * 20):
                                    seen.add(link["url"])
                                    queue.append((link["url"], depth + 1))
                    except Exception:
                        page.update(status_code=None, error="page_failed", links=[], images=[])
                    result["pages"].append(page)
                if queue:
                    result["stop_reason"] = "page_limit"
    except TimeoutError:
        result["stop_reason"] = "time_limit"
    return result
