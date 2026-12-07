# PageSurvey

A small Python crawler for collecting readable summaries from public websites.
It renders pages in Chromium, follows same-origin links and exports JSON or Markdown.

**MIT licensed · Runs locally · No account or model API required**

## What it collects

- Page title, description and language.
- Rendered visible text and heading levels.
- Links, with internal/external labels.
- Observed image URLs, alt text and dimensions.
- HTTP status, crawl depth and fixed error codes.

The crawler checks `robots.txt`, observes its crawl delay/request rate, and limits
page count, traversal depth, extracted text and total runtime. Each crawl uses a
fresh browser context. Forms are not submitted and their contents are excluded
from the text summary.

## Install

Requires Python 3.11 or newer.

```sh
git clone https://github.com/Belysarius/PageSurvey.git
cd PageSurvey
python -m venv .venv
```

Activate the environment (`.venv\Scripts\Activate.ps1` in PowerShell, or
`source .venv/bin/activate` on macOS/Linux), then:

```sh
python -m pip install .
python -m playwright install chromium
```

The browser installation downloads Chromium. On Linux, Playwright may also
require system browser dependencies.

## Command line

```sh
pagesurvey https://example.com/ --max-pages 5 --max-depth 1
pagesurvey https://example.com/ --max-pages 1 --format markdown --output survey.md
```

`--output` creates a new file and refuses to overwrite an existing one. Omitting
it writes the result to stdout. The default delay is one second between document
requests; a longer robots delay takes precedence. Successful runs return exit
code 0, partial page failures/time limits return 1, and setup/policy errors return 2.

## Python

```python
import asyncio
from pagesurvey import CrawlOptions, crawl, to_json

async def main():
    result = await crawl(
        "https://example.com/",
        CrawlOptions(max_pages=5, max_depth=1, delay=1.0),
    )
    print(to_json(result))

asyncio.run(main())
```

See [the synthetic example](examples/survey.json) for the JSON shape. It is
generated from the included browser fixture, not from a customer website.

## Scope and limitations

- Public HTTP(S) URLs on standard ports only. Private/local destinations and
  mixed public/private DNS results are rejected; Chromium is pinned to the
  admitted address for the crawl.
- Same-origin GET/HEAD requests only. External assets, WebSockets, service
  workers, subframe navigation and other request methods are blocked.
- Use the destination's canonical URL: redirects are deliberately blocked,
  including redirects to a different path on the same site.
- Query strings and fragments are removed from crawled and exported URLs.
  Sites requiring query-based routes or signed image URLs may be incomplete.
- A missing robots file (404/410) permits crawling. Access denial (401/403)
  denies it. Other robots failures stop the crawl. This uses Python's standard
  `RobotFileParser`, whose rules support is limited; it is not a complete
  RFC-conformance implementation.
- A bounded scroll/wait helps ordinary JavaScript and lazy-loaded pages;
  interaction-heavy or CDN-dependent sites can produce incomplete summaries.
- Observed external links/images are metadata, not independently fetched or
  verified destinations. Redirected pages may have no HTTP status in the report.
- Website text is untrusted content. Review exports before sharing or passing
  them to another system. Markdown exports escape markup and do not embed images.

The browser executes the target website's JavaScript. The request restrictions
are not a container security sandbox. Run this as an owner-operated local tool;
do not expose it as an unauthenticated public crawling service. See
[SECURITY.md](SECURITY.md).

## Tests

```sh
python -m pip install -e .
python -m playwright install chromium
python -m unittest discover -s tests -v
```

Tests use synthetic HTML and intercepted browser requests. They do not crawl
external websites or require API credentials. The browser tests require Chromium
and fail if it has not been installed.

## Contributing

Focused improvements and bug reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

Built by Jashid. [MIT license](LICENSE).
