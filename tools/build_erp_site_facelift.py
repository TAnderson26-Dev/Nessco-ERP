"""Build a self-contained native SharePoint presentation deployment."""

import html
import json
from pathlib import Path
import re

import build_erp_portal as portal

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.0"


def contract():
    workspaces = []
    for page in portal.pages():
        # Keep the deployed list/view bindings, but replace the long inline menu
        # with native, themed sections and a compact workspace directory.
        workspaces.append({
            "name": f"ERP-{page['slug']}.aspx",
            "title": "ERP Command Center" if page["slug"] == "Overview" else page["title"],
            "list": page["list"],
            "view": page["view"],
            "overview": page["slug"] == "Overview",
            "description": html.unescape(re.search(r"<p>(.*?)</p>", page["intro"]).group(1)),
        })
    return {
        "version": VERSION, "portalMarker": portal.OWNER_MARKER,
        "site": portal.ERP_SITE, "sitePath": portal.SITE_PATH,
        "homepage": "SitePages/ERP-Overview.aspx",
        "logo": portal.LOGO_PATH,
        "pages": workspaces,
        "workspaceViews": [
            {"list": v["list"], "title": v["title"]}
            for v in portal.view_contracts() if not v["format"]
        ],
        "navigation": [
            {"title": "Command Center", "page": "ERP-Overview.aspx"},
            {"title": "Projects", "page": "ERP-Projects.aspx"},
            {"title": "Procurement", "page": "ERP-Procurement.aspx"},
            {"title": "Receiving & Logistics", "page": "ERP-Receiving.aspx"},
            {"title": "Document Control", "page": "ERP-Documents.aspx"},
            {"title": "Integration & Health", "page": "ERP-Readiness.aspx"},
        ],
        "rowFormat": {
            "$schema": "https://developer.microsoft.com/json-schemas/sp/v2/view-formatting.schema.json",
            "additionalRowClass": "=if(@rowIndex % 2 == 0, 'ms-bgColor-neutralLighterAlt', '')",
        },
        "theme": {
            "isInverted": False,
            "palette": {
                "themePrimary": "#10335e", "themeLighterAlt": "#f1f4f8",
                "themeLighter": "#c9d5e4", "themeLight": "#9eb4cf",
                "themeTertiary": "#5277a4", "themeSecondary": "#244a78",
                "themeDarkAlt": "#0e2e55", "themeDark": "#0c2748",
                "themeDarker": "#091d35", "neutralLighterAlt": "#f8f9fb",
                "neutralLighter": "#eef2f7", "neutralLight": "#e1e6ed",
                "neutralQuaternaryAlt": "#d6dce5", "neutralQuaternary": "#cbd3df",
                "neutralTertiaryAlt": "#bcc6d4", "neutralTertiary": "#8593a6",
                "neutralSecondary": "#536174", "neutralPrimaryAlt": "#34455b",
                "neutralPrimary": "#22303f", "neutralDark": "#152334",
                "black": "#101b29", "white": "#ffffff",
                "primaryBackground": "#ffffff", "primaryText": "#22303f",
                "accent": "#f26d32",
            },
        },
        "notice": "Operational snapshots, not financial accounts. Run ERP Portal Refresh "
                  "to publish current dashboard metrics. Prepared workspaces are not connected integrations.",
        "directory": "<h2>Explore your ERP</h2><ul>" + "".join(
            '<li><a href="' + portal.SITE_PATH + "/SitePages/" + p["name"] + '">' +
            html.escape(p["title"]) + "</a></li>" for p in workspaces
        ) + "</ul>",
    }


def installer():
    template = (ROOT / "tools/erp_site_facelift.template.ps1").read_text()
    return template.replace("__CONTRACT__", json.dumps(contract(), indent=2))


def main():
    (ROOT / "ERP Site Facelift.ps1").write_text(installer(), encoding="utf-8")


if __name__ == "__main__":
    main()
