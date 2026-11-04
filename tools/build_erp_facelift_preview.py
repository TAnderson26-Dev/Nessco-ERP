"""Render generated SharePoint page canvases as local, data-free approximations."""

import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_erp_facelift_flow as flow
import build_erp_portal as portal

OUTPUT = ROOT / "mockups" / "ERP_Facelift_Native_Preview.html"
WORKSPACE_OUTPUT = ROOT / "mockups" / "ERP_Facelift_Workspaces_Preview"
PACKAGE = ROOT / "packages" / "releases" / f"ERP_Site_Facelift_v{flow.VERSION}.zip"
CONTROL = re.compile(
    r'<div data-sp-canvascontrol="" data-sp-canvasdataversion="1\.0" '
    r'data-sp-controldata="(.*?)"><div (.*?)'
    r'(?=<div data-sp-canvascontrol="" data-sp-canvasdataversion="1\.0" '
    r'data-sp-controldata="|\Z)', re.S)
RICH = re.compile(r'data-sp-rte="">(.*?)</div></div>\s*$', re.S)
WEBPART = re.compile(r'data-sp-webpartdata="(.*?)"><div data-sp-componentid=', re.S)


def shipped_contract():
    with ZipFile(PACKAGE) as archive:
        root_manifest = json.loads(archive.read("manifest.json"))
        package_path = next(name for name in archive.namelist()
                            if name.endswith("/definition.json"))
        package = json.loads(archive.read(package_path))
    definition = package["properties"]["definition"]
    expected_description = f"ERP Site Facelift {flow.VERSION} - presentation only"
    if root_manifest["details"]["description"] != expected_description:
        raise ValueError(f"The preview only accepts the audited v{flow.VERSION} facelift package")
    if definition != flow.definition():
        raise ValueError(f"The v{flow.VERSION} ZIP differs from the current facelift generator; rebuild and audit the ZIP first")
    actions = definition["actions"]
    migration = actions["Apply_Or_Preflight"]["actions"]
    return {
        "pages": actions["Preflight_Workspaces"]["foreach"],
        "navigation_parent": migration["Create_Workspaces_Menu"]["inputs"]["parameters"]["parameters/body"],
        "navigation_children": migration["Create_Workspace_Links"]["foreach"],
        "header": migration["Apply_Site_Header"]["inputs"]["parameters"]["parameters/body"],
        "logo_default": definition["triggers"]["manual"]["inputs"]["schema"]["properties"]["text"]["default"],
        "site_url": actions["Read_Site_Presentation"]["inputs"]["parameters"]["dataset"],
        "version": flow.VERSION,
    }


