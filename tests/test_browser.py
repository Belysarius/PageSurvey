import asyncio
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from pagesurvey import CrawlOptions, crawl, to_json
from pagesurvey.browser import Browser
from pagesurvey.urls import PolicyError


class FixtureBrowser(Browser):
    robots_status = 200
    robots_text = 'User-agent: *\nDisallow: /blocked\n'
    served = []

    async def _continue(self, route):
        path = urlsplit(route.request.url).path
        self.served.append((route.request.method, path))
        if path == '/robots.txt':
            await route.fulfill(status=self.robots_status, content_type='text/plain', body=self.robots_text)
        elif path in {'/', '/about'}:
            name = 'index.html' if path == '/' else 'about.html'
            await route.fulfill(content_type='text/html', body=(ROOT / 'tests/fixtures' / name).read_text())
        elif path == '/pixel.svg':
            await route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="blue"/></svg>')
        elif path == '/redirect':
            await route.fulfill(status=302, headers={'Location':'/about'})
        elif path == '/plain':
            await route.fulfill(content_type='text/plain', body='Not an HTML page')
        else:
            await route.fulfill(status=404, content_type='text/plain', body='Synthetic missing page')


class BrowserTests(unittest.TestCase):
    def run_fixture(self, cls=FixtureBrowser, **options):
        cls.served = []
        with patch('pagesurvey.browser.public_addresses', new=AsyncMock(return_value=['93.184.216.34'])), patch('pagesurvey.crawler.Browser', cls):
            return asyncio.run(crawl('https://example.test/', CrawlOptions(delay=0, **options)))

    def test_real_chromium_render_extraction_and_request_policy(self):
        result = self.run_fixture(max_depth=1)
        first = result['pages'][0]
        self.assertEqual(first['title'], 'Example studio')
        self.assertEqual(first['headings'][0]['text'], 'Rendered heading')
        self.assertNotIn('HIDDEN_FIXTURE_VALUE', first['text'])
        self.assertNotIn('FORM_FIXTURE_VALUE', first['text'])
        self.assertEqual(first['images'][0]['url'], 'https://example.test/pixel.svg')
        self.assertEqual(first['images'][0]['width'], 80)
        self.assertEqual(sum(link['url']=='https://example.test/about' for link in first['links']), 1)
        self.assertEqual(result['skipped_robots'], 1)
        self.assertEqual(result['pages'][-1]['error'], 'http_error')
        self.assertNotIn(('GET', '/blocked'), FixtureBrowser.served)
        self.assertNotIn(('POST', '/write'), FixtureBrowser.served)
        self.assertNotIn(('GET', '/track'), FixtureBrowser.served)
        if os.getenv('PAGESURVEY_WRITE_EXAMPLE') == '1':
            (ROOT / 'examples').mkdir(exist_ok=True)
            (ROOT / 'examples/survey.json').write_text(to_json(result), encoding='utf-8', newline='\n')

    def test_missing_robots_allows_start_page(self):
        class MissingRobots(FixtureBrowser): robots_status = 404
        result = self.run_fixture(MissingRobots, max_depth=0)
        self.assertEqual(len(result['pages']), 1)

    def test_denied_robots_prevents_page_request(self):
        class DeniedRobots(FixtureBrowser): robots_status = 403
        result = self.run_fixture(DeniedRobots)
        self.assertEqual(result['pages'], [])
        self.assertEqual(DeniedRobots.served, [('GET','/robots.txt')])

    def test_unavailable_robots_stops_crawl(self):
        class FailedRobots(FixtureBrowser): robots_status = 503
        with self.assertRaisesRegex(PolicyError, 'robots_unavailable'):
            self.run_fixture(FailedRobots)

    def test_robots_delay_returned(self):
        class DelayedRobots(FixtureBrowser): robots_text = 'User-agent: *\nCrawl-delay: 2\n'
        async def run():
            options = CrawlOptions(delay=0)
            with patch('pagesurvey.browser.public_addresses', new=AsyncMock(return_value=['93.184.216.34'])):
                async with DelayedRobots('https://example.test/', options) as browser:
                    self.assertEqual(await browser.load_robots(), 2)
        asyncio.run(run())

    def test_redirect_and_non_html_are_not_extracted(self):
        async def run():
            with patch('pagesurvey.browser.public_addresses', new=AsyncMock(return_value=['93.184.216.34'])):
                FixtureBrowser.served = []
                async with FixtureBrowser('https://example.test/', CrawlOptions()) as browser:
                    await browser.load_robots()
                    with self.assertRaises(Exception):
                        await browser.render('https://example.test/redirect')
                    self.assertNotIn(('GET','/about'), FixtureBrowser.served)
                    result = await browser.render('https://example.test/plain')
                    self.assertEqual(result['error'], 'unsupported_content_type')
                    self.assertNotIn('text', result)
        asyncio.run(run())

    def test_extracted_text_is_capped(self):
        result = self.run_fixture(max_depth=0, text_limit=100)
        self.assertLessEqual(len(result['pages'][0]['text']), 100)
        self.assertTrue(result['pages'][0]['text_truncated'])


if __name__ == '__main__':
    unittest.main()
