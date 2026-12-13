"""Self-check: python test_build.py (builds two tiny EPUBs in a temp copy and checks the output)."""
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CONTAINER = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
CHAPTER = '<html xmlns="http://www.w3.org/1999/xhtml"><body><h1>{h}</h1><p>Text {h}</p><img src="../img/a%20b.png"/></body></html>'


def make_epub(path, epub3):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/img/a b.png", b"PNG")
        z.writestr("OEBPS/text/cover.xhtml", '<html><body><img src="../img/a%20b.png"/></body></html>')
        z.writestr("OEBPS/text/one.xhtml", CHAPTER.format(h="Heading One"))
        z.writestr("OEBPS/text/one-b.xhtml", "<html><body><p>More one</p></body></html>")
        z.writestr("OEBPS/text/two.xhtml", CHAPTER.format(h="Heading Two"))
        if epub3:
            z.writestr("OEBPS/nav.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><nav><ol>'
                       '<li><a href="text/one.xhtml">Toc One</a></li></ol></nav></body></html>')
            toc, extra = "", '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            cover_item, cover_meta = '<item id="c" href="img/a%20b.png" media-type="image/png" properties="cover-image"/>', ""
        else:
            z.writestr("OEBPS/toc.ncx", '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap><navPoint>'
                       '<navLabel><text>Ncx Two</text></navLabel><content src="text/two.xhtml"/></navPoint></navMap></ncx>')
            toc, extra = ' toc="ncx"', '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
            cover_item, cover_meta = '<item id="c" href="img/a%20b.png" media-type="image/png"/>', '<meta name="cover" content="c"/>'
        z.writestr("OEBPS/content.opf", f'''<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{path.stem} Title</dc:title>
<dc:creator>Author</dc:creator><dc:description>&lt;p&gt;Blurb&lt;/p&gt;</dc:description><dc:subject>Fantasy</dc:subject>{cover_meta}</metadata>
<manifest>{extra}{cover_item}<item id="cv" href="text/cover.xhtml" media-type="application/xhtml+xml"/>
<item id="oneb" href="text/one-b.xhtml" media-type="application/xhtml+xml"/><item id="one" href="text/one.xhtml" media-type="application/xhtml+xml"/>
<item id="two" href="text/two.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine{toc}><itemref idref="cv"/><itemref idref="one"/><itemref idref="oneb"/><itemref idref="two"/></spine></package>''')


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for name in ("build.py", "plugin.js"):
        shutil.copy(Path(__file__).with_name(name), root)
    (root / "epubs").mkdir()
    make_epub(root / "epubs" / "new.epub", epub3=True)
    make_epub(root / "epubs" / "old.epub", epub3=False)
    (root / "epubs" / "old.json").write_text('{"status": "Ongoing"}')
    subprocess.run([sys.executable, "build.py", "https://me.github.io/lib"], cwd=root, check=True)

    site = root / "site"
    url = "https://me.github.io/lib/"
    assert [n["name"] for n in json.loads((site / "novels.json").read_text())] == ["new Title", "old Title"]
    new = json.loads((site / "novels/new/index.json").read_text())
    old = json.loads((site / "novels/old/index.json").read_text())
    assert [c["name"] for c in new["chapters"]] == ["Cover", "Toc One", "Heading Two"], new["chapters"]
    assert [c["name"] for c in old["chapters"]] == ["Cover", "Heading One", "Ncx Two"], old["chapters"]
    assert new["cover"] == old["cover"].replace("/old/", "/new/") == url + "novels/new/files/OEBPS/img/a%20b.png"
    assert (new["author"], new["summary"], new["genres"], new["status"]) == ("Author", "Blurb", ["Fantasy"], "Unknown")
    assert old["status"] == "Ongoing"
    chapter = (site / "novels/new/c/2.html").read_text()
    assert f'src="{url}novels/new/files/OEBPS/img/a%20b.png"' in chapter and "<body" not in chapter, chapter
    assert "Text Heading One" in chapter and "More one" in chapter, chapter  # split chapter merged
    assert (site / "novels/new/files/OEBPS/img/a b.png").read_bytes() == b"PNG"
    assert json.loads((site / "plugins.min.json").read_text())[0]["url"] == url + "plugin.js"
    assert f"var SITE = '{url}'" in (site / "plugin.js").read_text()
    print("ok")
