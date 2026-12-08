#!/usr/bin/env python3
"""公開前のサイト点検（このリポは main に push した瞬間に GitHub Pages で公開される）。

使い方:  python3 tools/check_site.py [リポジトリのルート]
合格なら終了コード0、違反があれば1（違反ごとに1行）。pre-commit（.githooks/pre-commit）から毎回呼ばれる。

判定すること:
  1. 内部リンク（href/src・https://wellsteria.com/ の絶対 URL も）が実在するファイルを指す
  2. sitemap.xml の URL が実在し、公開ページ（*/index.html）が全部 sitemap に載っている
  3. 各ページに <html lang>・<title>・<meta name="description"> がある
  4. 構造化データ（application/ld+json）が JSON として読める
  5. ゲームの説明が公開中の版と合っているか＝allYear-santa の tools/site_check（site_facts.toml）を
     手元の HTML に対して回す（公開してから週次の点検で気付くのでは遅い）
外部サイトへのリンクは見ない（ネットワークに依存させない）。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

SITE = "https://wellsteria.com"
SANTA_REPO = Path("/Volumes/ssd_4TB/Unity_Projects/allYear-santa")
SKIP_DIRS = {".git", ".claude", "tools", ".githooks"}
NOT_PAGES = {"404.html"}


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.title = ""
        self.description = None
        self.links: list[str] = []
        self.jsonld: list[str] = []
        self._in_title = False
        self._in_jsonld = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title":
            self._in_title = True
        elif tag == "meta" and (a.get("name") or "").lower() == "description":
            self.description = a.get("content") or ""
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_jsonld, self._buf = True, []
        for key in ("href", "src"):
            if a.get(key) and tag in ("a", "link", "img", "script", "source", "video", "audio"):
                if tag == "link" and (a.get("rel") or "") in ("preconnect", "dns-prefetch"):
                    continue
                self.links.append(a[key])
        if tag == "meta" and (a.get("property") or "") in ("og:image", "og:url") and a.get("content"):
            self.links.append(a["content"])

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_jsonld:
            self.jsonld.append("".join(self._buf))
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_jsonld:
            self._buf.append(data)


def pages(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.html")
                  if not SKIP_DIRS.intersection(p.relative_to(root).parts) and p.name not in NOT_PAGES)


def url_of(root: Path, page: Path) -> str:
    rel = page.relative_to(root).as_posix()
    return SITE + "/" + (rel[: -len("index.html")] if rel.endswith("index.html") else rel)


def resolve(root: Path, page: Path, link: str) -> Path | None:
    """内部リンクならリポ内のパスを返す（外部・アンカー・mailto は None）。"""
    parts = urlsplit(link)
    if parts.scheme in ("mailto", "tel", "javascript", "data"):
        return None
    if parts.scheme in ("http", "https"):
        if f"{parts.scheme}://{parts.netloc}" not in (SITE, SITE.replace("https", "http"), "https://www.wellsteria.com"):
            return None
        target = root / unquote(parts.path).lstrip("/")
    elif not parts.path:
        return None  # "#anchor" だけ
    elif parts.path.startswith("/"):
        target = root / unquote(parts.path).lstrip("/")
    else:
        target = page.parent / unquote(parts.path)
    if parts.path.endswith("/") or target.is_dir():
        target = target / "index.html"
    return target


def check_pages(root: Path) -> list[str]:
    errors = []
    for page in pages(root):
        rel = page.relative_to(root)
        p = PageParser()
        p.feed(page.read_text(encoding="utf-8"))
        if not p.lang:
            errors.append(f"{rel}: <html lang> が無い")
        if not p.title.strip():
            errors.append(f"{rel}: <title> が無い")
        if not (p.description or "").strip():
            errors.append(f'{rel}: <meta name="description"> が無い')
        for i, block in enumerate(p.jsonld, 1):
            try:
                json.loads(block)
            except json.JSONDecodeError as e:
                errors.append(f"{rel}: 構造化データ {i} 個目が JSON として読めない（{e}）")
        for link in sorted(set(p.links)):
            target = resolve(root, page, link)
            if target is not None and not target.exists():
                errors.append(f"{rel}: リンク切れ {link}")
    return errors


def check_sitemap(root: Path) -> list[str]:
    sitemap = root / "sitemap.xml"
    if not sitemap.is_file():
        return ["sitemap.xml が無い"]
    listed = set(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap.read_text(encoding="utf-8")))
    errors = []
    for url in sorted(listed):
        target = resolve(root, root / "index.html", url)
        if target is None or not target.exists():
            errors.append(f"sitemap.xml: 実在しない URL {url}")
    for page in pages(root):
        if url_of(root, page) not in listed:
            errors.append(f"sitemap.xml: {page.relative_to(root)}（{url_of(root, page)}）が載っていない")
    return errors


def check_game_facts(root: Path) -> list[str]:
    """allYear-santa の site_facts.toml（正本）で、ゲームのページを公開前に判定する。"""
    checker = SANTA_REPO / "tools/site_check/check_site.py"
    facts = SANTA_REPO / "docs/marketing/site_facts.toml"
    if not checker.is_file() or not facts.is_file():
        print(f"警告: {checker} が無いので、ゲームの説明の点検を飛ばした", file=sys.stderr)
        return []
    urls = re.findall(r'^url\s*=\s*"([^"]+)"', facts.read_text(encoding="utf-8"), re.M)
    args = []
    for url in urls:
        local = resolve(root, root / "index.html", url)
        if local is None or not local.exists():
            return [f"site_facts.toml の {url} に当たるファイルがこのリポに無い"]
        args += ["--html", f"{url}={local}"]
    run = subprocess.run([sys.executable, str(checker), "--facts", str(facts), *args],
                         capture_output=True, text=True)
    if run.returncode == 0:
        return []
    detail = (run.stdout + run.stderr).strip()
    return [f"ゲームの説明が site_facts.toml と食い違う（allYear-santa/tools/site_check）:\n{detail}"]


def run_all(root: Path, with_facts: bool = True) -> list[str]:
    errors = check_pages(root) + check_sitemap(root)
    if with_facts:
        errors += check_game_facts(root)
    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parents[1]
    errors = run_all(root)
    for e in errors:
        print(f"NG: {e}")
    if errors:
        print(f"== site: {len(errors)} 件の違反（push すると即公開される）")
        return 1
    print(f"== site: OK（{len(pages(root))} ページ）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
