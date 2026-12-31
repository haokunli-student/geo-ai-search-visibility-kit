import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_crawlers  # noqa: E402
import batch_audit  # noqa: E402
import export_report  # noqa: E402
import generate_assets  # noqa: E402


class TestCrawlerAudit(unittest.TestCase):
    def test_robots_parsing_and_scoring(self) -> None:
        robots_txt = """
User-agent: *
Allow: /

User-agent: OAI-SearchBot
Disallow: /

User-agent: PerplexityBot
Disallow: /

Sitemap: https://example.com/sitemap.xml
""".strip()

        sitemaps = audit_crawlers.extract_robots_sitemaps(robots_txt)
        self.assertEqual(sitemaps, ["https://example.com/sitemap.xml"])

        decisions = audit_crawlers.parse_robots_for_bots(robots_txt, "https://example.com", robots_ok=True)
        by_bot = {d.bot: d for d in decisions}
        self.assertEqual(by_bot["OAI-SearchBot"].status, "BLOCKED")
        self.assertTrue(by_bot["OAI-SearchBot"].explicit_rule)
        self.assertEqual(by_bot["PerplexityBot"].status, "BLOCKED")
        self.assertEqual(by_bot["Googlebot"].status, "ALLOWED")
        self.assertFalse(by_bot["Googlebot"].explicit_rule)

        llms_fetch = audit_crawlers.FetchResult(
            url="https://example.com/llms.txt",
            status=200,
            ok=True,
            body="# Example\n\n> Summary line\n\n## Docs\n- [A](https://example.com/a)\n- [B](https://example.com/b)\n- [C](https://example.com/c)\n",
        )
        llms_eval = audit_crawlers.evaluate_llms_txt(llms_fetch)
        self.assertTrue(llms_eval.present)
        self.assertEqual(llms_eval.link_count, 3)

        sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/</loc></url>
  <url><loc>https://example.com/pricing</loc></url>
