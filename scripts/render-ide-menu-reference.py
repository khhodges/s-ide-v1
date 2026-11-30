"""Build a portable illustrated reference from read-only browser captures."""
import base64
import html
import json
import re
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

import markdown

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "generated-artifacts/ide-menu-reference"
SOURCE = ROOT / "docs/ide-menu-and-page-reference.md"
captures = json.loads((OUT / "captures.json").read_text())
by_label = {c["label"]: c for c in captures}
aliases = {
    "Math / REPL": "HP-35", "Builder": "Connect Wukong",
    "Build": "Build Approval", "Namespace Table": "Namespace Table",
    "Simulator Dashboard": "Context Registers", "Church Machine IDE": "Internal IDE Home",
    "FPGA Devices": "Devices", "Memory Glass": "Memory Map (Glass)",
    "Starter editor": "Resume Draft", "Default home-page control": "Internal IDE Home",
    "Context-register detail": "Context Registers", "Editor view switcher": "Programs / Editor",
    "Build Details": "Build Approval", "Startup/flash wizard": "Connect Wukong",
    "Supporting panels": "HP-35", "Logic": "LUMP Repository",
    "Source": "LUMP Repository", "Binary": "LUMP Repository",
    "Release history": "Settings",
}
# These are commands or conditional artifact-specific states, not independent pages.
no_page = {
    "FPGA": "Connection command; not triggered for this reference.",
    "Bridge": "Connection command; not triggered for this reference.",
    "BRAM": "Connected-board debug command; not triggered for this reference.",
    "Run in Simulator": "Execution action; not triggered for this reference.",
    "Disassembly": "Conditional artifact panel; see the Programs / Editor capture.",
}
shared_notes = {
    "Logic": "Repository host page; no particular LUMP tab was forced.",
    "Source": "Repository host page; no particular LUMP tab was forced.",
    "Binary": "Repository host page; no particular LUMP tab was forced.",
    "Release history": "Settings entry point; history dialog not opened.",
    "Default home-page control": "Home view; the navigation preference was not changed.",
    "Editor view switcher": "Editor host page; the switcher was not opened.",
    "Startup/flash wizard": "Connect entry point; wizard actions were not triggered.",
    "Build Details": "Build Approval host page.",
    "Context-register detail": "Context-register overview.",
    "Supporting panels": "Math host page.",
}


def lookup(label):
    return by_label.get(aliases.get(label, label))


def figure(label, inline):
    if label in no_page:
        return '<p class="capture-note">' + html.escape(no_page[label]) + '</p>'
    capture = lookup(label)
    if not capture:
        return ""
    source = OUT / (capture["slug"] + ".jpg")
    if not source.exists():
        return '<p class="capture-note">Capture unavailable: ' + html.escape(capture.get("error", "page could not be captured")) + '</p>'
    thumb = OUT / (capture["slug"] + "-small.jpg")
    if not thumb.exists():
        subprocess.run(["magick", str(source), "-thumbnail", "600x400",
                        "-quality", "73", str(thumb)], check=True)
    if inline:
        src = "data:image/jpeg;base64," + base64.b64encode(thumb.read_bytes()).decode()
    else:
        src = thumb.name
    note = shared_notes.get(label, "")
    if capture["status"] != "captured":
        note = ("Page unavailable or incomplete at capture time. " + note).strip()
    caption = capture["label"] + (" — " + note if note else "")
    return ('<figure><a class="zoom" href="' + src + '" target="_blank" rel="noopener">'
            '<img loading="lazy" width="300" height="200" src="' + src +
            '" alt="' + html.escape(caption, quote=True) + '"/></a><figcaption>' +
            html.escape(caption) + '</figcaption></figure>')


source = SOURCE.read_text()
body = markdown.markdown(source, extensions=["tables"])
tree = ET.fromstring("<main>" + body + "</main>")
for link in tree.iter("a"):
    if link.get("href", "").endswith("/ide-menu-illustrated.html"):
        link.set("href", "#section-0")
illustrated = 0
for li in tree.iter("li"):
    strong = li.find("strong")
    if strong is None:
        strong = li.find("p/strong")
    if strong is None:
        continue
    label = "".join(strong.itertext())
    fragment = figure(label, True)
    if fragment:
        li.append(ET.fromstring("<div class='preview'>" + fragment + "</div>"))
        illustrated += bool(lookup(label))
