# Outreach, Delivery & Compliance SOP

## 1. End-to-End Lead Magnet Workflow
1. **Select ICP Prospects**: Focus on SMBs and cross-border brands with clear commercial search intent (SaaS, B2B services, specialty e-commerce) rather than broad cold lists.
2. **Run Public Technical Audit**: Execute `scripts/audit_crawlers.py` against publicly accessible discovery files (`robots.txt`, `llms.txt`, `sitemap.xml`).
3. **Run Small Prompt Benchmark**: Test 5–10 commercial-intent prompts across ChatGPT Search, Perplexity, and Google AI Overviews (3 runs each) and record results in `prompt_benchmark.json`.
4. **Generate Executive PDF**: Run `scripts/export_report.py`, inspect `client_report.html` in browser Print Preview, and save as PDF.
5. **Human-Reviewed Outreach**: Share 2–3 concrete, verifiable findings (e.g., "`OAI-SearchBot` is currently disallowed in `robots.txt` and `/llms.txt` returns 404") and offer the PDF on request or attach only where permitted.

## 2. Hard Compliance & Quality Guardrails
- **No Fully Autonomous Cold Blasts**: Agents may research public company pages and draft messages, but a human must review and approve every outbound message before sending.
- **EU / GDPR & B2B Transparency**:
  - Maintain a suppression / opt-out ledger (`opted_out_domains.csv`) and honor opt-outs immediately.
  - Record the public source of business contact details and minimize personal data stored.
  - Include clear disclosure when AI-generated summaries or automated monitoring reports are delivered.
- **Honest Metrics**:
  - Never promise guaranteed `#1` rankings in ChatGPT or Google AI Overviews.
  - Always state benchmark date, region, engine, and sample size alongside Share-of-Answer percentages.