</urlset>"""
        sitemap_fetch = audit_crawlers.FetchResult(
            url="https://example.com/sitemap.xml",
            status=200,
            ok=True,
            body=sitemap_xml,
        )
        sitemap_eval = audit_crawlers.parse_sitemap_xml(sitemap_fetch, sitemaps)
        self.assertTrue(sitemap_eval.present)
        self.assertEqual(sitemap_eval.kind, "urlset")
        self.assertEqual(sitemap_eval.entry_count, 2)

        score, findings = audit_crawlers.compute_readiness_score(
            robots_ok=True,
            bot_decisions=decisions,
            llms_eval=llms_eval,
            sitemap_eval=sitemap_eval,
        )
        self.assertEqual(score, 84)
        self.assertTrue(any("OAI-SearchBot" in f for f in findings))

    def test_llms_soft_404_rejected(self) -> None:
        html_404 = audit_crawlers.FetchResult(
            url="https://example.com/llms.txt",
            status=200,
            ok=True,
            body="<!DOCTYPE html><html><body>Not Found</body></html>",
        )
        llms_eval = audit_crawlers.evaluate_llms_txt(html_404)
        self.assertFalse(llms_eval.present)

    def test_normalize_strips_utf8_bom(self) -> None:
        self.assertEqual(audit_crawlers.normalize_base_url("\ufeffstripe.com"), "https://stripe.com")


class TestBatchAudit(unittest.TestCase):
    def test_txt_list_strips_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "domains.txt"
            txt_path.write_bytes(b"\xef\xbb\xbfstripe.com\r\nlinear.app\r\n")
            prospects, _ = batch_audit.load_prospects(txt_path)
            self.assertEqual([p["domain"] for p in prospects], ["stripe.com", "linear.app"])

    def test_csv_batch_ranking_and_hook_generation(self) -> None:
        prospects, cols = batch_audit.load_prospects(ROOT / "examples" / "prospects.example.csv")
        self.assertEqual(len(prospects), 3)
        self.assertIn("email", cols)

        def fake_auditor(target: str, _timeout: float):
            if "acme" in target:
                return {
                    "domain": "www.acme-example.com",
                    "readiness_score": 55,
                    "robots": {"status": 200},
                    "llms": {"present": False},
                    "sitemap": {"present": True},
                    "bots": [
                        {"bot": "OAI-SearchBot", "status": "BLOCKED"},
                        {"bot": "Googlebot", "status": "ALLOWED"},
                    ],
                }
            if "nordic" in target:
                return {
                    "domain": "nordic-example.io",
                    "readiness_score": 95,
                    "robots": {"status": 200},
                    "llms": {"present": True},
                    "sitemap": {"present": True},
                    "bots": [{"bot": "OAI-SearchBot", "status": "ALLOWED"}],
                }
            return {
                "domain": "atelier-example.fr",
                "readiness_score": 75,
                "robots": {"status": 200},
                "llms": {"present": False},
                "sitemap": {"present": True},
                "bots": [{"bot": "OAI-SearchBot", "status": "ALLOWED"}],
            }

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_csv = tmp_path / "leads.csv"
            json_dir = tmp_path / "audits"
            ranked = batch_audit.run_batch(
                prospects,
                workers=2,
                out_json_dir=json_dir,
                auditor_fn=fake_auditor,
            )
            batch_audit.write_results_csv(ranked, cols, out_csv)

            self.assertEqual([r["outreach_priority"] for r in ranked], ["HIGH", "MEDIUM", "LOW"])
            self.assertEqual(ranked[0]["audited_domain"], "www.acme-example.com")
            self.assertIn("OAI-SearchBot", ranked[0]["hook_summary"])
            self.assertTrue((json_dir / "www.acme-example.com.audit.json").exists())

            with out_csv.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["email"], "claire@acme-example.com")


class TestAssetGeneration(unittest.TestCase):
    def test_generate_all_from_example(self) -> None:
        profile = json.loads((ROOT / "examples" / "brand_profile.example.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            written = generate_assets.generate_all(profile, out_dir)
            names = {p.name for p in written}
            self.assertIn("llms.txt", names)
            self.assertIn("schema_snippet.html", names)
            self.assertIn("schema_organization.json", names)
            self.assertIn("schema_faq.json", names)

            llms_content = (out_dir / "llms.txt").read_text(encoding="utf-8")
            self.assertTrue(llms_content.startswith("# Acme Cross-Border Supply"))
            self.assertIn("> B2B fulfillment", llms_content)


class TestReportExport(unittest.TestCase):
    def test_summarize_and_render(self) -> None:
        audit = json.loads((ROOT / "examples" / "crawler_audit.example.json").read_text(encoding="utf-8"))
        benchmark = json.loads((ROOT / "examples" / "prompt_benchmark.example.json").read_text(encoding="utf-8"))

        summary = export_report.summarize_benchmark(benchmark)
        self.assertEqual(summary["total_prompts"], 5)
        self.assertEqual(summary["total_runs"], 15)
        self.assertAlmostEqual(summary["mention_rate_pct"], 33.3, places=1)

        md = export_report.render_markdown_report(
            audit,
            benchmark,
            contact_name="Haokun LI",
            contact_email="geo@example.com",
            booking_url="https://cal.example.com/geo-audit",
        )
        html_doc = export_report.render_html_report(
            audit,
            benchmark,
            contact_name="Haokun LI",
            contact_email="geo@example.com",
            booking_url="https://cal.example.com/geo-audit",
        )
        self.assertIn("AI Search Visibility & GEO Health Check", md)
        self.assertIn("15-Minute GEO Remediation Walkthrough", md)
        self.assertIn("<!DOCTYPE html>", html_doc)
        self.assertIn("margin: 0;", html_doc)
        self.assertIn('class="eyebrow"', html_doc)
        self.assertIn('class="cta-box"', html_doc)
        self.assertIn("OAI-SearchBot", html_doc)


if __name__ == "__main__":
    unittest.main()
