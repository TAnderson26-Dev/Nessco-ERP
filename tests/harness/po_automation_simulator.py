"""Execute generated PDF flow expressions against an in-memory SharePoint contract."""

import base64
import copy
from datetime import timedelta
import json
import re
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import jsonschema

from flow4_simulator import ActionFailed, Simulator, format_time, parse_time


class PdfSimulator(Simulator):
    def __init__(self, definition, store):
        super().__init__(definition, store["lists"], now=store["now"])
        self.store = store
        self.action_count = 0

    def call(self, name, values):
        extensions = {
            "base64ToBinary": lambda value: base64.b64decode(value, validate=True),
            "isInt": lambda value: re.fullmatch(r"[+-]?\d+", str(value)) is not None,
            "endsWith": lambda text, suffix: text.endswith(suffix),
            "lessOrEquals": lambda left, right: left <= right,
            "substring": lambda text, start, size: text[start:start + size],
            "addMinutes": lambda stamp, minutes: format_time(parse_time(stamp) + timedelta(minutes=minutes)),
            "skip": lambda array, count: array[count:],
            "actions": lambda action: self.results[action],
            "convertFromUtc": lambda stamp, zone: parse_time(stamp).astimezone(
                ZoneInfo({"Central Standard Time": "America/Chicago", "UTC": "UTC"}[zone])).isoformat(),
        }
        return extensions[name](*values) if name in extensions else super().call(name, values)

    def run_action(self, name, action):
        self.action_count += 1
        if action["type"] == "IncrementVariable":
            inputs = action["inputs"]
            self.variables[inputs["name"]] += self.evaluate(inputs["value"])
            self.results[name] = {"outputs": None, "body": None, "status": "Succeeded"}
            return "Succeeded"
        if action["type"] == "ParseJson":
            try:
                body = self.evaluate(action["inputs"]["content"])
                jsonschema.validate(body, action["inputs"]["schema"])
                self.results[name] = {"outputs": body, "body": body, "status": "Succeeded"}
                return "Succeeded"
            except jsonschema.ValidationError as error:
                self.results[name] = {"outputs": None, "body": None, "status": "Failed"}
                self.failed.append(f"{name}: {error.message}")
                return "Failed"
        return super().run_action(name, action)

    def run_group(self, actions):
        if getattr(self, "terminated", None):
            return "Failed" if self.terminated["runStatus"] == "Failed" else "Succeeded"
        # Terminate stops the whole workflow, including sibling dependency chains.
        pending = dict(actions)
        statuses = {}
        while pending and not getattr(self, "terminated", None):
            ready = [name for name, action in pending.items()
                     if all(dep in statuses for dep in action.get("runAfter", {}))]
            if not ready:
                raise RuntimeError(f"Unresolvable runAfter: {sorted(pending)}")
            for name in ready:
                if getattr(self, "terminated", None):
                    break
                action = pending.pop(name)
                allowed = all(statuses[dep] in states
                              for dep, states in action.get("runAfter", {}).items())
                statuses[name] = self.run_action(name, action) if allowed else "Skipped"
        return "Failed" if ("Failed" in statuses.values() or
                           (getattr(self, "terminated", None) or {}).get("runStatus") == "Failed") else "Succeeded"

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        operation = inputs["host"]["operationId"]
        source = params["dataset"].endswith("/SystemsIntegrationProjects")
        store = self.store
        if operation in ("CreateFile", "UpdateFile", "GetFileMetadataByPath"):
            if source:
                raise AssertionError("Source writes/metadata upload operations are never allowed")
            prefix = "/sites/HoustonOperationsERP"
            if operation == "GetFileMetadataByPath":
                path = prefix + params["path"]
                if path not in store["files"]:
                    raise ActionFailed(f"404 file: {path}")
                return {"Id": path}
            path = (prefix + params["folderPath"] + "/" + params["name"]
                    if operation == "CreateFile" else params["id"])
            if operation == "CreateFile" and path in store["files"]:
                raise ActionFailed("409 file exists; use UpdateFile")
            if operation == "UpdateFile" and path not in store["files"]:
                raise ActionFailed(f"404 file: {path}")
            if path.rsplit("/", 1)[0] not in store["folders"]:
                raise ActionFailed("404 parent folder")
            payload = params["body"]
            if not isinstance(payload, bytes):
                raise ActionFailed("Binary connector upload requires decoded bytes")
            store["files"][path] = (payload + b"damaged" if store.get("corrupt_upload") else payload)
            return {}
        if operation == "GetFileContentByPath":
            prefix = "/sites/SystemsIntegrationProjects" if source else "/sites/HoustonOperationsERP"
            path = prefix + params["path"]
            if path not in store["files"]:
                raise ActionFailed(f"404 file: {path}")
            return {"$content": base64.b64encode(store["files"][path]).decode()}
        if operation != "HttpRequest":
            raise ActionFailed(f"Unsupported connector operation {operation}")
        method, url = params["parameters/method"], params["parameters/uri"]
        payload = params.get("parameters/body")
        store["calls"].append((params["dataset"], method, url))
        if source:
            if method != "GET":
                raise AssertionError("Source writes are never allowed")
            if url.startswith("_api/web/lists?"):
                return {"value": copy.deepcopy(store["libraries"])}
            library = re.search(r"lists\(guid'([^']+)'\)", url)
            if library:
                if "File_x0020_Size" in url:
                    raise ActionFailed("400: The field or property 'File_x0020_Size' does not exist.")
                if "File/Length" not in url or "$expand=File" not in url:
                    raise ActionFailed("File.Length requires explicit selection and expansion")
                item_id = re.search(r"Id eq (\d+)", url)
                if item_id:
                    rows = copy.deepcopy([row for row in store["sources"][library[1]]
                                          if row["Id"] == int(item_id[1])])
                    for row in rows:
                        row["File"].setdefault("TimeLastModified", row["Modified"])
                        row.update(copy.deepcopy(store.get("source_before_overrides", {})))
                        if name.endswith("Read_Source_After"):
                            if store.get("change_during_read"):
                                row["File"]["TimeLastModified"] = "2026-10-20T12:00:00Z"
                            row.update(copy.deepcopy(store.get("source_after_overrides", {})))
                    return {"value": rows}
                cursor = int(re.search(r"Id gt (\d+)", url)[1])
                return {"value": copy.deepcopy([
                    row for row in store["sources"][library[1]] if row["Id"] > cursor][:500])}
            identity = re.search(r"GetFileById\('([^']+)'\)", url)
            if identity:
                row = next(row for rows in store["sources"].values() for row in rows
                           if row["UniqueId"] == identity[1])
                metadata = {
                    "TimeLastModified": row["File"].get("TimeLastModified", row["Modified"]),
                    "Length": row["File"]["Length"], "UniqueId": row["UniqueId"],
                    "ListItemAllFields": {"Modified": row.get("expandedModified", row["Modified"])},
                }
                metadata.update(copy.deepcopy(store.get("source_before_overrides", {})))
                if name == "Read_Source_After" and store.get("change_during_read"):
                    metadata["TimeLastModified"] = "2026-10-20T12:00:00Z"
                if name == "Read_Source_After":
                    metadata.update(copy.deepcopy(store.get("source_after_overrides", {})))
                return metadata
            raise ActionFailed(f"Unsupported source URI {url}")
        if url == "_api/web/lists" and method == "POST":
            title = payload["Title"]
            if title in self.lists:
                raise ActionFailed("409 list exists")
            self.lists[title] = []
            store["fields"][title] = [{
                "InternalName": "Title", "TypeAsString": "Text", "Required": True,
                "Hidden": False, "ReadOnlyField": False, "Indexed": False, "EnforceUniqueValues": False,
            }]
            return {}
        if url.startswith("_api/web/lists?"):
            title = re.search(r"Title eq '([^']+)'", url)[1]
            return {"value": [{"Title": title}] if title in self.lists else []}
        if url == "_api/web/folders" and method == "POST":
            folder = payload["ServerRelativeUrl"]
            if folder.rsplit("/", 1)[0] not in store["folders"]:
                raise ActionFailed("404 parent folder")
            if folder in store["folders"]:
                raise ActionFailed("409 folder exists")
            store["folders"].add(folder)
            return {}
        folder = re.search(r"GetFolderByServerRelativeUrl\('([^']+)'\)", url)
        if folder:
            path = folder[1]
            if path not in store["folders"]:
                raise ActionFailed(f"404 folder {path}")
            if "/Files/add(" in url:
                leaf = re.search(r"Files/add\(url='([^']+)',overwrite=true\)", url)[1]
                if isinstance(payload, dict) and "$content" in payload:
                    # HttpRequest string coercion reproduces the live PDF corruption.
                    content = base64.b64decode(payload["$content"]).decode(
                        "utf-8", errors="replace").encode("utf-8")
                else:
                    content = payload.encode("utf-8")
                store["files"][path + "/" + leaf] = content
                return {}
            leaf = re.search(r"Name eq '([^']+)'", url)[1]
            full_path = path + "/" + leaf
            if "/Folders?" in url:
                return {"value": [{"Name": leaf}] if full_path in store["folders"] else []}
            return {"value": [{"Name": leaf, "Length": len(store["files"][full_path])}]
                    if full_path in store["files"] else []}
        match = re.search(r"getbytitle\('([^']+)'\)", url)
        if not match:
            raise ActionFailed(f"Unsupported ERP URI {url}")
        title = match[1]
        if title not in self.lists:
            raise ActionFailed(f"404 list {title}")
        if "/fields" in url:
            if "/CreateFieldAsXml" in url:
                if isinstance(payload, str):
                    payload = json.loads(payload)
                xml = ET.fromstring(payload["parameters"]["SchemaXml"])
                store["fields"][title].append({
                    "InternalName": "_x0053_ha256" if xml.attrib["Name"] == "Sha256" else xml.attrib["Name"],
                    "TypeAsString": xml.attrib["Type"],
                    "Required": False, "Hidden": False, "ReadOnlyField": False,
                    "Indexed": xml.attrib.get("Indexed") == "TRUE", "EnforceUniqueValues": False,
                })
                return {}
            if method == "POST":
                if title == "ERP PDF Reviews" and "Sha256" in payload:
                    raise ActionFailed("Unknown field Sha256; live internal name is _x0053_ha256")
                next(field for field in store["fields"][title] if field["InternalName"] == "Title").update(payload)
                return {}
            return {"value": copy.deepcopy(store["fields"][title])}
        rows = self.lists[title]
        if method == "POST":
            identity = re.search(r"/items\((\d+)\)", url)
            if identity:
                row = next(row for row in rows if row["Id"] == int(identity[1]))
                row.update(payload)
            else:
                if any(row["Title"] == payload["Title"] for row in rows):
                    raise ActionFailed("409 unique Title violation")
                row = dict(payload, Id=max([row["Id"] for row in rows] or [0]) + 1)
                rows.append(row)
            row["Modified"] = store["now"]
            return copy.deepcopy(row)
        filtered = list(rows)
        item_cursor = re.search(r"(?:^|[ &])Id gt (\d+)", url)
        if item_cursor:
            filtered = [row for row in filtered if row["Id"] > int(item_cursor[1])]
        for field, value in re.findall(r"(Title|JobKey|JobState|SourceLibraryId) eq '([^']+)'", url):
            filtered = [row for row in filtered if row.get(field) == value]
        lower = re.search(r"SourceItemId gt (\d+)", url)
        upper = re.search(r"SourceItemId le (\d+)", url)
        if lower:
            filtered = [row for row in filtered if row.get("SourceItemId", 0) > int(lower[1])]
        if upper:
            filtered = [row for row in filtered if row.get("SourceItemId", 0) <= int(upper[1])]
        limit = re.search(r"\$top=(\d+)", url)
        return {"value": copy.deepcopy(filtered[:int(limit[1])] if limit else filtered)}
