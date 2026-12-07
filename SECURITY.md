# Security

Report security issues privately to monjashid@gmail.com. Include a minimal,
synthetic reproduction and the affected version; do not send real credentials,
account data or confidential crawl results.

PageSurvey runs website JavaScript inside Chromium. Its network policy limits
ordinary page requests but does not make an untrusted browser workload a safe
multi-tenant service. Keep Chromium and Playwright updated and use suitable OS
isolation when operating on untrusted sites. No hosted service is included.

The default crawler rejects local/private destinations, pins DNS, blocks
cross-origin requests and only permits GET/HEAD. Do not remove these guards to
handle an inaccessible site. Redirects and authenticated sessions are outside
the supported scope.

Output may contain information present on the crawled public page. Review it
before publishing. Exception messages from browser/page failures are not copied
into reports.