for row in tree.findall(".//tbody/tr"):
    cells = row.findall("td")
    if cells:
        label = "".join(cells[0].itertext())
        fragment = figure(label, True)
        if fragment:
            cells[-1].append(ET.fromstring("<div class='preview'>" + fragment + "</div>"))
            illustrated += bool(lookup(label))

toc = []
for i, heading in enumerate(tree.findall("h2")):
    heading.set("id", f"section-{i}")
    toc.append(f'<a href="#section-{i}">{html.escape("".join(heading.itertext()))}</a>')

unavailable = [c["label"] for c in captures if c["status"] != "captured"]
note = (f"{len(captures)} views captured in a fresh browser session. Small screenshots "
        "show the first viewport, not the entire page. Commands were not executed; "
        "all browser-originated non-read HTTP requests were blocked. "
        "Duplicate destinations reuse the same image. Host-page images are labelled "
        "where a conditional dialog or selected-artifact panel was not opened.")
if unavailable:
    note += " Unavailable/incomplete captures: " + ", ".join(unavailable) + "."
css = """
*{box-sizing:border-box}body{margin:0;background:#f4f5f8;color:#202737;font:15px/1.65 system-ui,sans-serif}
header,main,nav{max-width:1100px;margin:auto;padding:24px 36px}
header{padding-bottom:10px}nav{display:flex;flex-wrap:wrap;gap:8px;padding-top:8px}
nav a{background:white;border:1px solid #d8dde7;border-radius:6px;padding:5px 10px;font-size:12px}
main{background:#fff;border:1px solid #e1e4ec;border-radius:12px;margin-bottom:40px}
h1{line-height:1.2}h2{margin-top:40px;border-bottom:2px solid #d9e0ec;padding-bottom:8px;scroll-margin-top:20px}
li{margin:14px 0}li li{margin:10px 0}figure{margin:12px 0 18px;max-width:320px;break-inside:avoid}
img{display:block;max-width:100%;height:auto;border:1px solid #c7cfdd;border-radius:5px}
figcaption,.capture-note{font-size:11px;color:#526078;line-height:1.4;margin-top:5px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{border:1px solid #d9dfea;padding:12px;vertical-align:top}
th{background:#edf1f7}td figure{min-width:180px}a{color:#234f9d}code{font-size:.87em;overflow-wrap:anywhere}
.notice{background:#eaf0fb;border-left:4px solid #315da8;padding:16px}
@media(max-width:700px){header,main,nav{padding:16px}table{display:block;overflow:auto}}
@media print{body{background:white}nav{display:none}main{border:0}h2{break-after:avoid}a{color:inherit}}
"""
document = ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Church Machine IDE — illustrated page hierarchy</title><style>" +
            css + "</style><header><h1>IDE illustrated page hierarchy</h1>"
            "<p class='notice'>" + html.escape(note) + "</p></header><nav>" +
            "".join(toc) + "</nav>" + ET.tostring(tree, encoding="unicode", method="html") + "</html>")
(OUT / "ide-menu-illustrated.html").write_text(document)

# Preserve editable Markdown and add local-image references in the same hierarchy.
lines = source.splitlines()
result, active = [], None
for line in lines:
    match = re.match(r"^(\s*)- \*\*([^*]+)\*\*", line)
    boundary = match or line.startswith("#") or line.startswith("|")
    if boundary and active:
        indent, label = active
        fragment = figure(label, False)
        if fragment:
            result.extend(["", indent + "  " + fragment, ""])
        active = None
    if match:
        active = match.group(1), match.group(2)
    result.append(line)
if active:
    fragment = figure(active[1], False)
    if fragment:
        result.extend(["", active[0] + "  " + fragment])
(OUT / "ide-menu-illustrated.md").write_text(
    "> Illustrated edition. Keep this file beside its supplied images, or use the self-contained HTML edition.\n\n" +
    "\n".join(result) + "\n")
print(json.dumps({"captures":len(captures), "illustratedEntries":illustrated,
                  "unavailable":unavailable, "htmlBytes":len(document.encode())},indent=2))