class SafeRichText(HTMLParser):
    allowed = {"p", "span", "h1", "h2", "h3", "strong", "b", "em", "i",
               "a", "img", "ul", "ol", "li", "br"}
    void = {"img", "br"}
    style_properties = {"color", "display", "width", "height", "max-height", "margin-bottom"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.skip_depth:
            if tag in {"script", "style"}:
                self.skip_depth += 1
            return
        if tag in {"script", "style", "iframe", "object"}:
            self.skip_depth = 1
            return
        if tag not in self.allowed:
            return
        if tag == "a":
            self.parts.append('<a class="inline-link" href="' + html.escape(preview_href(attrs.get("href", "")), quote=True) + '">')
            return
        safe_attrs = []
        if tag == "img":
            source = attrs.get("src", "")
            if not source.startswith(("https://", "http://")):
                source = ""
            safe_attrs.extend((('src', source), ('alt', attrs.get("alt", ""))))
        if attrs.get("style"):
            styles = []
            for item in attrs["style"].split(";"):
                if ":" not in item:
                    continue
                name, value = (part.strip() for part in item.split(":", 1))
                if name in self.style_properties and not any(token in value.lower() for token in ("url(", "expression", "javascript")):
                    styles.append(name + ":" + value)
            if styles:
                safe_attrs.append(("style", ";".join(styles)))
        encoded = "".join(" " + name + '=\"' + html.escape(value, quote=True) + '\"'
                          for name, value in safe_attrs if value)
        self.parts.append("<" + tag + encoded + (" />" if tag in self.void else ">"))

    def handle_endtag(self, tag):
        if self.skip_depth:
            if tag in {"script", "style"}:
                self.skip_depth -= 1
            return
        if tag == "a":
            self.parts.append("</a>")
        elif tag in self.allowed and tag not in self.void:
            self.parts.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(html.escape(data))


def safe_markup(value):
    parser = SafeRichText()
    parser.feed(value)
    parser.close()
    return "".join(parser.parts)


def parse_controls(canvas):
    controls = []
    for match in CONTROL.finditer(canvas):
        control = json.loads(html.unescape(match.group(1)))
        body = match.group(2)
        rich = RICH.search(body)
        webpart = WEBPART.search(body)
        controls.append({"position": control.get("position", {}),
                         "emphasis": control.get("emphasis", {}).get("zoneEmphasis", 0),
                         "rich": rich.group(1) if rich else None,
                         "webpart": json.loads(html.unescape(webpart.group(1))) if webpart else None})
    if not controls:
        raise ValueError("No native controls could be parsed from the Overview canvas")
    return sorted(controls, key=lambda item: (item["position"].get("zoneIndex", 0),
        item["position"].get("sectionIndex", 0), item["position"].get("controlIndex", 0)))


def preview_href(url):
    page = re.search(r"/SitePages/(ERP-[A-Za-z-]+)\.aspx$", url or "")
    if page:
        if page.group(1) == "ERP-Overview":
            return "../ERP_Facelift_Native_Preview.html" if PAGE_DEPTH["value"] else "ERP_Facelift_Native_Preview.html"
        prefix = "" if PAGE_DEPTH["value"] else WORKSPACE_OUTPUT.name + "/"
        return prefix + page.group(1) + ".html"
    if (url or "").startswith("/"):
        return "https://nesscogroup.sharepoint.com" + url.replace(" ", "%20")
    return url if (url or "").startswith(("https://", "http://")) else "#"


PAGE_DEPTH = {"value": 0}


def quick_link_cards(part):
    properties = part.get("properties", {})
    labels = part.get("serverProcessedContent", {}).get("searchablePlainTexts", {})
    links = part.get("serverProcessedContent", {}).get("links", {})
    layout = properties.get("layoutId", "Waffle")
    show_description = layout == "List" and properties.get("listLayoutOptions", {}).get("showDescription", True)
    cards = []
    for index, item in enumerate(properties.get("items", [])):
        title = labels.get(f"items[{index}].title", "Quick link")
        description = labels.get(f"items[{index}].description", item.get("description", ""))
        icon = item.get("fabricReactIcon", {}).get("iconName", "Link")
        href = preview_href(links.get(f"items[{index}].sourceItem.url", ""))
        # The package stores only the Fluent icon name; SharePoint draws the glyph.
        icon_markup = ('<span class="icon-name" title="Packaged Fluent icon name">' +
                       html.escape(icon) + '</span>')
        copy = '<strong>' + html.escape(title) + '</strong>'
        if show_description and description:
            copy += '<small>' + html.escape(description) + '</small>'
        cards.append('<a class="ql-item" href="' + html.escape(href, quote=True) + '" title="' +
                     html.escape(description, quote=True) + '">' + icon_markup +
                     '<span class="ql-copy">' + copy + '</span></a>')
    heading = labels.get("title", "")
    return (('<h2 class="ql-title">' + html.escape(heading) + '</h2>' if heading else '') +
            '<div class="ql ql-' + html.escape(layout.lower()) + '">' + "".join(cards) + '</div>')


def list_binding(part, spec):
    properties = part.get("properties", {})
    for prefix, binding in (("__PORTAL_", spec),
                            ("__FACELIFT_COMPANION_", spec.get("companion", {}))):
        if properties.get("selectedListId") != prefix + "LIST_ID__":
            continue
        if (not binding or properties.get("selectedViewId") != prefix + "VIEW_ID__"
                or properties.get("selectedListUrl") != prefix + "LIST_ROOT__"
                or part.get("serverProcessedContent", {}).get("searchablePlainTexts", {}).get("listTitle")
                != binding["list"]):
            raise ValueError(f"List label, view or root does not match its binding on {spec['name']}")
        return binding
    raise ValueError(f"Unknown List binding on {spec['name']}")


def render_control(control, quick_links_id, list_webpart_id, spec):
    if control["rich"] is not None:
        rich = control["rich"].replace("__FACELIFT_LIBRARIES__",
            "<li>Document library links are populated from SharePoint during preflight.</li>")
        return '<div class="rich">' + safe_markup(rich) + '</div>'

    part = control["webpart"]
    if part is None:
        raise ValueError(f"Unrecognized native control on {spec['name']}")
    component_id = part.get("id")
    if component_id == quick_links_id:
        return quick_link_cards(part)
    elif component_id == list_webpart_id:
        binding = list_binding(part, spec)
        title, view = html.escape(binding["list"]), html.escape(binding["view"])
        return ('<div class="list-part" data-list="' + title + '" data-view="' + view +
                '"><div class="part-heading"><h3>' + title + '</h3>' +
                '<span>See all</span></div><div class="metrics-empty">'
                '<strong>Runtime list data not loaded</strong>'
                '<small>Packaged view: <strong>' + view + '</strong></small>'
                '<small>List and view IDs are resolved independently during Preflight. '
                'The local preview does not query or invent records.</small></div></div>')
    raise ValueError(f"Unsupported native web part on {spec['name']}: {component_id}")


EMPHASIS_NAMES = {0: "None", 1: "Neutral", 2: "Soft", 3: "Strong"}


def render_slot(controls, start, quick_links_id, list_webpart_id, spec):
    factor = int(controls[0]["position"].get("sectionFactor", 12))
    body = "".join(render_control(control, quick_links_id, list_webpart_id, spec)
                   for control in controls)
    return ('<section class="canvas-slot" style="grid-column:' + str(start) + ' / span ' +
            str(factor) + '">' + body + '</section>')


def zone_emphasis(controls):
    values = {int(control["emphasis"] or 0) for control in controls}
    if len(values) != 1:
        raise ValueError("Controls in one SharePoint section must share the same emphasis")
    return values.pop()


def build(page_name=None):
    contract = shipped_contract()
    spec = next((page for page in contract["pages"]
                 if page["name"] == page_name), None) if page_name else next(
                     page for page in contract["pages"] if page.get("overview"))
    if spec is None:
        raise ValueError(f"Page {page_name!r} is not present in the shipped package")
    PAGE_DEPTH["value"] = 0 if spec.get("overview") else 1
    controls = parse_controls(spec["canvas"])
    parts = [control["webpart"] for control in controls if control["webpart"]]
    quick_ids = {part["id"] for part in parts if "items" in part.get("properties", {})}
    list_ids = {part["id"] for part in parts if "selectedListId" in part.get("properties", {})}
    if quick_ids != {flow.QUICK_LINKS_ID} or not list_ids.issubset({portal.LIST_WEBPART}):
        raise ValueError("Canvas contains unexpected or unsupported packaged web parts")
    actual_lists = [list_binding(part, spec)["list"] for part in parts if part["id"] == portal.LIST_WEBPART]
    expected_lists = [] if spec["list"] in portal.PRIVATE else [spec["list"]]
    if spec.get("companion"):
        expected_lists.append(spec["companion"]["list"])
    if sorted(actual_lists) != sorted(expected_lists):
        raise ValueError(f"Canvas List web parts do not match the destinations on {spec['name']}")
    quick_links_id, list_webpart_id = flow.QUICK_LINKS_ID, portal.LIST_WEBPART
    zones = {}
    for control in controls:
        zones.setdefault(control["position"].get("zoneIndex", 0), []).append(control)
    zone_html = []
    for zone_number, zone_controls in sorted(zones.items()):
        slots = {}
        for control in zone_controls:
            position = control["position"]
            key = (position.get("sectionIndex", 1), position.get("sectionFactor", 12))
            slots.setdefault(key, []).append(control)
        start, slot_html = 1, ""
        for (_, factor), slot in sorted(slots.items()):
            slot_html += render_slot(slot, start, quick_links_id, list_webpart_id, spec)
            start += int(factor)
        if start - 1 > 12:
            raise ValueError(f"Section {zone_number} is wider than the SharePoint 12-column canvas")
        emphasis = zone_emphasis(zone_controls)
        zone_html.append('<div class="canvas-band emphasis-' + str(emphasis) + '"><div class="band-label">Section ' +
                         str(zone_number) + ' | zoneEmphasis ' + str(emphasis) + ' (' + EMPHASIS_NAMES[emphasis] +
                         ')</div><div class="canvas-zone">' + slot_html + '</div></div>')
    parent = contract["navigation_parent"]
    children = contract["navigation_children"]
    child_markup = "".join('<a href="' + html.escape(preview_href("/SitePages/" + item["page"]), quote=True) + '">' +
                           html.escape(item["title"]) + '</a>' for item in children)
    navigation = ('<span class="existing-nav" title="Existing navigation nodes are preserved; live titles unavailable offline">'
                  'Existing site links</span><div class="nav-menu"><span tabindex="0">' + html.escape(parent["Title"]) +
                  ' &#9662;</span><div class="nav-dropdown">' + child_markup + '</div></div>')
    logo_path = html.escape(contract["logo_default"], quote=True)
    header_settings = contract["header"]
    header_emphasis = int(header_settings["HeaderEmphasis"])
    header_label = ("HeaderLayout=" + str(header_settings["HeaderLayout"]) +
        " | HeaderEmphasis=" + str(header_emphasis) + " (" + EMPHASIS_NAMES[header_emphasis] + ")")
    overview = bool(spec.get("overview"))
    preview_title = "Overview" if overview else spec["title"]
    preview_name = "ERP-Overview.aspx" if overview else spec["name"]
    index_href = "index.html" if PAGE_DEPTH["value"] else WORKSPACE_OUTPUT.name + "/index.html"
    return '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ERP Facelift Preview | ''' + html.escape(preview_title) + '''</title>
<style>
:root{color-scheme:light;--neutralPrimary:#323130;--neutralSecondary:#605e5c;--neutralLight:#c8c6c4;--neutralLighter:#f3f2f1;--soft:#e1dfdd;--strong:#605e5c;--link:#323130}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--neutralPrimary);font:14px/1.5 "Segoe UI",Tahoma,sans-serif}a{color:inherit;text-decoration:none}
.icon-name{display:inline-grid;place-items:center;min-width:44px;max-width:100%;padding:3px 6px;border:1px dashed var(--neutralSecondary);border-radius:3px;background:#fff;color:var(--neutralSecondary);font:11px/1.2 Consolas,monospace;word-break:break-all}.band-label{max-width:1204px;margin:0 auto 10px;font:11px/1.3 Consolas,monospace;opacity:.75}
.preview-note{padding:8px 24px;background:#fff4ce;border-bottom:1px solid #e8d9a0;color:#3b4a5b;font-size:12px}.preview-note a{text-decoration:underline}
.suite-bar{height:48px;display:flex;align-items:center;padding:0 16px;background:#323130;color:#fff;font-size:13px;font-weight:600}
.site-header{display:flex;align-items:center;gap:20px;min-height:64px;padding:0 32px;border-bottom:1px solid var(--neutralLight)}.site-header.emphasis-0{background:#fff}.site-header.emphasis-1{background:var(--neutralLighter)}.site-header.emphasis-2{background:var(--soft)}.site-header.emphasis-3{background:var(--strong);color:#fff}
.logo-placeholder{display:grid;place-content:center;width:120px;height:40px;border:1px dashed var(--neutralSecondary);font-size:10px;text-align:center;line-height:1.2}.site-title{font-size:18px;font-weight:600}
.site-nav{display:flex;align-self:stretch;align-items:stretch;gap:4px}.existing-nav,.nav-menu>span{display:flex;align-items:center;padding:0 12px;font-size:14px}.existing-nav{font-style:italic;opacity:.7}.nav-menu{position:relative;display:flex}.nav-menu>span{cursor:pointer}.nav-menu:hover>span,.nav-menu:focus-within>span{background:var(--neutralLight)}
.nav-dropdown{position:absolute;z-index:5;top:100%;left:0;min-width:240px;display:none;padding:6px 0;background:#fff;color:var(--neutralPrimary);border:1px solid var(--neutralLight);box-shadow:0 6px 16px rgba(9,29,53,.18)}.nav-menu:hover .nav-dropdown,.nav-menu:focus-within .nav-dropdown{display:block}.nav-dropdown a{display:block;padding:9px 16px}.nav-dropdown a:hover,.nav-dropdown a:focus-visible{background:var(--soft);outline:0}
.header-info{margin-left:auto;font-size:11px;opacity:.75;text-align:right}
.canvas-band{padding:28px 32px}.canvas-band.emphasis-0{background:#fff}.canvas-band.emphasis-1{background:var(--neutralLighter)}.canvas-band.emphasis-2{background:var(--soft)}.canvas-band.emphasis-3{background:var(--strong);color:#fff}
.canvas-zone{max-width:1204px;margin:0 auto;display:grid;grid-template-columns:repeat(12,minmax(0,1fr));column-gap:28px;row-gap:18px;align-items:start}.canvas-slot{min-width:0}
.rich h1{font-size:40px;line-height:1.12;margin:6px 0 12px;font-weight:600}.rich h2{font-size:22px;line-height:1.25;margin:0 0 6px;font-weight:600}.rich p{margin:0 0 10px;color:var(--neutralSecondary)}.emphasis-3 .rich p,.emphasis-3 .rich h2{color:#fff}.rich img{display:block;max-width:100%;height:auto;object-fit:cover}.rich ul{padding-left:20px;color:var(--neutralSecondary)}.inline-link{color:var(--strong);text-decoration:underline}
.ql-title{margin:0 0 14px;font-size:20px;font-weight:600}.ql-item strong{display:block;font-weight:600}.ql-item small{display:block;color:var(--neutralSecondary);font-size:12px}
.ql-waffle{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}.ql-waffle .ql-item{min-height:132px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:16px 12px;background:#fff;color:var(--neutralPrimary);border:1px solid var(--neutralLight);border-radius:4px;text-align:center}.ql-waffle small{display:none}
.ql-list{display:grid;gap:2px}.ql-list .ql-item{display:grid;grid-template-columns:120px minmax(0,1fr);align-items:center;gap:12px;padding:10px 8px;border-radius:4px}.ql-list .icon-name{justify-self:center}
.ql-compactcard{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}.ql-compactcard .ql-item{display:flex;align-items:center;gap:10px;min-height:44px;padding:8px 12px;background:#fff;border:1px solid var(--neutralLight);border-radius:4px;font-size:13px}
.ql-item:hover{border-color:var(--neutralSecondary)}.ql-item:focus-visible{outline:2px solid var(--link);outline-offset:2px}.ql-list .ql-item:hover{background:var(--soft)}
.list-part{border:1px solid var(--neutralLight);background:#fff}.part-heading{display:flex;align-items:center;justify-content:space-between;padding:12px 14px;border-bottom:1px solid var(--neutralLight)}.part-heading h3{margin:0;font-size:16px;font-weight:600}.part-heading span{color:var(--strong);font-size:13px;font-weight:600}.metrics-empty{display:grid;gap:4px;padding:22px 14px}.metrics-empty small{color:var(--neutralSecondary)}
footer{max-width:1204px;margin:auto;padding:14px 32px 28px;color:var(--neutralSecondary);font-size:12px}
@media(max-width:760px){.site-header{flex-wrap:wrap;padding:8px 16px}.header-info{display:none}.nav-dropdown{left:auto;right:0;width:240px;min-width:0;max-width:calc(100vw - 32px)}.canvas-band{padding:22px 16px}.canvas-zone{grid-template-columns:minmax(0,1fr)}.canvas-slot{grid-column:1!important}.rich h1{font-size:30px}}
</style>
</head>
<body>
<div class="preview-note"><strong>Rendered only from the built v''' + flow.VERSION + ''' package: ''' + html.escape(preview_name) + '''.</strong> Base UI review, not a live site screenshot. The package does not set a theme, so section emphasis is drawn in neutral greys and labeled with its packaged level; in SharePoint, Soft and Strong take the site's selected theme colors. Icons show the packaged Fluent icon name; SharePoint draws the glyph. Logo, site title, existing navigation and list rows are not in the package and appear as placeholders. List labels and view bindings are checked against the package, not the design mockups. <a href="''' + index_href + '''">All packaged page previews</a>.</div>
<header class="site-header emphasis-''' + str(header_emphasis) + '''"><span class="logo-placeholder" title="Default logo path: ''' + logo_path + '''">Site logo<br>(Site Assets)</span><span class="site-title">Existing site title</span><nav class="site-nav" aria-label="SharePoint navigation">''' + navigation + '''</nav><div class="header-info">''' + html.escape(header_label) + '''</div></header>
<main>''' + "".join(zone_html) + '''</main>
<footer>Layout widths, spacing and fonts approximate SharePoint rendering of the packaged web part properties (section factors, Quick Links layoutId, List web part binding). Nothing on this page is taken from the mockups.</footer>
</body>
</html>'''


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build(), encoding="utf-8")
    contract = shipped_contract()
    workspace_pages = [page for page in contract["pages"] if not page.get("overview")]
    WORKSPACE_OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for page in workspace_pages:
        filename = page["name"].replace(".aspx", ".html")
        (WORKSPACE_OUTPUT / filename).write_text(build(page["name"]), encoding="utf-8")
        links.append('<li><a href="' + html.escape(filename, quote=True) + '">' +
                     html.escape(page["title"]) + '</a></li>')
    (WORKSPACE_OUTPUT / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>ERP Facelift Workspace Previews</title>'
        '<h1>ERP Facelift v' + flow.VERSION + ' workspace canvas previews</h1>'
        '<p>Generated from the shipped package; offline approximation only. '
        '<a href="../ERP_Facelift_Native_Preview.html">Open the Overview preview</a>.</p><ul>' +
        "".join(links) + '</ul>', encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    print(f"Wrote {len(workspace_pages)} workspace previews to {WORKSPACE_OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
