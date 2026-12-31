# GEO & AI Search Visibility Kit

An English, zero-dependency Python starter toolkit and managed-service framework for **Generative Engine Optimization (GEO) / AI Search Visibility** audits, crawler readiness checks, `llms.txt` & JSON-LD generation, batch prospect screening, and print-ready client PDF reporting.

## What Is Included
- **AI Crawler & Indexing Auditor (`scripts/audit_crawlers.py`)**: Inspects `/robots.txt`, `/llms.txt`, `/llms-full.txt`, and `/sitemap.xml` across 14 major AI & search crawlers (`GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, `ClaudeBot`, `Google-Extended`, `Googlebot`, `Bingbot`, etc.), computes a transparent **0–100 Readiness Score**, and exports JSON + Markdown.
- **Batch Prospect Screener (`scripts/batch_audit.py`)**: Reads a Sellbird / Jason AI / CRM CSV export or plain `domains.txt`, audits domains concurrently, ranks leads by GEO pain severity (`HIGH` / `MEDIUM` / `LOW`), and outputs a personalized `hook_summary` column ready for human-reviewed outreach.
- **Schema & `llms.txt` Generator (`scripts/generate_assets.py`)**: Generates `Organization`, `WebSite`, `FAQPage`, and optional `Product`/`SoftwareApplication` JSON-LD files, a copy-paste HTML snippet, and a spec-aligned `llms.txt` draft from a brand profile JSON.
- **Executive Client Report Builder (`scripts/export_report.py`)**: Combines crawler audit JSON with multi-engine prompt benchmark logs (ChatGPT, Perplexity, Google AI Overviews) into a **Markdown report** and a **print-ready HTML report** (zero-margin `@page` layout, eyebrow header, CTA footer; open in any browser → Print → Save as PDF).
- **AAS Skill Mapping & Compliance SOP**: Structured mapping (`skills/aas-skill-mapping.yaml`) for the 6 target AAS skills plus an EU/GDPR-aware outreach & human-review SOP (`docs/outreach-and-compliance-sop.md`).
- **Offline Test Suite & CI Template**: Unit tests (`tests/test_kit.py`), MIT `LICENSE`, and a ready-to-copy GitHub Actions workflow (`docs/ci-workflow.example.yml`).

## Quickstart (Python 3.10+, Standard Library Only)

```bash
# 1. Run offline unit tests
python -m unittest discover -s tests -v

# 2. Run a live AI crawler audit against a single target domain
python scripts/audit_crawlers.py --domain example.com --out-json output/crawler_audit.json --out-md output/crawler_audit.md

# 3. Batch-screen a Sellbird / CRM CSV or domains.txt list
python scripts/batch_audit.py --input examples/prospects.example.csv --out-csv output/batch_leads.csv --out-json-dir output/audits

# 4. Generate llms.txt and JSON-LD Schema assets from a brand profile
python scripts/generate_assets.py --config examples/brand_profile.example.json --out-dir output/assets

# 5. Build a client-ready Markdown & print-to-PDF HTML audit report
python scripts/export_report.py --audit examples/crawler_audit.example.json --benchmark examples/prompt_benchmark.example.json --out-md output/client_report.md --out-html output/client_report.html --contact-name "Your Name" --contact-email "your@email.com"
```

## Repository Layout
```text
geo-ai-search-visibility-kit/
├── LICENSE
├── README.md
├── docs/
│   ├── ci-workflow.example.yml
│   ├── monetization-and-scope.md
│   └── outreach-and-compliance-sop.md
├── examples/
│   ├── brand_profile.example.json
│   ├── crawler_audit.example.json
│   ├── prompt_benchmark.example.json
│   └── prospects.example.csv
├── scripts/
│   ├── README.md
│   ├── audit_crawlers.py
│   ├── batch_audit.py
│   ├── generate_assets.py
│   └── export_report.py
├── skills/
│   ├── README.md
│   └── aas-skill-mapping.yaml
├── templates/
│   └── client-audit-report.md
└── tests/
    └── test_kit.py
```

## Methodology & Compliance Notes
- **Non-determinism disclosure**: LLM answers vary by date, location, personalization, and model version. Always log run dates, regions, and sample counts (`runs >= 3` per prompt recommended) before presenting Share-of-Answer numbers to clients.
- **No unauthorized scraping**: `audit_crawlers.py` and `batch_audit.py` only fetch standard public discovery files (`robots.txt`, `llms.txt`, `sitemap.xml`) with an identifiable User-Agent and conservative timeouts.
- **B2B Outreach Guardrails**: Keep human approval in the loop before sending any audit PDF, maintain an explicit opt-out/suppression log, and include clear AI-assistance disclosures where required.

## License
Released under the [MIT License](LICENSE) — Copyright (c) 2026 Haokun LI.
