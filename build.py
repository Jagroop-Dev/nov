"""Turn epubs/*.epub into a static LNReader source in site/.

Usage: python build.py https://<user>.github.io/<repo>/ ["Source name"]

Optional epubs/<same name>.json overrides any of:
  {"name", "author", "summary", "genres": [...], "status"}
status is one of: Unknown, Ongoing, Completed, Licensed, Publishing Finished, Cancelled, On Hiatus
"""
import html
import json
import posixpath
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
NS = {
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "ncx": "http://www.daisy.org/z3986/2005/ncx/",
}
URL_ATTR = re.compile(r'\b(src|href|xlink:href)=(["\'])(.*?)\2', re.S)


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "novel"


def strip_tags(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def resolve(doc_path, ref):
    """Path inside the zip that `ref`, written in `doc_path`, points to (no #fragment)."""
    ref = unquote(ref.split("#", 1)[0])
    return posixpath.normpath(posixpath.join(posixpath.dirname(doc_path), ref)) if ref else doc_path


def toc_titles(z, opf, opf_path, manifest):
    """{chapter file in zip: title} from the EPUB3 nav or the EPUB2 NCX."""
    titles = {}
    nav = next((i for i in manifest.values() if "nav" in (i.get("properties") or "").split()), None)
    ncx_id = opf.find("opf:spine", NS).get("toc")
    try:
        if nav is not None:
            nav_path = resolve(opf_path, nav.get("href"))
            for a in ET.fromstring(z.read(nav_path)).iter():
                if a.tag.endswith("}a") and a.get("href"):
                    titles.setdefault(resolve(nav_path, a.get("href")), strip_tags(ET.tostring(a, "unicode")))
        elif ncx_id in manifest:
            ncx_path = resolve(opf_path, manifest[ncx_id].get("href"))
            for point in ET.fromstring(z.read(ncx_path)).iter(f"{{{NS['ncx']}}}navPoint"):
                label = point.find("ncx:navLabel/ncx:text", NS)
                content = point.find("ncx:content", NS)
                if label is not None and content is not None:
                    titles.setdefault(resolve(ncx_path, content.get("src")), (label.text or "").strip())
    except ET.ParseError:
        pass  # Broken TOC: chapters fall back to their own headings.
    return titles


def build_novel(epub, site_url):
    z = zipfile.ZipFile(epub)
    opf_path = ET.fromstring(z.read("META-INF/container.xml")).find(".//c:rootfile", NS).get("full-path")
    opf = ET.fromstring(z.read(opf_path))
    meta = opf.find("opf:metadata", NS)
    manifest = {i.get("id"): i for i in opf.find("opf:manifest", NS)}

    def dc(tag):
        return [e.text.strip() for e in meta.findall(f"dc:{tag}", NS) if e.text and e.text.strip()]

    info = {
        "name": (dc("title") or [epub.stem])[0],
        "author": ", ".join(dc("creator")),
        "summary": strip_tags((dc("description") or [""])[0]),
        "genres": dc("subject"),
        "status": "Unknown",
    }
    sidecar = epub.with_suffix(".json")
    if sidecar.exists():
        info.update(json.loads(sidecar.read_text("utf-8")))

    slug = slugify(epub.stem)
    out = SITE / "novels" / slug
    base = f"novels/{slug}/"

    def file_url(path):
        return f"{site_url}{base}files/{quote(path)}"

    # Every non-chapter resource (images, fonts) is served as-is.
    zip_names = set(z.namelist())
    for item in manifest.values():
        path = resolve(opf_path, item.get("href"))
        if "html" not in item.get("media-type", "") and path in zip_names:
            target = out / "files" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(path))

    cover = next((i for i in manifest.values() if "cover-image" in (i.get("properties") or "")), None)
    cover_meta = meta.find("opf:meta[@name='cover']", NS)
    if cover is None and cover_meta is not None:
        cover = manifest.get(cover_meta.get("content"))
    info["cover"] = file_url(resolve(opf_path, cover.get("href"))) if cover is not None else ""

    titles = toc_titles(z, opf, opf_path, manifest)
    chapters = []
    for ref in opf.find("opf:spine", NS):
        item = manifest.get(ref.get("idref"))
        if item is None or "html" not in item.get("media-type", ""):
            continue
        doc_path = resolve(opf_path, item.get("href"))
        source = z.read(doc_path).decode("utf-8", "replace")
        body = re.search(r"<body[^>]*>(.*)</body>", source, re.S | re.I)
        body = body.group(1) if body else source

        def absolutize(m, doc_path=doc_path):
            attr, quote_char, value = m.groups()
            if re.match(r"^([a-z]+:|#|$)", value, re.I):
                return m.group(0)
            target = resolve(doc_path, value)
            return f"{attr}={quote_char}{file_url(target)}{quote_char}" if target in zip_names and not target.endswith(("html", "htm")) else m.group(0)

        body = URL_ATTR.sub(absolutize, body)
        heading = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", body, re.S | re.I)
        name = titles.get(doc_path) or (strip_tags(heading.group(1)) if heading else "")
        if not name and chapters and titles:
            # Not in the table of contents: the rest of a chapter split over several files.
            chapters[-1]["body"] += body
            continue
        number = len(chapters) + 1
        chapters.append({
            "name": name or ("Cover" if number == 1 else f"Section {number}"),
            "path": f"{base}c/{number}.html",
            "body": body,
        })

    for number, chapter in enumerate(chapters, 1):
        chapter_file = out / "c" / f"{number}.html"
        chapter_file.parent.mkdir(parents=True, exist_ok=True)
        chapter_file.write_text(chapter.pop("body"), "utf-8")

    novel = {**info, "path": base, "chapters": chapters}
    (out / "index.json").write_text(json.dumps(novel, ensure_ascii=False), "utf-8")
    return novel


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    site_url = sys.argv[1].rstrip("/") + "/"
    source_name = sys.argv[2] if len(sys.argv) > 2 else "My EPUB Library"
    shutil.rmtree(SITE, ignore_errors=True)
    SITE.mkdir()

    novels = [build_novel(epub, site_url) for epub in sorted((ROOT / "epubs").glob("*.epub"))]
    listing = [{"name": n["name"], "path": n["path"], "cover": n["cover"]} for n in novels]
    (SITE / "novels.json").write_text(json.dumps(listing, ensure_ascii=False), "utf-8")

    plugin_id = "gh-" + slugify(site_url.split("://", 1)[-1])
    plugin = (ROOT / "plugin.js").read_text("utf-8")
    for key, value in {"__SITE__": site_url, "__ID__": plugin_id, "__NAME__": source_name}.items():
        plugin = plugin.replace(key, json.dumps(value)[1:-1])
    (SITE / "plugin.js").write_text(plugin, "utf-8")
    (SITE / "plugins.min.json").write_text(json.dumps([{
        "id": plugin_id,
        "name": source_name,
        "site": site_url,
        "lang": "English",
        "version": "1.0.0",
        "url": site_url + "plugin.js",
        "iconUrl": novels[0]["cover"] if novels else "",
    }]), "utf-8")

    cards = "".join(
        f'<li><img src="{html.escape(n["cover"])}" alt=""><div><h2>{html.escape(n["name"])}</h2>'
        f'<p>{html.escape(n["author"])}</p><p>{html.escape(n["summary"])}</p>'
        f'<p>{len(n["chapters"])} chapters</p></div></li>'
        for n in novels
    )
    (SITE / "index.html").write_text(
        f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{html.escape(source_name)}</title>"
        "<style>body{font:16px system-ui;max-width:800px;margin:auto;padding:16px}"
        "li{display:flex;gap:16px;margin:16px 0}img{width:120px;height:auto;flex:none}ul{list-style:none;padding:0}</style>"
        f"<h1>{html.escape(source_name)}</h1>"
        f'<p>Add <code>{html.escape(site_url)}plugins.min.json</code> as a light novel plugin repository.</p>'
        f"<ul>{cards}</ul>",
        "utf-8",
    )
    print(f"Built {len(novels)} novel(s) into {SITE}")


if __name__ == "__main__":
    main()
