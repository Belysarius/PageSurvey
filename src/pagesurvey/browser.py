"""An isolated Chromium context with a narrow request policy."""
import asyncio
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .urls import PolicyError, normalize_url, origin, public_addresses

USER_AGENT = "PageSurvey/0.1 (+https://github.com/Belysarius/PageSurvey)"
EXTRACT = Path(__file__).with_name("extract.js").read_text(encoding="utf-8")


class Browser:
    def __init__(self, start_url, options):
        self.start_url, self.options = start_url, options
        self.allowed_origin = origin(start_url)
        self.robots = None
        self.pw = self.browser = self.context = None
        self.requests = 0
        self.navigation_target = None
        self.active_page = None

    async def __aenter__(self):
        addresses = await public_addresses(self.start_url)
        from playwright.async_api import async_playwright
        try:
            self.pw = await async_playwright().start()
            host = urlsplit(self.start_url).hostname
            ip = f"[{addresses[0]}]" if ":" in addresses[0] else addresses[0]
            self.browser = await self.pw.chromium.launch(args=[
                "--disable-quic", "--no-proxy-server", "--disable-background-networking",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                f"--host-resolver-rules=MAP {host} {ip}, MAP * ~NOTFOUND",
            ])
            self.context = await self.browser.new_context(
                user_agent=USER_AGENT, service_workers="block", accept_downloads=False)
            self.context.set_default_timeout(self.options.page_timeout * 1000)
            await self.context.route_web_socket("**/*", lambda websocket: websocket.close())
            await self.context.route("**/*", self._dispatch)
            return self
        except BaseException:
            await self.close()
            raise

    async def close(self):
        try:
            if self.browser:
                await self.browser.close()
        finally:
            if self.pw:
                await self.pw.stop()

    async def __aexit__(self, *_):
        await self.close()

    async def _continue(self, route):
        await route.continue_()

    async def _dispatch(self, route):
        request = route.request
        try:
            normalized = normalize_url(request.url)
            self.requests += 1
            if (request.method not in {"GET", "HEAD"} or origin(normalized) != self.allowed_origin
                    or self.requests > self.options.max_pages * 150 + 50):
                raise PolicyError("request_blocked")
            # Only the requested top-level document may navigate; popups and redirects
            # require a separate crawl, not an automatic expansion of this request.
            if request.is_navigation_request() and (normalized != self.navigation_target
                    or request.frame.parent_frame is not None or request.frame.page != self.active_page):
                raise PolicyError("navigation_blocked")
            if self.robots is None and normalized != self.navigation_target:
                raise PolicyError("robots_not_loaded")
            if self.robots is not None and not self.robots.can_fetch(USER_AGENT, request.url):
                raise PolicyError("robots_disallowed")
            await self._continue(route)
        except PolicyError:
            await route.abort("blockedbyclient")

    async def load_robots(self):
        scheme, host = self.allowed_origin
        url = f"{scheme}://{host}/robots.txt"
        page = await self.context.new_page()
        self.active_page = page
        self.navigation_target = url
        try:
            response = await page.goto(url, wait_until="domcontentloaded")
            if response is None:
                raise PolicyError("robots_unavailable")
            parser = RobotFileParser(url)
            if response.status in {401, 403}:
                parser.parse(["User-agent: *", "Disallow: /"])
            elif response.status in {404, 410}:
                parser.parse([])
            elif 200 <= response.status < 300:
                body = await response.text()
                if len(body) > 256000:
                    raise PolicyError("robots_too_large")
                parser.parse(body.splitlines())
            else:
                raise PolicyError("robots_unavailable")
            self.robots = parser
            rate = parser.request_rate(USER_AGENT)
            return max(float(parser.crawl_delay(USER_AGENT) or 0),
                       rate.seconds / rate.requests if rate and rate.requests else 0)
        except PolicyError:
            raise
        except Exception:
            raise PolicyError("robots_unavailable") from None
        finally:
            await page.close()

    def can_fetch(self, url):
        return self.robots is not None and self.robots.can_fetch(USER_AGENT, url)

    async def render(self, url):
        page = await self.context.new_page()
        self.active_page = page
        self.navigation_target = url
        try:
            response = await page.goto(url, wait_until="domcontentloaded")
            if response is None:
                return {"status_code": None, "error": "empty_response"}
            status = response.status
            if status >= 400:
                return {"status_code": status, "error": "http_error"}
            if "html" not in response.headers.get("content-type", "").lower():
                return {"status_code": status, "error": "unsupported_content_type"}
            await page.wait_for_timeout(100)
            for _ in range(4):
                await page.evaluate("window.scrollBy(0, window.innerHeight)")
                await page.wait_for_timeout(50)
            if normalize_url(page.url) != url:
                return {"status_code": status, "error": "unexpected_navigation"}
            data = await asyncio.wait_for(page.evaluate(EXTRACT, {"textLimit": self.options.text_limit}), 10)
            return {"status_code": status, **data}
        finally:
            await page.close()
