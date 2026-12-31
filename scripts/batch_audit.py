#!/usr/bin/env python3
"""Batch AI crawler auditor for Sellbird / CRM CSV exports or plain domain lists.

Reads a CSV (e.g., exported from Sellbird, Jason AI, or a CRM) or a newline-delimited
domains.txt file, audits each domain concurrently using audit_crawlers.py, ranks
prospects by GEO pain severity, and writes an enriched outreach-ready CSV.

Standard-library only (Python 3.10+).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import audit_crawlers  # noqa: E402

DOMAIN_COLUMN_CANDIDATES = (
    "domain",
    "website",
    "url",
    "company_url",
    "company_website",
    "site",
)


def detect_domain_column(fieldnames: List[str]) -> Optional[str]:
    lowered = {name.strip().lower(): name for name in fieldnames if name}
    for candidate in DOMAIN_COLUMN_CANDIDATES:
        if candidate in lowered:
            return lowered[candidate]
    return None


def load_prospects(input_path: Path) -> Tuple[List[Dict[str, str]], List[str]]:
    """Load prospects from either a CSV file or a plain-text domains list."""
    suffix = input_path.suffix.lower()
    if suffix == ".csv":
        with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise ValueError(f"CSV file has no header row: {input_path}")
            domain_col = detect_domain_column(list(reader.fieldnames))
            if not domain_col:
                raise ValueError(
                    f"Could not find a domain/website column in {input_path}. "
                    f"Expected one of: {', '.join(DOMAIN_COLUMN_CANDIDATES)}"
                )
            rows: List[Dict[str, str]] = []
            for raw in reader:
                target = (raw.get(domain_col) or "").lstrip("\ufeff").strip()
                if not target:
                    continue
                cleaned = {k: (v or "").lstrip("\ufeff").strip() for k, v in raw.items() if k is not None}
                cleaned["_target_domain"] = target
                rows.append(cleaned)
            original_cols = [c for c in reader.fieldnames if c is not None]
            return rows, original_cols

    # Plain text list (one domain/URL per line); utf-8-sig strips Windows PowerShell UTF-8 BOM
    rows = []
    for line in input_path.read_text(encoding="utf-8-sig").splitlines():
        item = line.lstrip("\ufeff").strip()
        if not item or item.startswith("#"):
            continue
        rows.append({"domain": item, "_target_domain": item})
    return rows, ["domain"]


def classify_priority(audit: Dict[str, Any]) -> Tuple[str, List[str], str]:
    """Return (outreach_priority, blocked_critical_bots, personalized_hook_summary)."""
    score = int(audit.get("readiness_score", 0))
    bots = audit.get("bots") or []
    blocked_critical = [
        b["bot"]
        for b in bots
        if b.get("status") == "BLOCKED" and b.get("bot") in audit_crawlers.CRITICAL_DISCOVERY_BOTS
    ]
    blocked_all = [b["bot"] for b in bots if b.get("status") == "BLOCKED"]
    llms_present = bool(audit.get("llms", {}).get("present"))
    sitemap_present = bool(audit.get("sitemap", {}).get("present"))

    if blocked_critical or score < 60:
        priority = "HIGH"
    elif score < 85:
        priority = "MEDIUM"
    else:
        priority = "LOW"

    issues: List[str] = []
    if blocked_critical:
        issues.append(f"robots.txt blocks {', '.join(blocked_critical)}")
    elif blocked_all:
        issues.append(f"robots.txt blocks {', '.join(blocked_all[:3])}")
    if not llms_present:
        issues.append("/llms.txt is missing")
    if not sitemap_present:
        issues.append("no valid /sitemap.xml found")

    if issues:
        hook = f"{'; '.join(issues)} (AI crawler readiness score: {score}/100)."
    else:
        hook = f"Technical crawler access looks healthy (score: {score}/100); focus on Share-of-Answer & Schema gaps."

    return priority, blocked_critical, hook


def safe_filename(domain: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", domain).strip("_") or "domain"


def run_batch(
    prospects: List[Dict[str, str]],
    timeout: float = 12.0,
    workers: int = 4,
    out_json_dir: Optional[Path] = None,
    auditor_fn: Callable[[str, float], Dict[str, Any]] = audit_crawlers.audit_domain,
) -> List[Dict[str, Any]]:
    if out_json_dir:
        out_json_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []

    def _audit_one(row: Dict[str, str]) -> Dict[str, Any]:
        target = row["_target_domain"]
        audit = auditor_fn(target, timeout)
        priority, blocked_critical, hook = classify_priority(audit)
        blocked_all = [b["bot"] for b in (audit.get("bots") or []) if b.get("status") == "BLOCKED"]

        if out_json_dir:
            fname = safe_filename(str(audit.get("domain") or target)) + ".audit.json"
            (out_json_dir / fname).write_text(
                json.dumps(audit, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

        enriched = {k: v for k, v in row.items() if k != "_target_domain"}
        enriched.update(
            {
                "audited_domain": str(audit.get("domain", "")),
                "readiness_score": int(audit.get("readiness_score", 0)),
                "outreach_priority": priority,
                "robots_status": str(audit.get("robots", {}).get("status", "")),
                "llms_present": "yes" if audit.get("llms", {}).get("present") else "no",
                "sitemap_present": "yes" if audit.get("sitemap", {}).get("present") else "no",
                "blocked_critical_bots": ", ".join(blocked_critical),
                "blocked_all_bots": ", ".join(blocked_all),
                "hook_summary": hook,
            }
        )
        return enriched

    max_workers = max(1, min(workers, len(prospects) or 1))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {pool.submit(_audit_one, row): row for row in prospects}
        for future in as_completed(future_map):
            results.append(future.result())

    priority_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    results.sort(key=lambda r: (priority_rank.get(r["outreach_priority"], 9), r["readiness_score"], r["audited_domain"]))
    return results


def write_results_csv(rows: List[Dict[str, Any]], original_cols: List[str], out_csv: Path) -> None:
    audit_cols = [
        "audited_domain",
        "outreach_priority",
        "readiness_score",
        "robots_status",
        "llms_present",
        "sitemap_present",
        "blocked_critical_bots",
        "blocked_all_bots",
        "hook_summary",
    ]
    fieldnames = list(original_cols)
    for col in audit_cols:
        if col not in fieldnames:
            fieldnames.append(col)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Batch-audit prospects from a Sellbird/CRM CSV or domains.txt and rank by GEO pain severity."
    )
    parser.add_argument("--input", required=True, type=Path, help="Input CSV (Sellbird/CRM export) or .txt domain list")
    parser.add_argument("--out-csv", required=True, type=Path, help="Output enriched CSV ranked by outreach priority")
    parser.add_argument(
        "--out-json-dir",
        type=Path,
        help="Optional directory to save per-domain crawler_audit.json files for PDF report generation",
    )
    parser.add_argument("--workers", type=int, default=4, help="Concurrent HTTP workers (default: 4)")
    parser.add_argument("--timeout", type=float, default=12.0, help="Per-request HTTP timeout in seconds")
    args = parser.parse_args(argv)

    prospects, original_cols = load_prospects(args.input)
    if not prospects:
        print("No valid domains found in input file.", file=sys.stderr)
        return 1

    results = run_batch(
        prospects,
        timeout=args.timeout,
        workers=args.workers,
        out_json_dir=args.out_json_dir,
    )
    write_results_csv(results, original_cols, args.out_csv)

    high_count = sum(1 for r in results if r["outreach_priority"] == "HIGH")
    med_count = sum(1 for r in results if r["outreach_priority"] == "MEDIUM")
    print(
        f"Audited {len(results)} domains -> {args.out_csv} "
        f"(HIGH priority: {high_count}, MEDIUM: {med_count}, LOW: {len(results) - high_count - med_count})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
