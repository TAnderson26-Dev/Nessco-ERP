"""Build ERP Site Facelift Restore v1.1.3-r1 from the archived v1.1.3 Restore.

v1.1.3 Restore is the only restore that accepts v1.1.2 backups. Its backup schema
required page Description and view CustomFormatter, which SharePoint omits when
null, so a real v1.1.2 backup failed Restore_Backup validation. r1 changes only
those two required lists; every other byte of the definition is unchanged.
"""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packages/releases/ERP_Site_Facelift_Restore_v1.1.3.zip"
TARGET = ROOT / "packages/releases/ERP_Site_Facelift_Restore_v1.1.3-r1.zip"
REVISION = "1.1.3-r1"


def patch_definition(document):
    schema = document["properties"]["definition"]["actions"]["Restore_Backup"]["inputs"]["schema"]
    page = schema["properties"]["pages"]["items"]["properties"]["page"]
    view = schema["properties"]["libraries"]["items"]["properties"]["view"]
    for target, field in ((page, "Description"), (view, "CustomFormatter")):
        if field not in target["required"] or target["properties"][field]["type"] != ["string", "null"]:
            raise ValueError(f"Unexpected archived v1.1.3 schema for {field}")
        target["required"].remove(field)
    return document


def build():
    with ZipFile(SOURCE) as source, ZipFile(TARGET, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            raw = source.read(info.filename)
            document = json.loads(raw)
            if json.dumps(document, indent=2).encode() != raw:
                raise ValueError(f"Archived {info.filename} does not round-trip; refusing to rewrite it")
            if info.filename.endswith("/definition.json"):
                document = patch_definition(document)
            elif info.filename == "manifest.json":
                details = document["details"]
                details["description"] = details["description"].replace("1.1.3", REVISION, 1)
            target.writestr(info, json.dumps(document, indent=2))
    return TARGET


if __name__ == "__main__":
    print(build())
