# Scripts Directory

All scripts use the Python 3.10+ standard library (no third-party `pip install` required to run).

| Script | Purpose | Key Outputs |
| :--- | :--- | :--- |
| `audit_crawlers.py` | Fetches and audits `robots.txt`, `llms.txt`, `llms-full.txt`, and `sitemap.xml` across 14 AI/search crawlers | JSON audit payload + Markdown summary |
| `generate_assets.py` | Generates `llms.txt` and JSON-LD structured data (`Organization`, `WebSite`, `FAQPage`, `Product`/`SoftwareApplication`) | `llms.txt`, `schema_*.json`, `schema_snippet.html` |
| `export_report.py` | Merges crawler audit JSON + prompt benchmark JSON into a client deliverable | Executive Markdown + print-to-PDF HTML report |

## Example Pipeline
```bash
python scripts/audit_crawlers.py --domain example.com --out-json output/audit.json
python scripts/export_report.py --audit output/audit.json --benchmark examples/prompt_benchmark.example.json --out-md output/report.md --out-html output/report.html
```
