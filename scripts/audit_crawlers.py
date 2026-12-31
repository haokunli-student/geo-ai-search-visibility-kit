#!/usr/bin/env python3
"""Audit a domain's AI crawler readiness (robots.txt, llms.txt, sitemap.xml).

Standard-library only (Python 3.10+). Designed for reproducible GEO / AI Search
Visibility health checks.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

USER_AGENT = "GEO-Visibility-Auditor/0.1 (+https://github.com/haokunli-student/geo-ai-search-visibility-kit)"

TRACKED_BOTS: List[Dict[str, str]] = [
    {"name": "GPTBot", "vendor": "OpenAI", "role": "training_and_crawl"},
    {"name": "OAI-SearchBot", "vendor": "OpenAI", "role": "search_indexing"},
    {"name": "ChatGPT-User", "vendor": "OpenAI", "role": "live_citation"},
    {"name": "PerplexityBot", "vendor": "Perplexity", "role": "search_indexing"},
    {"name": "Perplexity-User", "vendor": "Perplexity", "role": "live_citation"},
    {"name": "ClaudeBot", "vendor": "Anthropic", "role": "training_and_crawl"},
    {"name": "Claude-Web", "vendor": "Anthropic", "role": "live_citation"},
    {"name": "anthropic-ai", "vendor": "Anthropic", "role": "training_and_crawl"},
    {"name": "Googlebot", "vendor": "Google", "role": "search_indexing"},
    {"name": "Google-Extended", "vendor": "Google", "role": "ai_training"},
    {"name": "Bingbot", "vendor": "Microsoft", "role": "search_indexing"},
    {"name": "Applebot", "vendor": "Apple", "role": "search_indexing"},
    {"name": "Applebot-Extended", "vendor": "Apple", "role": "ai_training"},
    {"name": "CCBot", "vendor": "Common Crawl", "role": "open_dataset"},
]

CRITICAL_DISCOVERY_BOTS = {
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "Googlebot",
    "Bingbot",
}


@dataclass
class FetchResult:
    url: str
    status: Optional[int]
    ok: bool
    content_type: str = ""
    body: str = ""
    error: str = ""


@dataclass
class BotDecision:
    bot: str
    vendor: str
    role: str
    allowed_root: Optional[bool]
    explicit_rule: bool
    status: str  # ALLOWED | BLOCKED | UNKNOWN


@dataclass
class LlmsEvaluation:
    present: bool
    url: str
    status: Optional[int]
    has_h1_title: bool
    has_blockquote_summary: bool
    section_count: int
    link_count: int
    char_count: int
    llms_full_present: bool = False


@dataclass
class SitemapEvaluation:
    present: bool
    url: str
    status: Optional[int]
    kind: str  # urlset | sitemapindex | invalid | missing
    entry_count: int
    declared_in_robots: List[str] = field(default_factory=list)


def normalize_base_url(domain_or_url: str) -> str:
    raw = domain_or_url.lstrip("\ufeff").strip()
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc or parsed.path.split("/")[0]
    return f"{scheme}://{netloc}".rstrip("/")


def fetch_url(url: str, timeout: float = 12.0, max_bytes: int = 1_500_000) -> FetchResult:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/plain, text/markdown, application/xml, text/xml, */*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            content_type = resp.headers.get("Content-Type", "")
            raw_bytes = resp.read(max_bytes)
            body = raw_bytes.decode("utf-8", errors="replace")
            return FetchResult(
                url=url,
                status=status,
                ok=200 <= status < 300,
                content_type=content_type,
                body=body,
            )
    except urllib.error.HTTPError as exc:
        return FetchResult(
            url=url,
            status=exc.code,
            ok=False,
            content_type=exc.headers.get("Content-Type", "") if exc.headers else "",
            error=f"HTTP {exc.code}: {exc.reason}",
        )
    except Exception as exc:  # noqa: BLE001
        return FetchResult(url=url, status=None, ok=False, error=str(exc))


def extract_robots_sitemaps(robots_text: str) -> List[str]:
    sitemaps: List[str] = []
    for line in robots_text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped.lower().startswith("sitemap:"):
            url = stripped.split(":", 1)[1].strip()
            if url and url not in sitemaps:
                sitemaps.append(url)
    return sitemaps


def extract_explicit_agents(robots_text: str) -> set[str]:
    agents: set[str] = set()
    for line in robots_text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped.lower().startswith("user-agent:"):
            agent = stripped.split(":", 1)[1].strip().lower()
            if agent and agent != "*":
                agents.add(agent)
    return agents


def parse_robots_for_bots(robots_text: str, base_url: str, robots_ok: bool) -> List[BotDecision]:
    if not robots_ok:
        return [
            BotDecision(
                bot=item["name"],
                vendor=item["vendor"],
                role=item["role"],
                allowed_root=None,
                explicit_rule=False,
                status="UNKNOWN",
            )
            for item in TRACKED_BOTS
        ]

    parser = urllib.robotparser.RobotFileParser()
    parser.parse(robots_text.splitlines())
    explicit_agents = extract_explicit_agents(robots_text)
    root_url = base_url.rstrip("/") + "/"

    decisions: List[BotDecision] = []
    for item in TRACKED_BOTS:
        bot_name = item["name"]
        allowed = parser.can_fetch(bot_name, root_url)
        explicit = bot_name.lower() in explicit_agents
        decisions.append(
            BotDecision(
                bot=bot_name,
                vendor=item["vendor"],
                role=item["role"],
                allowed_root=allowed,
                explicit_rule=explicit,
                status="ALLOWED" if allowed else "BLOCKED",
            )
        )
    return decisions


def evaluate_llms_txt(
    llms_fetch: FetchResult,
    llms_full_fetch: Optional[FetchResult] = None,
) -> LlmsEvaluation:
    if not llms_fetch.ok or not llms_fetch.body.strip():
        return LlmsEvaluation(
            present=False,
            url=llms_fetch.url,
            status=llms_fetch.status,
            has_h1_title=False,
            has_blockquote_summary=False,
            section_count=0,
            link_count=0,
            char_count=0,
            llms_full_present=bool(llms_full_fetch and llms_full_fetch.ok and llms_full_fetch.body.strip()),
        )

    text = llms_fetch.body
    is_html_soft404 = bool(re.search(r"<!doctype html|<html\b", text[:500], re.IGNORECASE))
    if is_html_soft404:
        return LlmsEvaluation(
            present=False,
            url=llms_fetch.url,
            status=llms_fetch.status,
            has_h1_title=False,
            has_blockquote_summary=False,
            section_count=0,
            link_count=0,
            char_count=0,
            llms_full_present=bool(
                llms_full_fetch
                and llms_full_fetch.ok
                and not re.search(r"<!doctype html|<html\b", llms_full_fetch.body[:500], re.IGNORECASE)
            ),
        )

    lines = text.splitlines()
    has_h1 = any(line.startswith("# ") for line in lines)
    has_quote = any(line.startswith("> ") for line in lines)
    sections = sum(1 for line in lines if line.startswith("## "))
    links = len(re.findall(r"\[[^\]]+\]\(https?://[^)]+\)", text))

    llms_full_ok = False
    if llms_full_fetch and llms_full_fetch.ok and llms_full_fetch.body.strip():
        if not re.search(r"<!doctype html|<html\b", llms_full_fetch.body[:500], re.IGNORECASE):
            llms_full_ok = True

    return LlmsEvaluation(
        present=True,
        url=llms_fetch.url,
        status=llms_fetch.status,
        has_h1_title=has_h1,
        has_blockquote_summary=has_quote,
        section_count=sections,
        link_count=links,
        char_count=len(text),
        llms_full_present=llms_full_ok,
    )


def parse_sitemap_xml(
    sitemap_fetch: FetchResult,
    declared_in_robots: List[str],
) -> SitemapEvaluation:
    if not sitemap_fetch.ok or not sitemap_fetch.body.strip():
        return SitemapEvaluation(
            present=False,
            url=sitemap_fetch.url,
            status=sitemap_fetch.status,
            kind="missing",
            entry_count=0,
            declared_in_robots=declared_in_robots,
        )

    try:
        root = ET.fromstring(sitemap_fetch.body.strip())
    except ET.ParseError:
        return SitemapEvaluation(
            present=False,
            url=sitemap_fetch.url,
            status=sitemap_fetch.status,
            kind="invalid",
            entry_count=0,
            declared_in_robots=declared_in_robots,
        )

    tag_local = root.tag.split("}", 1)[-1].lower()
    if tag_local == "urlset":
        count = sum(1 for child in root if child.tag.split("}", 1)[-1].lower() == "url")
        return SitemapEvaluation(
            present=True,
            url=sitemap_fetch.url,
            status=sitemap_fetch.status,
            kind="urlset",
            entry_count=count,
            declared_in_robots=declared_in_robots,
        )
    if tag_local == "sitemapindex":
        count = sum(1 for child in root if child.tag.split("}", 1)[-1].lower() == "sitemap")
        return SitemapEvaluation(
            present=True,
            url=sitemap_fetch.url,
            status=sitemap_fetch.status,
            kind="sitemapindex",
            entry_count=count,
            declared_in_robots=declared_in_robots,
        )

    return SitemapEvaluation(
        present=False,
        url=sitemap_fetch.url,
        status=sitemap_fetch.status,
        kind="invalid",
        entry_count=0,
        declared_in_robots=declared_in_robots,
    )


def compute_readiness_score(
    robots_ok: bool,
    bot_decisions: List[BotDecision],
    llms_eval: LlmsEvaluation,
    sitemap_eval: SitemapEvaluation,
) -> Tuple[int, List[str]]:
    """Compute a transparent 0-100 AI crawler readiness score and findings."""
    score = 0
    findings: List[str] = []

    if robots_ok:
        score += 15
    else:
        findings.append("robots.txt is unreachable or returned non-200; verify crawl policy explicitly.")

    blocked_critical: List[str] = []
    for decision in bot_decisions:
        if decision.bot in CRITICAL_DISCOVERY_BOTS:
            if decision.status == "ALLOWED":
                score += 8
            elif decision.status == "BLOCKED":
                blocked_critical.append(decision.bot)
            elif not robots_ok:
                score += 4
    if blocked_critical:
        findings.append(
            f"Critical AI/search discovery crawlers are blocked in robots.txt: {', '.join(blocked_critical)}."
        )

    if llms_eval.present:
        score += 15
        if llms_eval.has_h1_title and llms_eval.has_blockquote_summary:
            score += 5
        else:
            findings.append("llms.txt exists but is missing standard '# Title' or '> Summary' header.")
        if llms_eval.link_count >= 3:
            score += 5
        else:
            findings.append("llms.txt has fewer than 3 curated Markdown links to canonical pages.")
    else:
        findings.append("No valid /llms.txt file found; AI agents lack a curated map of canonical brand pages.")

    if sitemap_eval.present and sitemap_eval.entry_count > 0:
        score += 15
        if sitemap_eval.declared_in_robots:
            score += 5
        else:
            findings.append("sitemap.xml is valid but not declared via a 'Sitemap:' directive in robots.txt.")
    else:
        findings.append("No valid /sitemap.xml found or sitemap has zero entries.")

    return min(score, 100), findings


def audit_domain(domain_or_url: str, timeout: float = 12.0) -> Dict[str, object]:
    base_url = normalize_base_url(domain_or_url)
    audited_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    robots_fetch = fetch_url(f"{base_url}/robots.txt", timeout=timeout)
    llms_fetch = fetch_url(f"{base_url}/llms.txt", timeout=timeout)
    llms_full_fetch = fetch_url(f"{base_url}/llms-full.txt", timeout=timeout)

    declared_sitemaps = extract_robots_sitemaps(robots_fetch.body) if robots_fetch.ok else []
    sitemap_target = declared_sitemaps[0] if declared_sitemaps else f"{base_url}/sitemap.xml"
    sitemap_fetch = fetch_url(sitemap_target, timeout=timeout)

    bot_decisions = parse_robots_for_bots(robots_fetch.body, base_url, robots_fetch.ok)
    llms_eval = evaluate_llms_txt(llms_fetch, llms_full_fetch)
    sitemap_eval = parse_sitemap_xml(sitemap_fetch, declared_sitemaps)
    score, findings = compute_readiness_score(robots_fetch.ok, bot_decisions, llms_eval, sitemap_eval)

    return {
        "domain": urllib.parse.urlparse(base_url).netloc,
        "base_url": base_url,
        "audited_at_utc": audited_at,
        "readiness_score": score,
        "findings": findings,
        "robots": {
            "url": robots_fetch.url,
            "status": robots_fetch.status,
            "ok": robots_fetch.ok,
            "error": robots_fetch.error,
            "sitemaps_declared": declared_sitemaps,
        },
        "llms": asdict(llms_eval),
        "sitemap": asdict(sitemap_eval),
        "bots": [asdict(b) for b in bot_decisions],
    }


def render_markdown_summary(audit: Dict[str, object]) -> str:
    lines: List[str] = [
        f"# AI Crawler & Indexing Audit — {audit['domain']}",
        "",
        f"- **Base URL**: `{audit['base_url']}`",
        f"- **Audited At (UTC)**: `{audit['audited_at_utc']}`",
        f"- **AI Crawler Readiness Score**: **{audit['readiness_score']} / 100**",
        "",
        "## Key Findings",
    ]
    findings = audit.get("findings", [])
    if findings:
        for f in findings:
            lines.append(f"- {f}")
    else:
        lines.append("- No critical crawler or discovery blockers detected.")

    robots = audit["robots"]
    llms = audit["llms"]
    sitemap = audit["sitemap"]

    lines.extend(
        [
            "",
            "## Discovery File Status",
            "| File | Status | Details |",
            "| :--- | :--- | :--- |",
            f"| `robots.txt` | `{robots['status']}` | {'OK' if robots['ok'] else robots['error'] or 'Unavailable'} |",
            f"| `llms.txt` | `{llms['status']}` | {'Present' if llms['present'] else 'Missing'} ({llms['link_count']} links, llms-full: {'Yes' if llms['llms_full_present'] else 'No'}) |",
            f"| `sitemap.xml` | `{sitemap['status']}` | {sitemap['kind']} ({sitemap['entry_count']} entries) |",
            "",
            "## AI & Search Crawler Access Matrix",
            "| Crawler | Vendor | Role | Root Access | Explicit Rule? |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]
    )
    for b in audit["bots"]:
        lines.append(
            f"| `{b['bot']}` | {b['vendor']} | `{b['role']}` | **{b['status']}** | {'Yes' if b['explicit_rule'] else 'Inherited (`*`)'} |"
        )

    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit domain robots.txt, llms.txt, and sitemap.xml for AI search readiness.")
    parser.add_argument("--domain", required=True, help="Target domain or URL (e.g., example.com)")
    parser.add_argument("--timeout", type=float, default=12.0, help="HTTP request timeout in seconds")
    parser.add_argument("--out-json", type=Path, help="Optional path to save JSON audit result")
    parser.add_argument("--out-md", type=Path, help="Optional path to save Markdown summary")
    args = parser.parse_args(argv)

    result = audit_domain(args.domain, timeout=args.timeout)
    md = render_markdown_summary(result)

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md, encoding="utf-8")

    if not args.out_json and not args.out_md:
        print(md)
    else:
        print(f"Audit complete for {result['domain']} — Readiness Score: {result['readiness_score']}/100")
    return 0


if __name__ == "__main__":
    sys.exit(main())
