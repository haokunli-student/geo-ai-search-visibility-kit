#!/usr/bin/env python3
"""Render a client-ready Markdown and print-to-PDF HTML AI Search Visibility report.

Combines output from audit_crawlers.py with a structured prompt benchmark JSON.
Standard-library only (Python 3.10+).
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional


def summarize_benchmark(benchmark: Dict[str, Any]) -> Dict[str, Any]:
    entries = benchmark.get("entries") or []
    total_runs = 0
    total_mentions = 0
    total_rank1 = 0
    total_citations = 0

    by_engine: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"runs": 0, "mentions": 0, "rank1": 0, "citations": 0}
    )

    for item in entries:
        runs = int(item.get("runs", 1))
        mentions = int(item.get("mentioned_count", 0))
        rank1 = int(item.get("rank1_count", 0))
        citations = int(item.get("cited_count", 0))
        engine = str(item.get("engine", "Unknown"))

        total_runs += runs
        total_mentions += mentions
        total_rank1 += rank1
        total_citations += citations

        by_engine[engine]["runs"] += runs
        by_engine[engine]["mentions"] += mentions
        by_engine[engine]["rank1"] += rank1
        by_engine[engine]["citations"] += citations

    def pct(num: int, den: int) -> float:
        return round((num / den) * 100.0, 1) if den > 0 else 0.0

    engine_rows = []
    for eng, stats in sorted(by_engine.items()):
        engine_rows.append(
            {
                "engine": eng,
                "runs": stats["runs"],
                "mention_rate_pct": pct(stats["mentions"], stats["runs"]),
                "rank1_rate_pct": pct(stats["rank1"], stats["runs"]),
                "citation_rate_pct": pct(stats["citations"], stats["runs"]),
            }
        )

    return {
        "total_prompts": len(entries),
        "total_runs": total_runs,
        "mention_rate_pct": pct(total_mentions, total_runs),
        "rank1_rate_pct": pct(total_rank1, total_runs),
        "citation_rate_pct": pct(total_citations, total_runs),
        "by_engine": engine_rows,
    }


def build_priority_actions(audit: Dict[str, Any], bench_summary: Dict[str, Any]) -> List[str]:
    actions: List[str] = []
    blocked_bots = [b["bot"] for b in audit.get("bots", []) if b.get("status") == "BLOCKED"]
    if blocked_bots:
        actions.append(
            f"Review and unblock high-intent AI discovery bots in robots.txt (currently blocked: {', '.join(blocked_bots[:5])})."
        )
    if not audit.get("llms", {}).get("present"):
        actions.append("Publish a curated /llms.txt file linking to canonical product, pricing, docs, and comparison pages.")
    if not audit.get("sitemap", {}).get("present"):
        actions.append("Deploy a clean XML sitemap and declare it via a 'Sitemap:' directive in robots.txt.")
    elif not audit.get("sitemap", {}).get("declared_in_robots"):
        actions.append("Add a 'Sitemap:' directive in robots.txt pointing to your active XML sitemap.")

    if bench_summary["mention_rate_pct"] < 50.0:
        actions.append(
            "Strengthen entity clarity with Organization, WebSite, Product, and FAQPage JSON-LD markup plus verifiable comparison pages."
        )
    if bench_summary["rank1_rate_pct"] < 25.0:
        actions.append(
            "Publish evidence-backed category guides, third-party citations, and structured buyer FAQs targeting commercial-intent prompts."
        )

    if not actions:
        actions.append("Maintain monthly Share-of-Answer monitoring and audit llms.txt / Schema drift after major site releases.")
    return actions


def render_markdown_report(
    audit: Dict[str, Any],
    benchmark: Dict[str, Any],
    contact_name: str = "GEO Advisory Team",
    contact_email: str = "hello@example.com",
    booking_url: str = "",
) -> str:
    summary = summarize_benchmark(benchmark)
    actions = build_priority_actions(audit, summary)
    brand = benchmark.get("brand_name") or audit.get("domain", "Target Brand")

    lines: List[str] = [
        f"# AI Search Visibility & GEO Health Check — {brand}",
        "",
        f"- **Domain**: `{audit['domain']}`",
        f"- **Crawler Audit Date (UTC)**: `{audit['audited_at_utc']}`",
        f"- **Prompt Benchmark Window**: `{benchmark.get('benchmark_date', 'N/A')}` | **Market/Region**: `{benchmark.get('region', 'N/A')}`",
        f"- **Crawler Readiness Score**: **{audit['readiness_score']} / 100**",
        f"- **Brand Mention Rate**: **{summary['mention_rate_pct']}%** ({summary['total_runs']} total prompt runs)",
        f"- **#1 Recommendation Rate**: **{summary['rank1_rate_pct']}%**",
        f"- **Direct URL Citation Rate**: **{summary['citation_rate_pct']}%**",
        "",
        "> **Methodology Caveat**: Generative AI outputs are non-deterministic and vary by session, geography, and model version. Metrics below represent a point-in-time snapshot across logged prompt runs.",
        "",
        "## 1. Technical AI Crawler Readiness",
        f"- `robots.txt`: HTTP `{audit['robots']['status']}` ({'OK' if audit['robots']['ok'] else 'Issue'})",
        f"- `llms.txt`: {'Present' if audit['llms']['present'] else 'Missing'} ({audit['llms']['link_count']} links)",
        f"- `sitemap.xml`: `{audit['sitemap']['kind']}` ({audit['sitemap']['entry_count']} entries)",
        "",
        "### Key Technical Findings",
    ]
    for finding in audit.get("findings", []) or ["No critical crawler blockers detected."]:
        lines.append(f"- {finding}")

    lines.extend(
        [
            "",
            "## 2. Share-of-Answer by AI Engine",
            "| Engine | Runs | Mention Rate | #1 Recommendation Rate | URL Citation Rate |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in summary["by_engine"]:
        lines.append(
            f"| {row['engine']} | {row['runs']} | {row['mention_rate_pct']}% | {row['rank1_rate_pct']}% | {row['citation_rate_pct']}% |"
        )

    lines.extend(
        [
            "",
            "## 3. Prompt-Level Benchmark Log",
            "| Prompt / Commercial Intent | Engine | Runs | Mentioned | #1 Pick | Cited | Top Competitors Seen |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
    )
    for item in benchmark.get("entries", []):
        comps = ", ".join(item.get("competitors_mentioned") or []) or "—"
        lines.append(
            f"| {item['query']} | {item['engine']} | {item.get('runs', 1)} | {item.get('mentioned_count', 0)} | {item.get('rank1_count', 0)} | {item.get('cited_count', 0)} | {comps} |"
        )

    lines.extend(["", "## 4. Priority 30-Day Remediation Plan"])
    for idx, act in enumerate(actions, start=1):
        lines.append(f"{idx}. {act}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## Next Step: 15-Minute GEO Remediation Walkthrough",
            f"Prepared by **{contact_name}** (`{contact_email}`).",
        ]
    )
    if booking_url:
        lines.append(f"Book a walkthrough: {booking_url}")

    lines.append("")
    return "\n".join(lines)


def render_html_report(
    audit: Dict[str, Any],
    benchmark: Dict[str, Any],
    contact_name: str = "GEO Advisory Team",
    contact_email: str = "hello@example.com",
    booking_url: str = "",
) -> str:
    summary = summarize_benchmark(benchmark)
    actions = build_priority_actions(audit, summary)
    brand = html.escape(str(benchmark.get("brand_name") or audit.get("domain", "Target Brand")))
    domain = html.escape(str(audit.get("domain", "")))
    audit_date = html.escape(str(audit.get("audited_at_utc", "")))
    bench_date = html.escape(str(benchmark.get("benchmark_date", "N/A")))
    region = html.escape(str(benchmark.get("region", "N/A")))
    safe_contact_name = html.escape(contact_name)
    safe_contact_email = html.escape(contact_email)
    safe_booking_url = html.escape(booking_url)

    finding_items = "".join(
        f"<li>{html.escape(str(f))}</li>"
        for f in (audit.get("findings") or ["No critical crawler blockers detected."])
    )
    action_items = "".join(f"<li>{html.escape(a)}</li>" for a in actions)

    engine_rows = "".join(
        f"<tr><td>{html.escape(r['engine'])}</td><td>{r['runs']}</td>"
        f"<td>{r['mention_rate_pct']}%</td><td>{r['rank1_rate_pct']}%</td>"
        f"<td>{r['citation_rate_pct']}%</td></tr>"
        for r in summary["by_engine"]
    )

    bot_rows = "".join(
        f"<tr><td><code>{html.escape(b['bot'])}</code></td><td>{html.escape(b['vendor'])}</td>"
        f"<td>{html.escape(b['role'])}</td>"
        f"<td class='status-{html.escape(b['status'].lower())}'>{html.escape(b['status'])}</td>"
        f"<td>{'Explicit' if b['explicit_rule'] else 'Inherited (*)'}</td></tr>"
        for b in audit.get("bots", [])
    )

    prompt_rows = "".join(
        f"<tr><td>{html.escape(str(e['query']))}</td><td>{html.escape(str(e['engine']))}</td>"
        f"<td>{int(e.get('runs', 1))}</td><td>{int(e.get('mentioned_count', 0))}</td>"
        f"<td>{int(e.get('rank1_count', 0))}</td><td>{int(e.get('cited_count', 0))}</td>"
        f"<td>{html.escape(', '.join(e.get('competitors_mentioned') or []) or '—')}</td></tr>"
        for e in benchmark.get("entries", [])
    )

    booking_html = (
        f" &nbsp;|&nbsp; <a href='{safe_booking_url}'>{safe_booking_url}</a>"
        if safe_booking_url
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AI Search Visibility Audit — {brand}</title>
  <style>
    :root {{
      --ink: #111827;
      --muted: #4b5563;
      --border: #e5e7eb;
      --bg: #ffffff;
      --panel: #f9fafb;
      --accent: #1d4ed8;
      --accent-soft: #eff6ff;
      --ok: #15803d;
      --bad: #b91c1c;
    }}
    * {{ box-sizing: border-box; }}
    @page {{
      size: A4;
      margin: 0;
    }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: var(--ink);
      background: var(--bg);
      margin: 0 auto;
      max-width: 960px;
      padding: 36px 28px 56px;
      line-height: 1.55;
    }}
    .report-header {{
      border-bottom: 2px solid var(--ink);
      padding-bottom: 14px;
      margin-bottom: 20px;
    }}
    .eyebrow {{
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 4px;
    }}
    h1 {{
      font-size: 28px;
      line-height: 1.2;
      margin: 0 0 8px;
      word-break: keep-all;
    }}
    h2 {{
      font-size: 17px;
      margin: 26px 0 10px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 5px;
      break-after: avoid;
    }}
    .meta {{ color: var(--muted); font-size: 12.5px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      margin: 18px 0;
    }}
    .kpi {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px;
    }}
    .kpi-label {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
    .kpi-value {{ font-size: 24px; font-weight: 700; color: var(--accent); margin-top: 4px; }}
    .caveat {{
      background: var(--accent-soft);
      border-left: 4px solid var(--accent);
      padding: 10px 14px;
      font-size: 12.5px;
      color: #1e3a8a;
      margin: 16px 0;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin-top: 8px; }}
    th, td {{ border: 1px solid var(--border); padding: 7px 9px; text-align: left; vertical-align: top; }}
    th {{ background: var(--panel); font-weight: 600; }}
    .status-allowed {{ color: var(--ok); font-weight: 600; }}
    .status-blocked {{ color: var(--bad); font-weight: 600; }}
    .status-unknown {{ color: var(--muted); font-weight: 600; }}
    ul, ol {{ padding-left: 20px; font-size: 13.5px; }}
    li {{ margin-bottom: 6px; }}
    .cta-box {{
      margin-top: 28px;
      padding: 16px 18px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-left: 4px solid var(--accent);
      border-radius: 8px;
      break-inside: avoid;
    }}
    .cta-title {{ font-size: 15px; font-weight: 700; margin: 0 0 6px; color: var(--ink); }}
    .cta-copy {{ font-size: 13px; color: var(--muted); margin: 0 0 8px; }}
    .cta-contact {{ font-size: 13px; font-weight: 600; color: var(--ink); }}
    .cta-contact a {{ color: var(--accent); text-decoration: none; }}
    @media print {{
      body {{
        padding: 16mm 15mm;
        max-width: none;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
      }}
      .kpi-grid, .cta-box, .caveat {{ break-inside: avoid; }}
      h2 {{ break-after: avoid; }}
      table {{ page-break-inside: auto; }}
      tr {{ page-break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="report-header">
    <div class="eyebrow">AI Search Visibility &amp; GEO Health Check</div>
    <h1>{brand}</h1>
    <div class="meta">
      Domain: <strong>{domain}</strong> &nbsp;|&nbsp;
      Crawler Audit (UTC): {audit_date} &nbsp;|&nbsp;
      Prompt Benchmark: {bench_date} ({region})
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Crawler Readiness</div>
      <div class="kpi-value">{audit['readiness_score']} / 100</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Brand Mention Rate</div>
      <div class="kpi-value">{summary['mention_rate_pct']}%</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">#1 Recommendation</div>
      <div class="kpi-value">{summary['rank1_rate_pct']}%</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">URL Citation Rate</div>
      <div class="kpi-value">{summary['citation_rate_pct']}%</div>
    </div>
  </div>

  <div class="caveat">
    <strong>Methodology Note:</strong> Generative AI responses are non-deterministic and vary by location, date, and model version.
    Prompt metrics reflect {summary['total_runs']} logged runs across {summary['total_prompts']} commercial-intent queries.
  </div>

  <h2>1. Key Technical Findings</h2>
  <ul>{finding_items}</ul>

  <h2>2. Share-of-Answer by AI Engine</h2>
  <table>
    <thead>
      <tr><th>Engine</th><th>Runs</th><th>Mention Rate</th><th>#1 Pick Rate</th><th>URL Citation Rate</th></tr>
    </thead>
    <tbody>{engine_rows}</tbody>
  </table>

  <h2>3. AI &amp; Search Crawler Access Matrix</h2>
  <table>
    <thead>
      <tr><th>Crawler</th><th>Vendor</th><th>Role</th><th>Root Access</th><th>Rule Source</th></tr>
    </thead>
    <tbody>{bot_rows}</tbody>
  </table>

  <h2>4. Prompt-Level Benchmark Log</h2>
  <table>
    <thead>
      <tr><th>Query / Intent</th><th>Engine</th><th>Runs</th><th>Mentioned</th><th>#1 Pick</th><th>Cited</th><th>Competitors Seen</th></tr>
    </thead>
    <tbody>{prompt_rows}</tbody>
  </table>

  <h2>5. Priority 30-Day Remediation Plan</h2>
  <ol>{action_items}</ol>

  <div class="cta-box">
    <div class="cta-title">Next Step: 15-Minute GEO Remediation Walkthrough</div>
    <p class="cta-copy">
      Want a hands-on implementation plan to unblock AI discovery crawlers, deploy <code>/llms.txt</code> and JSON-LD Schema,
      and track monthly Share-of-Answer gains across ChatGPT, Perplexity, and Google AI Overviews?
    </p>
    <div class="cta-contact">
      Prepared by {safe_contact_name} &nbsp;|&nbsp;
      <a href="mailto:{safe_contact_email}">{safe_contact_email}</a>{booking_html}
    </div>
  </div>
</body>
</html>
"""


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export Markdown and print-ready HTML AI Search Visibility reports.")
    parser.add_argument("--audit", required=True, type=Path, help="Path to crawler_audit.json")
    parser.add_argument("--benchmark", required=True, type=Path, help="Path to prompt_benchmark.json")
    parser.add_argument("--out-md", type=Path, help="Optional output Markdown path")
    parser.add_argument("--out-html", type=Path, help="Optional output print-ready HTML path")
    parser.add_argument("--contact-name", default="GEO Advisory Team", help="Sender or studio name shown in the CTA footer")
    parser.add_argument("--contact-email", default="hello@example.com", help="Contact email shown in the CTA footer")
    parser.add_argument("--booking-url", default="", help="Optional calendar or inquiry URL shown in the CTA footer")
    args = parser.parse_args(argv)

    audit = json.loads(args.audit.read_text(encoding="utf-8"))
    benchmark = json.loads(args.benchmark.read_text(encoding="utf-8"))

    md = render_markdown_report(
        audit,
        benchmark,
        contact_name=args.contact_name,
        contact_email=args.contact_email,
        booking_url=args.booking_url,
    )
    html_doc = render_html_report(
        audit,
        benchmark,
        contact_name=args.contact_name,
        contact_email=args.contact_email,
        booking_url=args.booking_url,
    )

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md, encoding="utf-8")
    if args.out_html:
        args.out_html.parent.mkdir(parents=True, exist_ok=True)
        args.out_html.write_text(html_doc, encoding="utf-8")

    if not args.out_md and not args.out_html:
        print(md)
    else:
        print("Exported client visibility report successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
