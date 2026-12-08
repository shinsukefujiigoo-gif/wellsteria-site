"""check_site の単体テスト（python3 -m unittest discover -s tools）。"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_site as cs  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
GOOD = """<!doctype html><html lang="ja"><head><title>T</title>
<meta name="description" content="d">
<script type="application/ld+json">{"@type": "VideoGame"}</script></head>
<body><a href="/about/">about</a><a href="https://wellsteria.com/">top</a>
<a href="https://example.com/x">ext</a><a href="#top">anchor</a><a href="mailto:a@b">m</a></body></html>"""
SITEMAP = """<urlset><url><loc>https://wellsteria.com/</loc></url>
<url><loc>https://wellsteria.com/about/</loc></url></urlset>"""


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.write("index.html", GOOD)
        self.write("about/index.html", GOOD)
        self.write("sitemap.xml", SITEMAP)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_passes_on_consistent_site(self):
        self.assertEqual(cs.run_all(self.root, with_facts=False), [])

    def test_flags_broken_internal_link(self):
        self.write("index.html", GOOD.replace("/about/", "/abuot/"))
        errors = cs.run_all(self.root, with_facts=False)
        self.assertTrue(any("リンク切れ /abuot/" in e for e in errors), errors)

    def test_flags_broken_absolute_site_link(self):
        self.write("index.html", GOOD.replace('href="https://wellsteria.com/"', 'href="https://wellsteria.com/gone/"'))
        self.assertTrue(any("gone" in e for e in cs.run_all(self.root, with_facts=False)))

    def test_flags_page_missing_from_sitemap(self):
        self.write("new/index.html", GOOD)
        self.assertTrue(any("new/index.html" in e for e in cs.check_sitemap(self.root)))

    def test_flags_sitemap_url_without_page(self):
        self.write("sitemap.xml", SITEMAP.replace("</urlset>", "<url><loc>https://wellsteria.com/old/</loc></url></urlset>"))
        self.assertTrue(any("old" in e for e in cs.check_sitemap(self.root)))

    def test_flags_missing_description_and_lang(self):
        self.write("about/index.html", GOOD.replace(' lang="ja"', "").replace('<meta name="description" content="d">', ""))
        errors = cs.check_pages(self.root)
        self.assertTrue(any("lang" in e for e in errors))
        self.assertTrue(any("description" in e for e in errors))

    def test_flags_invalid_jsonld(self):
        self.write("index.html", GOOD.replace('{"@type": "VideoGame"}', '{"@type": "VideoGame",}'))
        self.assertTrue(any("構造化データ" in e for e in cs.check_pages(self.root)))

    @unittest.skipUnless((cs.SANTA_REPO / "docs/marketing/site_facts.toml").is_file(), "allYear-santa が無い")
    def test_game_facts_check_catches_banned_phrase_on_real_page(self):
        site = self.root / "site"
        shutil.copytree(REPO, site, ignore=shutil.ignore_patterns(".git", ".claude"))
        self.assertEqual(cs.check_game_facts(site), [])
        page = site / "santa/index.html"
        page.write_text(page.read_text(encoding="utf-8").replace("</title>", " 準備期間</title>"), encoding="utf-8")
        self.assertNotEqual(cs.check_game_facts(site), [])


if __name__ == "__main__":
    unittest.main()
