import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_crawlers  # noqa: E402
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
