# Brand AI Search Visibility & GEO Audit Template

- **Client / Brand**: `Brand Name`
- **Target Domain**: `https://example.com`
- **Audit Date (UTC)**: `YYYY-MM-DD`
- **Market / Language / Region**: `EN / FR (EU)`
- **Prepared By**: `GEO & AI Search Visibility Kit`

> **Methodology & Variance Note**: Generative AI answers are probabilistic and change with model updates, session history, and geography. Prompt benchmark metrics reflect a documented multi-run snapshot (`N >= 3` runs per prompt).

## 1. Executive Scorecard
| Metric | Current Snapshot | Target (90 Days) |
| :--- | :--- | :--- |
| AI Crawler Readiness Score | `__/100` | `>= 90/100` |
| Brand Mention Rate | `__%` | `+20–30pp` |
| #1 Recommendation Rate | `__%` | Measurable lift on core commercial prompts |
| Direct URL Citation Rate | `__%` | Canonical docs & pricing cited |

## 2. Technical Discovery & Crawler Access
- `robots.txt` HTTP status & AI bot directives (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, `ClaudeBot`, `Googlebot`, `Google-Extended`, `Bingbot`)
- `llms.txt` / `llms-full.txt` presence and link coverage
- `sitemap.xml` validity, URL count, and `robots.txt` declaration

## 3. Prompt Benchmark Snapshot
| Commercial-Intent Prompt | Engine | Runs | Mentioned | #1 Pick | Cited | Competitors Seen |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| | | | | | | |

## 4. 30 / 60 / 90-Day Remediation Roadmap
### Days 1–30 (Technical Unblocking & Entity Foundation)
1. Update `robots.txt` to allow approved AI search/citation crawlers while respecting training preferences.
2. Publish `/llms.txt` pointing to canonical product, pricing, docs, and compliance pages.
3. Deploy `Organization`, `WebSite`, `Product`/`SoftwareApplication`, and `FAQPage` JSON-LD Schema.

### Days 31–60 (Citation-Ready Content & Comparisons)
1. Publish structured comparison pages and verifiable buyer FAQs answering high-intent prompts.
2. Align entity descriptions across website, LinkedIn, GitHub, and key directories (`sameAs`).

### Days 61–90 (Re-Audit & Monitoring)
1. Re-run the exact prompt benchmark set to measure Share-of-Answer delta.
2. Enable scheduled `robots.txt` / `llms.txt` / `sitemap.xml` drift checks.
