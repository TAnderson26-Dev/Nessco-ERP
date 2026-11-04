"""Patch the saved live intake and R15 backfill without source-side writes."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from build_intake_preflight import SOURCE, libraries
from build_procurement_import_flow import ERP_SITE, compose, condition, field, foreach, sp_http
from build_site_inventory_flow import build_package


ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.1.1"
LOG_ID = "1022edbb-b8e1-4b08-86f2-e974f97bed3c"
CONTROL_ID = "b40b4794-cbd8-40b1-a31c-88deb463418a"
INVOICE_ID = "5c747d95-8584-488f-ab2e-bf633225346b"
ACTOR_FIELDS = (
    "SourceEditorName", "SourceEditorEmail", "SourceEditorId",
    "SourceEditorModified", "SourceEditorBasis", "SourceEditorObservedAt",
)
CONTRACT = "outputs('Source_Contract')"


def walk(actions):
    for name, action in actions.items():
        yield name, action
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


def specs():
    return [{**entry, "scope": "SI_PROJECTS|" + entry["root"].upper().replace(" ", "_") + "|",
             "token": "SI_PROJECTS_" + entry["root"][:6]} for entry in libraries()]


def guard(expression, code, after=()):
    return condition(expression, {}, {
        "Stop_" + code: compose("@int('PAIRED INTAKE: " + code + "')")
    }, after=after)


def manual(actions, properties=None):
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": VERSION + ".0",
        "parameters": {"$authentication": {"type": "SecureObject", "defaultValue": {}},
                       "$connections": {"type": "Object", "defaultValue": {}}},
        "triggers": {"manual": {"type": "Request", "kind": "Button",
            "inputs": {"schema": {"type": "object", "properties": properties or {}}},
            "runtimeConfiguration": {"concurrency": {"runs": 1}}}},
        "actions": actions,
    }


def bind(value):
    if isinstance(value, dict):
        return {key: bind(child) for key, child in value.items()}
    if isinstance(value, list):
        return [bind(child) for child in value]
    if not isinstance(value, str):
        return value
    constants = {
        "600000 Projects": "root", "SI_PROJECTS|600000_PROJECTS|": "scope",
        "SI_PROJECTS_600000": "token", "494e1496-2d79-4408-b7f7-b61c009de82d": "id",
    }
    if value in constants:
        return "@" + CONTRACT + "?['" + constants[value] + "']"
    # Replace complete expression literals, never project-number substrings.
    if value.startswith("@"):
        for literal, key in constants.items():
            value = value.replace("'" + literal + "'", CONTRACT + "?['" + key + "']")
    value = value.replace("lists/getbytitle('600000 Projects')",
                          "lists(guid'@{" + CONTRACT + "?['id']}')")
    value = value.replace("Title eq 'SI_PROJECTS_600000'",
                          "Title eq '@{" + CONTRACT + "?['token']}'")
    value = value.replace(
        "'" + SOURCE + "/600000%20Projects/'",
        "'" + SOURCE + "/',uriComponent(" + CONTRACT + "?['root']),'/'")
    return value.replace("@parameters('')", "@parameters('$authentication')")


def project_folder(path):
    root = "toLower(" + CONTRACT + "?['root'])"
    lower = "toLower(" + path + ")"
    marker = "concat(" + root + ",'/')"
    # Use the case-insensitive marker's index against the original path so
    # project labels and URLs retain their original casing.
    start = "min(length(" + path + "),add(indexOf(" + lower + "," + marker + "),length(" + marker + ")))"
    relative = ("if(contains(" + lower + "," + marker + "),substring(concat(" + path + ",'/')" +
                "," + start + "),if(startsWith(" + path + ",'/'),substring(concat(" + path + ",'/')" +
                ",min(1,length(" + path + ")))," + path + "))")
    return "first(split(" + relative + ",'/'))"


def project_token(folder):
    token = "toUpper(first(split(trim(" + folder + "),' ')))"
    prefix = "take(" + token + ",6)"
    digits = prefix
    for digit in "0123456789":
        digits = "replace(" + digits + ",'" + digit + "','')"
    numeric = ("and(equals(length(" + prefix + "),6),equals(" + digits + ",''),"
               "isInt(" + prefix + "))")
    # The verified layouts use six digits and optional letter suffixes.
    # Reject punctuation/numeric suffixes rather than truncating an identity.
    # Keep start strictly inside the string even when the token has no suffix.
    suffix = "trim(substring(concat(" + token + ",' '),min(6,length(" + token + "))))"
    remaining = suffix
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        remaining = "replace(" + remaining + ",'" + letter + "','')"
    valid = "and(" + numeric + ",equals(" + remaining + ",''))"
    return "if(" + valid + "," + token + ",'')"


def project_url(folder):
    return ("concat('" + SOURCE + "/',uriComponent(" + CONTRACT + "?['root']),"
            "'/',uriComponent(" + folder + "))")


def actor_actions(item_id, modified, mode):
    uri = ("@concat('_api/web/lists(guid'''," + CONTRACT + "?['id'],"
           "''')/items(',string(" + item_id + "),')?$select=Id,Modified,"
           "Editor/Id,Editor/Title,Editor/EMail&$expand=Editor')")
    observed_time = "coalesce(body('Read_Source_Editor')?['Modified'],'')"
    event_time = "coalesce(" + modified + ",'')"
    safe_observed = "if(empty(" + observed_time + "),'1900-01-01T00:00:00Z'," + observed_time + ")"
    safe_event = "if(empty(" + event_time + "),'1900-01-01T00:00:00Z'," + event_time + ")"
    actions = {
        "Read_Source_Editor": sp_http(SOURCE, "GET", uri),
        "Source_Editor_Observation": compose({
            "SourceEditorName": "@coalesce(body('Read_Source_Editor')?['Editor']?['Title'],'')",
            "SourceEditorEmail": "@coalesce(body('Read_Source_Editor')?['Editor']?['EMail'],'')",
            "SourceEditorId": "@string(coalesce(body('Read_Source_Editor')?['Editor']?['Id'],''))",
            "SourceEditorModified": "@coalesce(body('Read_Source_Editor')?['Modified'],'')",
            "SourceEditorObservedAt": "@utcNow()",
            "SourceEditorBasis": (
                "@if(empty(body('Read_Source_Editor')?['Editor']),'EDITOR_UNAVAILABLE',"
                "if(or(empty(" + observed_time + "),empty(" + event_time + ")),"
                "'" + mode + "_SOURCE_TIME_UNAVAILABLE',"
                "if(equals(ticks(" + safe_observed + "),ticks(" + safe_event + ")),"
                "'" + mode + "_SOURCE_STATE_MATCH','" + mode + "_SOURCE_STATE_DIFFERS')))"),
        }, after=("Read_Source_Editor",)),
    }
    return actions


def schema_check():
    return {
        "Read_Actor_Fields": sp_http(ERP_SITE, "GET",
            f"_api/web/lists(guid'{LOG_ID}')/fields?$select=InternalName,TypeAsString,"
            "Required,ReadOnlyField&$top=200"),
        "Valid_Actor_Fields": {
            "type": "Query", "runAfter": {"Read_Actor_Fields": ["Succeeded"]},
            "inputs": {"from": "@body('Read_Actor_Fields')?['value']",
                "where": "@and(contains(createArray(" + ",".join("'" + n + "'" for n in ACTOR_FIELDS) +
                         "),item()?['InternalName']),equals(item()?['TypeAsString'],'Text'),"
                         "equals(item()?['Required'],false),equals(item()?['ReadOnlyField'],false))"},
        },
        "Validate_Actor_Fields": guard(
            "@and(equals(length(body('Valid_Actor_Fields')),6),"
            "empty(body('Read_Actor_Fields')?['odata.nextLink']),"
            "empty(body('Read_Actor_Fields')?['@odata.nextLink']))",
            "ACTOR_SCHEMA_MISSING_OR_PAGED", after=("Valid_Actor_Fields",)),
        "Read_Invoice_Link_Field": sp_http(ERP_SITE, "GET",
            f"_api/web/lists(guid'{INVOICE_ID}')/fields/getbyinternalnameortitle('SourceDocumentURL')",
            after=("Validate_Actor_Fields",)),
        "Validate_Invoice_Link_Field": guard(
            "@and(equals(body('Read_Invoice_Link_Field')?['InternalName'],'SourceDocumentURL'),"
            "equals(body('Read_Invoice_Link_Field')?['TypeAsString'],'URL'),"
            "equals(body('Read_Invoice_Link_Field')?['Required'],false),"
            "equals(body('Read_Invoice_Link_Field')?['ReadOnlyField'],false))",
            "INVOICE_LINK_SCHEMA_INCOMPATIBLE", after=("Read_Invoice_Link_Field",)),
    }


def add_form_actor(payload):
    forms = payload.get("formValues")
    if not isinstance(forms, list):
        raise ValueError("Expected validated SharePoint form payload")
    forms.extend({"FieldName": name,
                  "FieldValue": "@string(coalesce(outputs('Source_Editor_Observation')?['" +
                                name + "'],'" + ("EDITOR_UNAVAILABLE" if name == "SourceEditorBasis"
                                               else "") + "'))"}
                 for name in ACTOR_FIELDS)


def normalize_pr_identity(actions, live):
    if live:
        for name in ("Requisition_Number_Raw_From_File", "Transaction_PR_Candidate"):
            value = actions[name]["inputs"]
            actions[name]["inputs"] = "@toUpper(" + value[1:] + ")"
        key = "Requisition_Number_Candidate"
        actions[key]["inputs"] = actions[key]["inputs"].replace(
            "concat(outputs('Requisition_Number_Raw_From_File'),",
            "concat(toLower(outputs('Requisition_Number_Raw_From_File')),")
    else:
        for action, key in (("Select_Discovery_Derived_Context", "requisitionNumberRawFromFile"),
                            ("Select_Discovery_Classification", "transactionPRCandidate")):
            select = actions[action]["inputs"]["select"]
            select[key] = "@toUpper(" + select[key][1:] + ")"
        select = actions["Select_Discovery_Records"]["inputs"]["select"]
        select["requisitionNumberCandidate"] = select["requisitionNumberCandidate"].replace(
            "concat(item()?['requisitionNumberRawFromFile'],' &')",
            "concat(toLower(item()?['requisitionNumberRawFromFile']),' &')").replace(
            "concat(item()?['requisitionNumberRawFromFile'],' and ')",
            "concat(toLower(item()?['requisitionNumberRawFromFile']),' and ')")


def invoice_actions(values):
    base = f"_api/web/lists(guid'{INVOICE_ID}')/items"
    find_uri = ("@concat('" + base.replace("'", "''") +
                "?$select=Id,Title,ExternalKey,SourceSystem&$filter=Title eq ''',"
                + values["key"] + ",'''&$top=2')")
    payload = {
        "Title": "@" + values["key"], "ExternalKey": "@" + values["key"],
        "SourceRowKey": "@" + values["key"], "SourceSystem": "Systems Integration Projects",
        "ProjectNumber": "@" + values["project"], "SourceUniqueId": "@" + values["guid"],
        "SourceVersion": "@" + values["version"], "SourcePath": "@" + values["path"],
        "SourceModified": "@" + values["modified"], "LastIngestedAt": "@utcNow()",
        "LastWrittenRun": "@workflow()?['run']?['name']", "IsActive": True,
        "RecordStatus": "DOCUMENT_ONLY", "ValidationState": "UNVERIFIED",
        "SourceDocumentURL": {"Url": "@" + values["url"], "Description": "Source invoice document"},
    }
    create = sp_http(ERP_SITE, "POST", base, body=payload)
    create["inputs"]["retryPolicy"] = {"type": "none"}
    resolved = sp_http(ERP_SITE, "GET", find_uri, after=("Create_Missing_Invoice",))
    resolved["runAfter"] = {"Create_Missing_Invoice": ["Succeeded", "Failed", "TimedOut"]}
    return {
        "Find_Invoice_Registration": sp_http(ERP_SITE, "GET", find_uri),
        "Validate_Invoice_Registration_Count": guard(
            "@lessOrEquals(length(body('Find_Invoice_Registration')?['value']),1)",
            "DUPLICATE_INVOICE_REGISTRATION", after=("Find_Invoice_Registration",)),
        "Create_Missing_Invoice": condition(
            "@empty(body('Find_Invoice_Registration')?['value'])",
            {"Create_Invoice_Registration": create}, after=("Validate_Invoice_Registration_Count",)),
        "Read_Resolved_Invoice": resolved,
        "Validate_Resolved_Invoice_Count": guard(
            "@equals(length(body('Read_Resolved_Invoice')?['value']),1)",
            "INVOICE_REGISTRATION_NOT_RESOLVED", after=("Read_Resolved_Invoice",)),
        "Validate_Resolved_Invoice_Identity": guard(
            "@and(equals(first(body('Read_Resolved_Invoice')?['value'])?['Title']," + values["key"] +
            "),equals(first(body('Read_Resolved_Invoice')?['value'])?['ExternalKey']," + values["key"] +
            "),equals(first(body('Read_Resolved_Invoice')?['value'])?['SourceSystem'],"
            "'Systems Integration Projects'))", "INVOICE_REGISTRATION_IDENTITY_COLLISION",
            after=("Validate_Resolved_Invoice_Count",)),
        "Invoice_Registration_Result": compose({
            "key": "@" + values["key"], "status": "DOCUMENT_REGISTERED_UNVERIFIED",
            "created": "@equals(actions('Create_Invoice_Registration')?['status'],'Succeeded')",
            "financialDataExtracted": False,
        }, after=("Validate_Resolved_Invoice_Identity",)),
    }


def live_definition(original, entry):
    definition = bind(copy.deepcopy(original))
    definition["contentVersion"] = VERSION + ".0"
    triggers = list(definition["triggers"].values())
    if len(triggers) != 1 or triggers[0]["inputs"]["host"]["operationId"] != "GetOnUpdatedFileItems":
        raise ValueError("Expected one saved SharePoint file-change trigger")
    triggers[0]["inputs"]["parameters"]["table"] = entry["id"]
    # Source_Contract is not available in a trigger; trigger binding is literal.
    root = definition["actions"]
    root["Source_Contract"] = compose(entry)
    root.update(schema_check())
    root["Read_Actor_Fields"]["runAfter"] = {"Source_Contract": ["Succeeded"]}
    scope = root["TRY_Intake_Orchestration"]
    scope["runAfter"]["Validate_Invoice_Link_Field"] = ["Succeeded"]
    actions = dict(walk(root))
    normalize_pr_identity(actions, live=True)
    actions["Project_Folder_Candidate"]["inputs"] = "@" + project_folder("outputs('Source_Path')")
    actions["Project_Folder_Source_Name"]["inputs"] = "@outputs('Project_Folder_Candidate')"
    actions["Project_Number_From_Folder"]["inputs"] = "@" + project_token(
        "outputs('Project_Folder_Source_Name')")
    actions["Project_Number_From_File"]["inputs"] = "@" + project_token(
        "replace(replace(first(split(outputs('Source_File_Name'),'.')),'_',' '),'-',' ')")
    actions["Derived_Project_Number"]["inputs"] = (
        "@if(not(empty(outputs('Project_Number_From_Folder'))),"
        "outputs('Project_Number_From_Folder'),outputs('Project_Number_From_File'))")
    actions["Source_Project_URL"]["inputs"] = (
        "@if(empty(outputs('Project_Folder_Source_Name')),''," +
        project_url("outputs('Project_Folder_Source_Name')") + ")")
    trial = scope["actions"]
    add_form_actor(actions["Build_Create_ERP_Intake_Event_Body"]["inputs"])
    eligible = actions["PROCESS_Eligible_Source"]["actions"]
    context_names = list(eligible)[:list(eligible).index("Maintenance_Routing_Decision")]
    context = {name: eligible.pop(name) for name in context_names}
    trial["Resolve_Source_Context"] = condition(
        "@equals(variables('Continue Processing'),true)", context,
        after=("Identity_Validation_Gate",))
    trial["Observe_Source_Editor"] = condition(
        "@equals(variables('Continue Processing'),true)",
        actor_actions("outputs('Source_Item_ID')", "outputs('Source_Modified')", "LIVE"),
        after=("Resolve_Source_Context",))
    trial["Persistent_Replay_Gate"]["runAfter"] = {"Observe_Source_Editor": ["Succeeded"]}
    # Context has moved out of this branch; runAfter can only name siblings.
    eligible["Maintenance_Routing_Decision"]["runAfter"] = {}
    trial["Ensure_Invoice_Register"] = condition(
        "@and(equals(variables('Document Family'),'INVOICE'),"
        "not(empty(variables('Project Number Candidate'))),not(empty(outputs('Source_Link'))))",
        invoice_actions({
            "key": "outputs('Source_Record_Key')", "project": "variables('Project Number Candidate')",
            "guid": "outputs('Source_File_GUID')", "version": "outputs('Source_Version')",
            "path": "outputs('Source_Path')", "modified": "outputs('Source_Modified')",
            "url": "outputs('Source_Link')",
        }), after=("Replay_Protection_State",))
    trial["PROCESS_Eligible_Source"]["runAfter"] = {"Ensure_Invoice_Register": ["Succeeded"]}
    return definition


def recon_definition(original):
    definition = bind(copy.deepcopy(original))
    definition["contentVersion"] = VERSION + ".0"
    root = definition["actions"]
    # Manual-first, one explicitly selected library per bounded run. Retain each
    # library's durable cursor rather than enabling 13 independent recurrences.
    definition["triggers"] = manual({}, {"library": {
        "type": "string", "title": "Source library", "enum": [e["root"] for e in specs()],
        "default": "600000 Projects",
    }})["triggers"]
    root["Source_Libraries"] = compose(specs())
    root["Select_Source_Contract"] = {
        "type": "Query", "runAfter": {"Source_Libraries": ["Succeeded"]},
        "inputs": {"from": "@outputs('Source_Libraries')",
            "where": "@equals(item()?['root'],coalesce(triggerBody()?['library'],'600000 Projects'))"},
    }
    root["Validate_Source_Selection"] = guard(
        "@equals(length(body('Select_Source_Contract')),1)", "INVALID_SOURCE_SELECTION",
        after=("Select_Source_Contract",))
    root["Source_Contract"] = compose("@first(body('Select_Source_Contract'))",
                                     after=("Validate_Source_Selection",))
    root.update(schema_check())
    root["Read_Actor_Fields"]["runAfter"] = {"Source_Contract": ["Succeeded"]}
    for name in ("Preflight_Control_Title", "Preflight_Control_LastItemID", "Preflight_Control_RunOwner"):
        root[name]["runAfter"] = {"Validate_Invoice_Link_Field": ["Succeeded"]}
    actions = dict(walk(root))
    normalize_pr_identity(actions, live=False)
    if "ticks(outputs('Backfill_Existing_Lock_At'))" in str(
            actions["Validate_Checkpoint_Format"]["expression"]):
        raise ValueError("Regenerate reconciliation from R16: age-based lock takeover is unsafe")
    if "Pilot_Source_Document_URL" not in actions:
        raise ValueError("Regenerate reconciliation: missing validated file-link resolution")
    actions["Select_Discovery_Project_Context"]["inputs"]["select"][
        "projectFolderCandidate"] = "@" + project_folder("item()?['sourcePath']")
    actions["Select_Discovery_Project_Context"]["inputs"]["select"][
        "projectFolderSourceName"] = "@" + project_folder("item()?['sourcePath']")
    actions["Select_Discovery_Project_Identity"]["inputs"]["select"][
        "projectNumberFromFolder"] = "@" + project_token("item()?['projectFolderSourceName']")
    actions["Select_Discovery_Project_Identity"]["inputs"]["select"][
        "projectNumberFromFile"] = "@" + project_token(
            "replace(replace(first(split(item()?['fileName'],'.')),'_',' '),'-',' ')")
    actions["Select_Discovery_Derived_Context"]["inputs"]["select"]["derivedProjectNumber"] = (
        "@if(not(empty(item()?['projectNumberFromFolder'])),item()?['projectNumberFromFolder'],"
        "item()?['projectNumberFromFile'])")
    # The original GetFileItems ID predicate combines a non-indexed FSObjType
    # filter. Page on indexed ID only, then let the existing noise filter remove folders.
    read = actions["Get_SI_Projects_Files"]["inputs"]["parameters"]
    read["$filter"] = read["$filter"].replace(" and FSObjType eq 0", "")
    forms = actions["Build_Create_Pilot_Intake_Event_Body"]["inputs"]
    add_form_actor(forms)
    loop = actions["For_each_Repair_Pilot_Record"]["actions"]
    gate = loop["Gate_Pilot_Record_On_Intake_Event"]["actions"]
    link_names = ("Pilot_Source_GUID_Candidate", "Resolve_Pilot_Source_File_Identity",
                                   "Pilot_Source_File_GUID", "Pilot_Source_Document_URL")
    for name in link_names:
        loop[name] = gate.pop(name)
    loop["Pilot_Source_GUID_Candidate"]["runAfter"] = {"Check_Backfill_Run_Deadline": ["Succeeded"]}
    gate["Find_Pilot_Project"]["runAfter"] = {}
    loop["Ensure_Invoice_Register"] = condition(
        "@equals(items('For_each_Repair_Pilot_Record')?['documentFamily'],'INVOICE')",
        invoice_actions({**{key: "items('For_each_Repair_Pilot_Record')?['" + name + "']"
                                             for key, name in {
                                              "key": "sourceRecordKey", "project": "projectNumber",
                                              "guid": "sourceUniqueId", "version": "sourceVersion",
                                              "path": "sourcePath", "modified": "sourceModified",
                                             }.items()}, "url": "outputs('Pilot_Source_Document_URL')",
                         "guid": "outputs('Pilot_Source_File_GUID')"}),
        after=("Pilot_Source_Document_URL",))
    loop["Count_Pilot_Record_Processed"]["runAfter"] = {"Ensure_Invoice_Register": ["Succeeded"]}
    first_names = [n for n, a in gate.items() if not a.get("runAfter")]
    gate["Observe_Source_Editor"] = {
        "type": "Scope", "runAfter": {},
        "actions": actor_actions(
            "items('For_each_Repair_Pilot_Record')?['sourceItemId']",
            "items('For_each_Repair_Pilot_Record')?['sourceModified']", "RECONCILIATION"),
    }
    for name in first_names:
        gate[name]["runAfter"] = {"Observe_Source_Editor": ["Succeeded"]}
    return definition


def setup_definition():
    base = f"_api/web/lists(guid'{LOG_ID}')"
    fields = []
    for name, label in zip(ACTOR_FIELDS, (
        "Source editor", "Source editor email", "Source editor ID",
        "Source editor modified (UTC)", "Source editor evidence", "Source editor observed (UTC)",
    )):
        spec = field(name, label, "text")
        if name not in ("SourceEditorName", "SourceEditorBasis"):
            spec["body"]["parameters"]["Options"] = 8
        fields.append(spec)
    actions = {
        "Read_Log_Fields": sp_http(ERP_SITE, "GET", base + "/fields?$select=InternalName,"
                                  "TypeAsString,Required,ReadOnlyField&$top=200"),
        "Validate_Log_Field_Page": guard(
            "@and(empty(body('Read_Log_Fields')?['odata.nextLink']),"
            "empty(body('Read_Log_Fields')?['@odata.nextLink']))", "SETUP_FIELD_PAGE_INCOMPLETE",
            after=("Read_Log_Fields",)),
        "Ensure_Actor_Fields": foreach(fields, {
            "Find_Actor_Field": {"type": "Query", "runAfter": {}, "inputs": {
                "from": "@body('Read_Log_Fields')?['value']",
                "where": "@equals(item()?['InternalName'],items('Ensure_Actor_Fields')?['name'])"}},
            "Create_Actor_Field_If_Missing": condition(
                "@empty(body('Find_Actor_Field'))", {
                    "Create_Actor_Field": sp_http(ERP_SITE, "POST", base + "/fields/CreateFieldAsXml",
                        body="@string(items('Ensure_Actor_Fields')?['body'])"),
                }, after=("Find_Actor_Field",)),
            "Read_Actor_Field": sp_http(ERP_SITE, "GET",
                base + "/fields/getbyinternalnameortitle('@{items('Ensure_Actor_Fields')?['name']}')",
                after=("Create_Actor_Field_If_Missing",)),
            "Validate_Actor_Field": guard(
                "@and(equals(body('Read_Actor_Field')?['InternalName'],"
                "items('Ensure_Actor_Fields')?['name']),"
                "equals(body('Read_Actor_Field')?['TypeAsString'],'Text'),"
                "equals(body('Read_Actor_Field')?['ReadOnlyField'],false),"
                "equals(body('Read_Actor_Field')?['Required'],false))",
                "ACTOR_FIELD_INCOMPATIBLE", after=("Read_Actor_Field",)),
        }, after=("Validate_Log_Field_Page",)),
    }
    control = f"_api/web/lists(guid'{CONTROL_ID}')"
    actions["Ensure_Library_Cursors"] = foreach(specs(), {
        "Find_Library_Cursor": sp_http(ERP_SITE, "GET",
            control + "/items?$select=Id,Title&$filter=Title eq "
            "'@{items('Ensure_Library_Cursors')?['token']}'&$top=2"),
        "Check_Cursor_Count": guard("@lessOrEquals(length(body('Find_Library_Cursor')?['value']),1)",
            "DUPLICATE_LIBRARY_CURSOR", after=("Find_Library_Cursor",)),
        "Create_Missing_Cursor": condition("@empty(body('Find_Library_Cursor')?['value'])", {
            "Create_Library_Cursor": sp_http(ERP_SITE, "POST", control + "/items", body={
                "Title": "@items('Ensure_Library_Cursors')?['token']", "LastItemID": 0, "RunOwner": "",
            }),
        }, after=("Check_Cursor_Count",)),
    }, after=("Ensure_Actor_Fields",))
    actions["Find_Invoice_Link_Field"] = sp_http(ERP_SITE, "GET",
        f"_api/web/lists(guid'{INVOICE_ID}')/fields?$select=InternalName&"
        "$filter=InternalName eq 'SourceDocumentURL'&$top=2", after=("Ensure_Library_Cursors",))
    actions["Ensure_Invoice_Link_Field"] = condition(
        "@empty(body('Find_Invoice_Link_Field')?['value'])", {
            "Create_Invoice_Link_Field": sp_http(ERP_SITE, "POST",
                f"_api/web/lists(guid'{INVOICE_ID}')/fields/CreateFieldAsXml", body={
                    "parameters": {"SchemaXml": '<Field Type="URL" Name="SourceDocumentURL" '
                        'StaticName="SourceDocumentURL" DisplayName="Source document" Format="Hyperlink" />',
                        "Options": 24},
                }),
        }, after=("Find_Invoice_Link_Field",))
    checks = schema_check()
    checks["Read_Actor_Fields"]["runAfter"] = {"Ensure_Invoice_Link_Field": ["Succeeded"]}
    actions.update(checks)
    actions["Setup_Complete"] = compose({
        "version": VERSION, "outcome": "SETUP_COMPLETE",
        "note": "Only missing ERP fields/cursors created. Existing cursors, owners and events preserved.",
    }, after=("Validate_Invoice_Link_Field",))
    return manual(actions)


def reconciliation_baseline(starter):
    with tempfile.TemporaryDirectory(prefix="erp-paired-recon-") as tmp:
        directory = Path(tmp)
        copied_starter = directory / starter.name
        shutil.copy2(starter, copied_starter)
        script = directory / "Reconciliation.ps1"
        script.write_text((ROOT / "flows/Reconciliation flow").read_text(encoding="utf-8-sig"),
                          encoding="utf-8-sig")
        result = subprocess.run(
            ["pwsh", "-NoLogo", "-NoProfile", "-File", str(script)],
            cwd=directory, env={**os.environ, "FLOW2_STARTER_PACKAGE": str(copied_starter)},
            capture_output=True, text=True, timeout=120, check=False)
        if result.returncode:
            raise RuntimeError("Canonical reconciliation build failed:\n" + result.stdout + result.stderr)
        return json.loads((directory / "Flow2_RepairPilot.definition.json").read_text(encoding="utf-8-sig"))


def package(starter, output, definition, name, update=False):
    build_package(starter, output, definition, name=name,
                  description="Parallel pilot; project sources read-only. See README paired intake deployment.")
    if not update:
        return
    # For the existing 600000 flow retain the actual saved export's identity so
    # legacy import offers Update, rather than silently creating a second trigger.
    with zipfile.ZipFile(starter) as z:
        old_path = next(n for n in z.namelist() if n.endswith("/definition.json"))
        original_id = old_path.split("/")[-2]
        original = json.loads(z.read(old_path).decode("utf-8-sig"))
    with zipfile.ZipFile(output) as z:
        files = {n: json.loads(z.read(n)) for n in z.namelist()}
    flow_path = next(n for n in files if n.endswith("/definition.json"))
    new_id = flow_path.split("/")[-2]
    flow = files[flow_path]
    # Legacy export resource IDs identify package assets, not deployed flows.
    flow["name"] = original["name"]
    flow["id"] = original["id"]
    manifest = files["manifest.json"]
    resource = manifest["resources"].pop(new_id)
    resource["suggestedCreationType"] = "Update"
    manifest["resources"][original_id] = resource
    files["Microsoft.Flow/flows/manifest.json"]["flowAssets"]["assetPaths"] = [original_id]
    files = {n.replace("/" + new_id + "/", "/" + original_id + "/"): v for n, v in files.items()}
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in files.items():
            z.writestr(name, json.dumps(value, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live_export", type=Path)
    parser.add_argument("recon_export", type=Path, help="Reconciliation packaging/identity donor")
    parser.add_argument("--recon-starter", type=Path,
                        default=ROOT / "packages/exports/ERPReconciliationStarter_20261013183727.zip")
    args = parser.parse_args()
    with zipfile.ZipFile(args.live_export) as z:
        original = json.loads(z.read(next(n for n in z.namelist()
                                        if n.endswith("/definition.json"))))["properties"]["definition"]
    recon = reconciliation_baseline(args.recon_starter)
    if "Backfill_Work" not in recon["actions"]:
        raise ValueError("Reconciliation export must contain the current resumable R15 contract")
    outputs = []
    for entry in specs():
        output = ROOT / "packages/releases" / f"ERP_Intake_{entry['root'][:6]}_v{VERSION}.zip"
        package(args.live_export, output, live_definition(original, entry),
                f"ERP Intake - {entry['root']} v{VERSION}", update=entry["root"] == "600000 Projects")
        outputs.append(output)
    recon_output = ROOT / "packages/releases" / f"ERP_Reconciliation_v{VERSION}.zip"
    setup_output = ROOT / "packages/releases" / f"ERP_Intake_Setup_v{VERSION}.zip"
    package(args.recon_export, recon_output,
            recon_definition(recon), f"ERP Reconciliation - manual paired pilot v{VERSION}", update=True)
    package(args.live_export, setup_output,
            setup_definition(), f"ERP Intake Setup v{VERSION}")
    outputs.extend((recon_output, setup_output))
    bundle = ROOT / "packages/releases" / f"ERP_Paired_Intake_v{VERSION}.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for output in outputs:
            z.write(output, output.name)
        z.writestr("PACKAGE_INDEX.json", json.dumps({
            "version": VERSION, "tenantAccepted": False,
            "deploymentOrder": [setup_output.name, f"ERP_Intake_600000_v{VERSION}.zip", recon_output.name],
            "otherLibraries": "Optional staged rollout only; do not enable all polling triggers at once.",
            "liveExportSha256": hashlib.sha256(args.live_export.read_bytes()).hexdigest(),
            "packages": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs},
        }, indent=2))
    print("Built root packages. No tenant changes. Import/run only after focused tests and README gates.")


if __name__ == "__main__":
    main()
