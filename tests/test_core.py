import asyncio
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pagesurvey import CrawlOptions, crawl, to_json, to_markdown
from pagesurvey.cli import main
from pagesurvey.urls import PolicyError, normalize_url, public_addresses, public_ip


class URLTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize_url("HTTPS://Example.COM:443/a?q=1#top"), "https://example.com/a")
        self.assertEqual(normalize_url("/about", "https://example.com/"), "https://example.com/about")
        self.assertEqual(normalize_url("https://example.com/a%2Fb"), "https://example.com/a%2Fb")

    def test_invalid_urls(self):
        for value in ("file:///tmp/a", "javascript:alert(1)", "https://user:pass@example.com/",
                      "https://example.com:8000/", "https://example.com/\n", "https://example.com\\@localhost/",
                      "https://example.com/bad%ZZ", "https://example.com:80/", "//example.com"):
            with self.subTest(value=value), self.assertRaises(PolicyError):
                normalize_url(value)

    def test_private_addresses(self):
        for address in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "::ffff:127.0.0.1", "not-an-ip"):
            self.assertFalse(public_ip(address))
        self.assertTrue(public_ip("93.184.216.34"))

    def test_mixed_dns_rejected(self):
        async def run():
            loop = asyncio.get_running_loop()
            records = [(2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("127.0.0.1", 443))]
            with patch.object(loop, "getaddrinfo", new=AsyncMock(return_value=records)):
                with self.assertRaisesRegex(PolicyError, "non_public_destination"):
                    await public_addresses("https://example.com/")
        asyncio.run(run())

    def test_local_hostname_rejected_before_dns(self):
        async def run():
            loop = asyncio.get_running_loop()
            with patch.object(loop, "getaddrinfo", new=AsyncMock()) as resolver:
                with self.assertRaises(PolicyError):
                    await public_addresses("http://localhost/")
                resolver.assert_not_called()
        asyncio.run(run())


class FakeBrowser:
    def __init__(self, *_): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *_): pass
    async def load_robots(self): return 0
    def can_fetch(self, url): return not url.endswith('/blocked')
    async def render(self, url):
        if url.endswith('/failure'):
            raise RuntimeError('DO_NOT_EXPORT_EXCEPTION_DETAILS')
        return {"status_code": 200, "title": "Synthetic", "text": "Public text", "headings": [],
                "links": [{"url": "/a?x=1", "text": "A"}, {"url": "/a?x=2", "text": "A again"},
                          {"url": "/blocked", "text": "Blocked"}, {"url": "/failure", "text": "Failure"},
                          {"url": "https://other.example/", "text": "Outside"}],
                "images": [], "unrelated_internal_field": "NOT_PUBLIC"}


class CrawlTests(unittest.TestCase):
    def run_crawl(self, **kwargs):
        with patch('pagesurvey.crawler.Browser', FakeBrowser):
            return asyncio.run(crawl('https://example.test/', CrawlOptions(delay=0, **kwargs)))

    def test_depth_zero_and_output_allowlist(self):
        result = self.run_crawl(max_depth=0)
        self.assertEqual(len(result['pages']), 1)
        self.assertEqual(result['stop_reason'], 'complete')
        self.assertNotIn('unrelated_internal_field', result['pages'][0])

    def test_limits_deduplication_robots_and_failures(self):
        result = self.run_crawl(max_pages=5, max_depth=1)
        self.assertEqual(len(result['pages']), 3)
        self.assertEqual(result['skipped_robots'], 1)
        self.assertEqual(result['pages'][1]['url'], 'https://example.test/a')
        self.assertEqual(result['pages'][2]['error'], 'page_failed')
        self.assertNotIn('DO_NOT_EXPORT', to_json(result))

    def test_page_limit(self):
        result = self.run_crawl(max_pages=1)
        self.assertEqual(len(result['pages']), 1)
        self.assertEqual(result['stop_reason'], 'page_limit')

    def test_invalid_options(self):
        for options in ({'max_pages': 0}, {'max_pages': 1.5}, {'max_depth': 6}, {'delay': -1},
                        {'delay': float('nan')}, {'max_pages': True}, {'text_limit': 10}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                CrawlOptions(**options)

    def test_total_timeout_is_reported(self):
        class Slow(FakeBrowser):
            async def render(self, url):
                await asyncio.sleep(2)
        with patch('pagesurvey.crawler.Browser', Slow):
            result = asyncio.run(crawl('https://example.test/', CrawlOptions(delay=0, total_timeout=1)))
        self.assertEqual(result['stop_reason'], 'time_limit')


class ExportTests(unittest.TestCase):
    def test_json_unicode_and_markdown_escaping(self):
        result = {'start_url': 'https://example.test/', 'stop_reason': 'complete', 'pages': [
            {'url':'https://example.test/', 'title':'<script>Test</script>', 'text':'![tracking](https://other.example/pixel) — café', 'links':[]}]}
        self.assertEqual(json.loads(to_json(result)), result)
        markdown = to_markdown(result)
        self.assertNotIn('<script>', markdown)
        self.assertNotIn('![tracking]', markdown)
        self.assertIn('café', markdown)

    def test_cli_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / 'survey.json'
            target.write_text('preserve', encoding='utf-8')
            report = {'start_url':'https://example.test/', 'stop_reason':'complete', 'pages':[]}
            with patch('pagesurvey.cli.crawl', new=AsyncMock(return_value=report)) as crawler, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as exit_info:
                    main(['https://example.test/', '--output', str(target)])
            self.assertEqual(exit_info.exception.code, 2)
            self.assertEqual(target.read_text(), 'preserve')
            crawler.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
