param([string]$StarterPackage,[string]$OutputDirectory=$PSScriptRoot,[string]$PythonPath)
$ErrorActionPreference="Stop"
if (-not $StarterPackage) {
 Add-Type -AssemblyName System.Windows.Forms
 $picker=New-Object System.Windows.Forms.OpenFileDialog
 $picker.Filter="Power Automate ZIP (*.zip)|*.zip"
 $picker.Title="Select an existing ERP flow export as read-only packaging template"
 if ($picker.ShowDialog() -ne "OK") { throw "No starter selected." }
 $StarterPackage=$picker.FileName
}
if (-not $PythonPath) {
 $PythonPath=Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
 if (-not (Test-Path -LiteralPath $PythonPath)) { $PythonPath=(Get-Command python -ErrorAction Stop).Source }
}
$null=New-Item -ItemType Directory -Path $OutputDirectory -Force
$work=Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null=New-Item -ItemType Directory -Path $work
try {
 $code=@'
import copy, json, sys, uuid, zipfile
from pathlib import Path
SP='shared_sharepointonline'
NAME='ERP Site Inventory'
VERSION='1.0.2'
def build_package(starter, output, contract, *, name=None, description=None):
    display_name = NAME if name is None else name
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the starter export.")
    with zipfile.ZipFile(starter) as archive:
        names = [n for n in archive.namelist() if n.endswith("/definition.json")]
        if len(names) != 1:
            raise ValueError("Starter must contain one flow.")
        name = names[0]
        original_id = name.split("/")[-2]
        old = json.loads(archive.read(name).decode("utf-8-sig"))
        api = json.loads(archive.read(name.replace("definition.json", "apisMap.json")))
        connections = json.loads(archive.read(name.replace("definition.json", "connectionsMap.json")))
        manifest = json.loads(archive.read("manifest.json"))
        identity = str(uuid.uuid4())
        dependencies = [api[SP], connections[SP]]
        resource = copy.deepcopy(manifest["resources"][original_id])
        resource.update(suggestedCreationType="New", dependsOn=dependencies)
        resource["details"]["displayName"] = display_name
        manifest["resources"] = {identity: resource, **{
            key: manifest["resources"][key] for key in dependencies}}
        manifest["details"].update(
            displayName=display_name, description=description if description is not None else
            "Manual ERP-only inventory; sensitive business record export.")
        old["name"] = identity
        old["id"] = f"/providers/Microsoft.Flow/flows/{identity}"
        old["properties"]["displayName"] = display_name
        old["properties"]["definition"] = contract
        old["properties"]["connectionReferences"] = {
            SP: copy.deepcopy(old["properties"]["connectionReferences"][SP])}
        old["properties"]["connectionReferences"][SP]["source"] = "Embedded"
        files = {
            "manifest.json": manifest,
            "Microsoft.Flow/flows/manifest.json": {
                "packageSchemaVersion": "1.0", "flowAssets": {"assetPaths": [identity]}},
            f"Microsoft.Flow/flows/{identity}/definition.json": old,
            f"Microsoft.Flow/flows/{identity}/apisMap.json": {SP: api[SP]},
            f"Microsoft.Flow/flows/{identity}/connectionsMap.json": {SP: connections[SP]},
        }
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
            for path, value in files.items():
                out.writestr(path, json.dumps(value, indent=2))

inventory_package = build_package
def package(starter, output, name, contract):
    # Reuse the tested single-connection packaging implementation.
    inventory_package(starter, output, contract)
    with zipfile.ZipFile(output) as archive:
        files = {n: json.loads(archive.read(n)) for n in archive.namelist()}
    manifest = files["manifest.json"]
    manifest["details"].update(displayName=name, description="Houston ERP Portal " + VERSION)
    for resource in manifest["resources"].values():
        if resource.get("hierarchy") == "Root":
            resource["details"]["displayName"] = name
    definition_name = next(n for n in files if n.endswith("/definition.json"))
    files[definition_name]["properties"]["displayName"] = name
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, json.dumps(data, indent=2))

contracts=json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig'))
for kind, contract in contracts.items():
    package(sys.argv[1], Path(sys.argv[2])/('ERP_Portal_'+kind+'_v'+VERSION+'.zip'), 'ERP Portal '+kind, contract)
'@
 $contracts=@'
{
  "Deploy": {
    "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
    "contentVersion": "1.0.0.0",
    "parameters": {
      "$authentication": {
        "defaultValue": {},
        "type": "SecureObject"
      },
      "$connections": {
        "defaultValue": {},
        "type": "Object"
      }
    },
    "triggers": {
      "manual": {
        "type": "Request",
        "kind": "Button",
        "inputs": {
          "schema": {
            "type": "object",
            "properties": {},
            "required": []
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "runs": 1
          }
        }
      }
    },
    "actions": {
      "Contract": {
        "runAfter": {},
        "type": "Compose",
        "inputs": [
          {
            "title": "ERP Portal Control",
            "fields": [
              {
                "name": "SnapshotKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SnapshotKey\" StaticName=\"SnapshotKey\" DisplayName=\"SnapshotKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PreviousSnapshot",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PreviousSnapshot\" StaticName=\"PreviousSnapshot\" DisplayName=\"PreviousSnapshot\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AsOf",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"AsOf\" StaticName=\"AsOf\" DisplayName=\"AsOf\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "PortalVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PortalVersion\" StaticName=\"PortalVersion\" DisplayName=\"PortalVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "WelcomePageBefore",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"WelcomePageBefore\" StaticName=\"WelcomePageBefore\" DisplayName=\"WelcomePageBefore\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RunOwner",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RunOwner\" StaticName=\"RunOwner\" DisplayName=\"RunOwner\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "StartedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"StartedAt\" StaticName=\"StartedAt\" DisplayName=\"StartedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Portal Metrics",
            "fields": [
              {
                "name": "SnapshotKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SnapshotKey\" StaticName=\"SnapshotKey\" DisplayName=\"SnapshotKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "MetricGroup",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"MetricGroup\" StaticName=\"MetricGroup\" DisplayName=\"MetricGroup\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "MetricLabel",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"MetricLabel\" StaticName=\"MetricLabel\" DisplayName=\"MetricLabel\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "MetricValue",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"MetricValue\" StaticName=\"MetricValue\" DisplayName=\"MetricValue\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "DisplayValue",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DisplayValue\" StaticName=\"DisplayValue\" DisplayName=\"DisplayValue\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Denominator",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Denominator\" StaticName=\"Denominator\" DisplayName=\"Denominator\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Coverage",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Coverage\" StaticName=\"Coverage\" DisplayName=\"Coverage\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "Status",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Status\" StaticName=\"Status\" DisplayName=\"Status\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AsOf",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"AsOf\" StaticName=\"AsOf\" DisplayName=\"AsOf\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Portal Modules",
            "fields": [
              {
                "name": "ModuleKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ModuleKey\" StaticName=\"ModuleKey\" DisplayName=\"ModuleKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Workspace",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Workspace\" StaticName=\"Workspace\" DisplayName=\"Workspace\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ConnectionState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ConnectionState\" StaticName=\"ConnectionState\" DisplayName=\"ConnectionState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Destination",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Destination\" StaticName=\"Destination\" DisplayName=\"Destination\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DestinationUrl",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DestinationUrl\" StaticName=\"DestinationUrl\" DisplayName=\"DestinationUrl\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ContractVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ContractVersion\" StaticName=\"ContractVersion\" DisplayName=\"ContractVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ReadinessGate",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ReadinessGate\" StaticName=\"ReadinessGate\" DisplayName=\"ReadinessGate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Portal Maintenance",
            "fields": [
              {
                "name": "SnapshotKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SnapshotKey\" StaticName=\"SnapshotKey\" DisplayName=\"SnapshotKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ProposedAction",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProposedAction\" StaticName=\"ProposedAction\" DisplayName=\"ProposedAction\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Reason",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Reason\" StaticName=\"Reason\" DisplayName=\"Reason\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "Decision",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Decision\" StaticName=\"Decision\" DisplayName=\"Decision\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExecutionState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExecutionState\" StaticName=\"ExecutionState\" DisplayName=\"ExecutionState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RequestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"RequestedAt\" StaticName=\"RequestedAt\" DisplayName=\"RequestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Portal Audit",
            "fields": [
              {
                "name": "Operation",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Operation\" StaticName=\"Operation\" DisplayName=\"Operation\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RunKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RunKey\" StaticName=\"RunKey\" DisplayName=\"RunKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Outcome",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Outcome\" StaticName=\"Outcome\" DisplayName=\"Outcome\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Detail",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Detail\" StaticName=\"Detail\" DisplayName=\"Detail\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "OccurredAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"OccurredAt\" StaticName=\"OccurredAt\" DisplayName=\"OccurredAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Bids",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "BidNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"BidNumber\" StaticName=\"BidNumber\" DisplayName=\"BidNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "CustomerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"CustomerReference\" StaticName=\"CustomerReference\" DisplayName=\"CustomerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "BidType",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"BidType\" StaticName=\"BidType\" DisplayName=\"BidType\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DueAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"DueAt\" StaticName=\"DueAt\" DisplayName=\"DueAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "Amount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Amount\" StaticName=\"Amount\" DisplayName=\"Amount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Currency",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Currency\" StaticName=\"Currency\" DisplayName=\"Currency\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Invoices",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "InvoiceNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"InvoiceNumber\" StaticName=\"InvoiceNumber\" DisplayName=\"InvoiceNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PoNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoNumber\" StaticName=\"PoNumber\" DisplayName=\"PoNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PartyReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PartyReference\" StaticName=\"PartyReference\" DisplayName=\"PartyReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "InvoiceDirection",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"InvoiceDirection\" StaticName=\"InvoiceDirection\" DisplayName=\"InvoiceDirection\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "InvoiceDate",
                "kind": "date",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"InvoiceDate\" StaticName=\"InvoiceDate\" DisplayName=\"InvoiceDate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "DueDate",
                "kind": "date",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"DueDate\" StaticName=\"DueDate\" DisplayName=\"DueDate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "NetAmount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"NetAmount\" StaticName=\"NetAmount\" DisplayName=\"NetAmount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "TaxAmount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"TaxAmount\" StaticName=\"TaxAmount\" DisplayName=\"TaxAmount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "GrossAmount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"GrossAmount\" StaticName=\"GrossAmount\" DisplayName=\"GrossAmount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Currency",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Currency\" StaticName=\"Currency\" DisplayName=\"Currency\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PaymentState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PaymentState\" StaticName=\"PaymentState\" DisplayName=\"PaymentState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Work Orders",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "WorkOrderNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"WorkOrderNumber\" StaticName=\"WorkOrderNumber\" DisplayName=\"WorkOrderNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EquipmentReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"EquipmentReference\" StaticName=\"EquipmentReference\" DisplayName=\"EquipmentReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AssignedTeam",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"AssignedTeam\" StaticName=\"AssignedTeam\" DisplayName=\"AssignedTeam\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PlannedStart",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"PlannedStart\" StaticName=\"PlannedStart\" DisplayName=\"PlannedStart\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "PlannedEnd",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"PlannedEnd\" StaticName=\"PlannedEnd\" DisplayName=\"PlannedEnd\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ActualStart",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ActualStart\" StaticName=\"ActualStart\" DisplayName=\"ActualStart\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ActualEnd",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ActualEnd\" StaticName=\"ActualEnd\" DisplayName=\"ActualEnd\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ExitEvidence",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ExitEvidence\" StaticName=\"ExitEvidence\" DisplayName=\"ExitEvidence\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Shipments",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ShipmentNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ShipmentNumber\" StaticName=\"ShipmentNumber\" DisplayName=\"ShipmentNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PoNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoNumber\" StaticName=\"PoNumber\" DisplayName=\"PoNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Carrier",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Carrier\" StaticName=\"Carrier\" DisplayName=\"Carrier\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "TrackingNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TrackingNumber\" StaticName=\"TrackingNumber\" DisplayName=\"TrackingNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OriginReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OriginReference\" StaticName=\"OriginReference\" DisplayName=\"OriginReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DestinationReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DestinationReference\" StaticName=\"DestinationReference\" DisplayName=\"DestinationReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExpectedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ExpectedAt\" StaticName=\"ExpectedAt\" DisplayName=\"ExpectedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "DispatchedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"DispatchedAt\" StaticName=\"DispatchedAt\" DisplayName=\"DispatchedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "DeliveredAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"DeliveredAt\" StaticName=\"DeliveredAt\" DisplayName=\"DeliveredAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Receipts",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ReceiptNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ReceiptNumber\" StaticName=\"ReceiptNumber\" DisplayName=\"ReceiptNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PoNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoNumber\" StaticName=\"PoNumber\" DisplayName=\"PoNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PoLineKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoLineKey\" StaticName=\"PoLineKey\" DisplayName=\"PoLineKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ShipmentKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ShipmentKey\" StaticName=\"ShipmentKey\" DisplayName=\"ShipmentKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PartNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PartNumber\" StaticName=\"PartNumber\" DisplayName=\"PartNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Quantity",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Quantity\" StaticName=\"Quantity\" DisplayName=\"Quantity\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "UoM",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"UoM\" StaticName=\"UoM\" DisplayName=\"UoM\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExpectedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ExpectedAt\" StaticName=\"ExpectedAt\" DisplayName=\"ExpectedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ReceivedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ReceivedAt\" StaticName=\"ReceivedAt\" DisplayName=\"ReceivedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ConditionNotes",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ConditionNotes\" StaticName=\"ConditionNotes\" DisplayName=\"ConditionNotes\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Engineering",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DocumentNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DocumentNumber\" StaticName=\"DocumentNumber\" DisplayName=\"DocumentNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Revision",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Revision\" StaticName=\"Revision\" DisplayName=\"Revision\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Discipline",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Discipline\" StaticName=\"Discipline\" DisplayName=\"Discipline\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DocumentType",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DocumentType\" StaticName=\"DocumentType\" DisplayName=\"DocumentType\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ReviewDueAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ReviewDueAt\" StaticName=\"ReviewDueAt\" DisplayName=\"ReviewDueAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Commercial",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ReferenceNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ReferenceNumber\" StaticName=\"ReferenceNumber\" DisplayName=\"ReferenceNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordType",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordType\" StaticName=\"RecordType\" DisplayName=\"RecordType\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "CounterpartyReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"CounterpartyReference\" StaticName=\"CounterpartyReference\" DisplayName=\"CounterpartyReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EffectiveDate",
                "kind": "date",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"EffectiveDate\" StaticName=\"EffectiveDate\" DisplayName=\"EffectiveDate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "Amount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Amount\" StaticName=\"Amount\" DisplayName=\"Amount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Currency",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Currency\" StaticName=\"Currency\" DisplayName=\"Currency\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Document Register",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DocumentNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DocumentNumber\" StaticName=\"DocumentNumber\" DisplayName=\"DocumentNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Revision",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Revision\" StaticName=\"Revision\" DisplayName=\"Revision\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DocumentFamily",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DocumentFamily\" StaticName=\"DocumentFamily\" DisplayName=\"DocumentFamily\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "FunctionArea",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"FunctionArea\" StaticName=\"FunctionArea\" DisplayName=\"FunctionArea\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceDocumentKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceDocumentKey\" StaticName=\"SourceDocumentKey\" DisplayName=\"SourceDocumentKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ReviewDueAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ReviewDueAt\" StaticName=\"ReviewDueAt\" DisplayName=\"ReviewDueAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Project Tasks",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "TaskNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TaskNumber\" StaticName=\"TaskNumber\" DisplayName=\"TaskNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Stage",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Stage\" StaticName=\"Stage\" DisplayName=\"Stage\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PredecessorKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PredecessorKey\" StaticName=\"PredecessorKey\" DisplayName=\"PredecessorKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "PlannedStart",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"PlannedStart\" StaticName=\"PlannedStart\" DisplayName=\"PlannedStart\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "PlannedEnd",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"PlannedEnd\" StaticName=\"PlannedEnd\" DisplayName=\"PlannedEnd\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ActualStart",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ActualStart\" StaticName=\"ActualStart\" DisplayName=\"ActualStart\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ActualEnd",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ActualEnd\" StaticName=\"ActualEnd\" DisplayName=\"ActualEnd\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "PercentComplete",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"PercentComplete\" StaticName=\"PercentComplete\" DisplayName=\"PercentComplete\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "ExitCriteria",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ExitCriteria\" StaticName=\"ExitCriteria\" DisplayName=\"ExitCriteria\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "ExitEvidence",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ExitEvidence\" StaticName=\"ExitEvidence\" DisplayName=\"ExitEvidence\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Project Risks",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RiskNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RiskNumber\" StaticName=\"RiskNumber\" DisplayName=\"RiskNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Category",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Category\" StaticName=\"Category\" DisplayName=\"Category\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Likelihood",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Likelihood\" StaticName=\"Likelihood\" DisplayName=\"Likelihood\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Impact",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Impact\" StaticName=\"Impact\" DisplayName=\"Impact\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Mitigation",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Mitigation\" StaticName=\"Mitigation\" DisplayName=\"Mitigation\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "ReviewAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ReviewAt\" StaticName=\"ReviewAt\" DisplayName=\"ReviewAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Calendar",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EventType",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"EventType\" StaticName=\"EventType\" DisplayName=\"EventType\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "StartsAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"StartsAt\" StaticName=\"StartsAt\" DisplayName=\"StartsAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "EndsAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"EndsAt\" StaticName=\"EndsAt\" DisplayName=\"EndsAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "TimeZoneId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TimeZoneId\" StaticName=\"TimeZoneId\" DisplayName=\"TimeZoneId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LocationReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LocationReference\" StaticName=\"LocationReference\" DisplayName=\"LocationReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RelatedRecordKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RelatedRecordKey\" StaticName=\"RelatedRecordKey\" DisplayName=\"RelatedRecordKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DateConfidence",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DateConfidence\" StaticName=\"DateConfidence\" DisplayName=\"DateConfidence\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Financial Transactions",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "TransactionNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TransactionNumber\" StaticName=\"TransactionNumber\" DisplayName=\"TransactionNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "TransactionType",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TransactionType\" StaticName=\"TransactionType\" DisplayName=\"TransactionType\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AccountingDate",
                "kind": "date",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"AccountingDate\" StaticName=\"AccountingDate\" DisplayName=\"AccountingDate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "AccountCode",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"AccountCode\" StaticName=\"AccountCode\" DisplayName=\"AccountCode\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Amount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Amount\" StaticName=\"Amount\" DisplayName=\"Amount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Currency",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Currency\" StaticName=\"Currency\" DisplayName=\"Currency\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AuthorityReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"AuthorityReference\" StaticName=\"AuthorityReference\" DisplayName=\"AuthorityReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": true,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Employee Directory",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EmployeeReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"EmployeeReference\" StaticName=\"EmployeeReference\" DisplayName=\"EmployeeReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "DisplayName",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DisplayName\" StaticName=\"DisplayName\" DisplayName=\"DisplayName\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RoleTitle",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RoleTitle\" StaticName=\"RoleTitle\" DisplayName=\"RoleTitle\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Department",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Department\" StaticName=\"Department\" DisplayName=\"Department\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ManagerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ManagerReference\" StaticName=\"ManagerReference\" DisplayName=\"ManagerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": true,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Employee Expenses",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExpenseNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExpenseNumber\" StaticName=\"ExpenseNumber\" DisplayName=\"ExpenseNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EmployeeReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"EmployeeReference\" StaticName=\"EmployeeReference\" DisplayName=\"EmployeeReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExpenseDate",
                "kind": "date",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"ExpenseDate\" StaticName=\"ExpenseDate\" DisplayName=\"ExpenseDate\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "Category",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Category\" StaticName=\"Category\" DisplayName=\"Category\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Amount",
                "kind": "number4",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"Amount\" StaticName=\"Amount\" DisplayName=\"Amount\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Number"
              },
              {
                "name": "Currency",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Currency\" StaticName=\"Currency\" DisplayName=\"Currency\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": true,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Time Off",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "EmployeeReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"EmployeeReference\" StaticName=\"EmployeeReference\" DisplayName=\"EmployeeReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "StartsAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"StartsAt\" StaticName=\"StartsAt\" DisplayName=\"StartsAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "EndsAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"EndsAt\" StaticName=\"EndsAt\" DisplayName=\"EndsAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ApprovalState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ApprovalState\" StaticName=\"ApprovalState\" DisplayName=\"ApprovalState\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              }
            ],
            "private": true,
            "schemaVersion": "1.0.2"
          },
          {
            "title": "ERP Service Tickets",
            "fields": [
              {
                "name": "ProjectNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "ExternalKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExternalKey\" StaticName=\"ExternalKey\" DisplayName=\"ExternalKey\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceSystem",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceSystem\" StaticName=\"SourceSystem\" DisplayName=\"SourceSystem\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceUniqueId",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"SourceUniqueId\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceVersion",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceVersion\" StaticName=\"SourceVersion\" DisplayName=\"SourceVersion\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourceRowKey",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceRowKey\" StaticName=\"SourceRowKey\" DisplayName=\"SourceRowKey\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "SourcePath",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"SourcePath\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              },
              {
                "name": "SourceModified",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "LastIngestedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastIngestedAt\" StaticName=\"LastIngestedAt\" DisplayName=\"LastIngestedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "RowHash",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"RowHash\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "LastWrittenRun",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"LastWrittenRun\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "IsActive",
                "kind": "bool",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"IsActive\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Boolean"
              },
              {
                "name": "ValidationState",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ValidationState\" StaticName=\"ValidationState\" DisplayName=\"ValidationState\" Indexed=\"TRUE\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "RecordStatus",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RecordStatus\" StaticName=\"RecordStatus\" DisplayName=\"RecordStatus\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OwnerReference",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"OwnerReference\" StaticName=\"OwnerReference\" DisplayName=\"OwnerReference\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "TicketNumber",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"TicketNumber\" StaticName=\"TicketNumber\" DisplayName=\"TicketNumber\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Region",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Region\" StaticName=\"Region\" DisplayName=\"Region\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "Priority",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Priority\" StaticName=\"Priority\" DisplayName=\"Priority\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "AssignedTeam",
                "kind": "text",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"AssignedTeam\" StaticName=\"AssignedTeam\" DisplayName=\"AssignedTeam\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Text"
              },
              {
                "name": "OpenedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"OpenedAt\" StaticName=\"OpenedAt\" DisplayName=\"OpenedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "DueAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"DueAt\" StaticName=\"DueAt\" DisplayName=\"DueAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "ClosedAt",
                "kind": "datetime",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"ClosedAt\" StaticName=\"ClosedAt\" DisplayName=\"ClosedAt\" />",
                    "Options": 24
                  }
                },
                "expectedType": "DateTime"
              },
              {
                "name": "Resolution",
                "kind": "note",
                "body": {
                  "parameters": {
                    "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Resolution\" StaticName=\"Resolution\" DisplayName=\"Resolution\" />",
                    "Options": 24
                  }
                },
                "expectedType": "Note"
              }
            ],
            "private": false,
            "schemaVersion": "1.0.2"
          }
        ]
      },
      "Read_Welcome": {
        "runAfter": {
          "Contract": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/RootFolder?$select=WelcomePage",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Verify_Existing_Dependencies": {
        "runAfter": {
          "Read_Welcome": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": [
          {
            "title": "ERP Projects",
            "id": "6f191c2a-5eef-43cd-af0f-c099bfae468f",
            "fields": [
              {
                "name": "LastSourceSync",
                "type": "DateTime"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "ProjectStatus",
                "type": "MultiChoice"
              }
            ]
          },
          {
            "title": "ERP PO Lines",
            "id": "ee7b211a-dfc8-425f-8279-37a442d7625d",
            "fields": [
              {
                "name": "DueDate",
                "type": "DateTime"
              },
              {
                "name": "Importable",
                "type": "Boolean"
              },
              {
                "name": "IsActive",
                "type": "Boolean"
              },
              {
                "name": "LastWrittenAt",
                "type": "DateTime"
              },
              {
                "name": "LineStatus",
                "type": "Text"
              },
              {
                "name": "LineTotal",
                "type": "Number"
              },
              {
                "name": "LineType",
                "type": "Text"
              },
              {
                "name": "PartNumber",
                "type": "Text"
              },
              {
                "name": "PoNumber",
                "type": "Text"
              },
              {
                "name": "PoStatus",
                "type": "Text"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "PurchaseCurrency",
                "type": "Text"
              },
              {
                "name": "QtyOrdered",
                "type": "Number"
              },
              {
                "name": "QtyReceived",
                "type": "Number"
              },
              {
                "name": "Supplier",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP Requisitions",
            "id": "40736b0b-e410-4578-af1e-a17c9606b196",
            "fields": [
              {
                "name": "LastSourceSync",
                "type": "DateTime"
              },
              {
                "name": "Project",
                "type": "Lookup"
              },
              {
                "name": "Requester",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP Material Demand Lines",
            "id": "eb4a57d3-28d2-488c-afe1-e7e56396577b",
            "fields": [
              {
                "name": "MaterialStatus",
                "type": "Choice"
              },
              {
                "name": "Project",
                "type": "Lookup"
              },
              {
                "name": "QtyRequested",
                "type": "Number"
              }
            ]
          },
          {
            "title": "ERP Source Documents",
            "id": "bdaa726f-bbe9-4f38-afba-3adfbc8968de",
            "fields": [
              {
                "name": "DocumentFamily",
                "type": "Text"
              },
              {
                "name": "FunctionArea",
                "type": "Text"
              },
              {
                "name": "LastSourceSync",
                "type": "DateTime"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "ReviewState",
                "type": "Text"
              },
              {
                "name": "SourceDocumentURL",
                "type": "URL"
              }
            ]
          },
          {
            "title": "ERP Import Exceptions",
            "id": "753c52cb-00bd-43f6-9a41-4020d9349278",
            "fields": [
              {
                "name": "ExceptionCode",
                "type": "Text"
              },
              {
                "name": "IsOpen",
                "type": "Boolean"
              },
              {
                "name": "Message",
                "type": "Note"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "Severity",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP Import Runs",
            "id": "8e6f9e52-9953-4090-9170-9187308139f7",
            "fields": [
              {
                "name": "Created",
                "type": "DateTime"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "RunStatus",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP PDF Queue",
            "id": "1329447c-e4a5-4404-9b36-49b846b953a0",
            "fields": [
              {
                "name": "JobState",
                "type": "Text"
              },
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "ResultMessage",
                "type": "Note"
              },
              {
                "name": "SourceName",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP PDF Reviews",
            "id": "f4307127-bb96-4bd4-ab8d-267745c27f82",
            "fields": [
              {
                "name": "ProjectNumber",
                "type": "Text"
              },
              {
                "name": "ReviewState",
                "type": "Text"
              },
              {
                "name": "Route",
                "type": "Text"
              },
              {
                "name": "SourceName",
                "type": "Text"
              }
            ]
          },
          {
            "title": "ERP PDF Review Lines",
            "id": "361cc9e7-4881-4000-bfe3-1d4aaadef414",
            "fields": []
          }
        ],
        "actions": {
          "Read_Dependency": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Verify_Existing_Dependencies')?['title']}')?$select=Id",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Check_Dependency_Identity": {
            "runAfter": {
              "Read_Dependency": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@equals(body('Read_Dependency')?['Id'],items('Verify_Existing_Dependencies')?['id'])",
            "actions": {},
            "else": {
              "actions": {
                "Dependency_Identity_Changed": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Existing list identity differs from verified inventory; review migration.')"
                }
              }
            }
          },
          "Read_Dependency_Fields": {
            "runAfter": {
              "Check_Dependency_Identity": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Verify_Existing_Dependencies')?['title']}')/fields?$select=InternalName,TypeAsString&$top=500",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Check_Dependency_Page": {
            "runAfter": {
              "Read_Dependency_Fields": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@and(empty(body('Read_Dependency_Fields')?['odata.nextLink']),empty(body('Read_Dependency_Fields')?['@odata.nextLink']))",
            "actions": {},
            "else": {
              "actions": {
                "Dependency_Fields_Paged": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Existing field inventory is paged; no partial contract acceptance.')"
                }
              }
            }
          },
          "Verify_Dependency_Fields": {
            "runAfter": {
              "Check_Dependency_Page": [
                "Succeeded"
              ]
            },
            "type": "Foreach",
            "foreach": "@items('Verify_Existing_Dependencies')?['fields']",
            "actions": {
              "Matching_Dependency_Field": {
                "runAfter": {},
                "type": "Query",
                "inputs": {
                  "from": "@body('Read_Dependency_Fields')?['value']",
                  "where": "@and(equals(item()?['InternalName'],items('Verify_Dependency_Fields')?['name']),equals(item()?['TypeAsString'],items('Verify_Dependency_Fields')?['type']))"
                }
              },
              "Require_Dependency_Field": {
                "runAfter": {
                  "Matching_Dependency_Field": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@equals(length(body('Matching_Dependency_Field')),1)",
                "actions": {},
                "else": {
                  "actions": {
                    "Dependency_Type_Changed": {
                      "runAfter": {},
                      "type": "Compose",
                      "inputs": "@int('PORTAL STOP: Existing field name/type changed; original schema is not modified.')"
                    }
                  }
                }
              }
            },
            "runtimeConfiguration": {
              "concurrency": {
                "repetitions": 1
              }
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Find_Control_Bootstrap": {
        "runAfter": {
          "Verify_Existing_Dependencies": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists?$select=Id,Description&$filter=Title eq 'ERP Portal Control'",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Ensure_Lock_Store": {
        "runAfter": {
          "Find_Control_Bootstrap": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(body('Find_Control_Bootstrap')?['value'])",
        "actions": {
          "Bootstrap_Control": {
            "runAfter": {},
            "type": "Foreach",
            "foreach": [
              {
                "title": "ERP Portal Control",
                "fields": [
                  {
                    "name": "SnapshotKey",
                    "kind": "text",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SnapshotKey\" StaticName=\"SnapshotKey\" DisplayName=\"SnapshotKey\" Indexed=\"TRUE\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "Text"
                  },
                  {
                    "name": "PreviousSnapshot",
                    "kind": "text",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PreviousSnapshot\" StaticName=\"PreviousSnapshot\" DisplayName=\"PreviousSnapshot\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "Text"
                  },
                  {
                    "name": "AsOf",
                    "kind": "datetime",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"AsOf\" StaticName=\"AsOf\" DisplayName=\"AsOf\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "DateTime"
                  },
                  {
                    "name": "PortalVersion",
                    "kind": "text",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PortalVersion\" StaticName=\"PortalVersion\" DisplayName=\"PortalVersion\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "Text"
                  },
                  {
                    "name": "WelcomePageBefore",
                    "kind": "text",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"WelcomePageBefore\" StaticName=\"WelcomePageBefore\" DisplayName=\"WelcomePageBefore\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "Text"
                  },
                  {
                    "name": "RunOwner",
                    "kind": "text",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RunOwner\" StaticName=\"RunOwner\" DisplayName=\"RunOwner\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "Text"
                  },
                  {
                    "name": "StartedAt",
                    "kind": "datetime",
                    "body": {
                      "parameters": {
                        "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"StartedAt\" StaticName=\"StartedAt\" DisplayName=\"StartedAt\" />",
                        "Options": 24
                      }
                    },
                    "expectedType": "DateTime"
                  }
                ],
                "private": false,
                "schemaVersion": "1.0.2"
              }
            ],
            "actions": {
              "Bootstrap_Find_List": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/lists?$select=Id,Description&$filter=Title eq '@{items('Bootstrap_Control')?['title']}'",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Bootstrap_Create_Missing_List": {
                "runAfter": {
                  "Bootstrap_Find_List": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@empty(body('Bootstrap_Find_List')?['value'])",
                "actions": {
                  "Bootstrap_Create_List": {
                    "runAfter": {},
                    "type": "OpenApiConnection",
                    "inputs": {
                      "host": {
                        "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                        "connectionName": "shared_sharepointonline",
                        "operationId": "HttpRequest"
                      },
                      "parameters": {
                        "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                        "parameters/method": "POST",
                        "parameters/uri": "_api/web/lists",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        },
                        "parameters/body": {
                          "Title": "@items('Bootstrap_Control')?['title']",
                          "BaseTemplate": 100,
                          "Description": "NESSCO-ERP-PORTAL-1 | Destination schema 1.0.2. Not connected until integration gate is approved. No authoritative business status implied."
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  }
                },
                "else": {
                  "actions": {
                    "Bootstrap_Check_List_Ownership": {
                      "runAfter": {},
                      "type": "If",
                      "expression": "@startsWith(first(body('Bootstrap_Find_List')?['value'])?['Description'],'NESSCO-ERP-PORTAL-1')",
                      "actions": {},
                      "else": {
                        "actions": {
                          "Bootstrap_List_Name_Conflict": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('PORTAL STOP: Existing list is not owned by this portal; no schema changes applied.')"
                          }
                        }
                      }
                    }
                  }
                }
              },
              "Bootstrap_Read_Fields": {
                "runAfter": {
                  "Bootstrap_Create_Missing_List": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,ReadOnlyField&$top=500",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Bootstrap_Check_Fields_Page": {
                "runAfter": {
                  "Bootstrap_Read_Fields": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@and(empty(body('Bootstrap_Read_Fields')?['odata.nextLink']),empty(body('Bootstrap_Read_Fields')?['@odata.nextLink']))",
                "actions": {},
                "else": {
                  "actions": {
                    "Bootstrap_Fields_Truncated": {
                      "runAfter": {},
                      "type": "Compose",
                      "inputs": "@int('PORTAL STOP: Field metadata is paged; no partial schema acceptance.')"
                    }
                  }
                }
              },
              "Bootstrap_Ensure_Fields": {
                "runAfter": {
                  "Bootstrap_Check_Fields_Page": [
                    "Succeeded"
                  ]
                },
                "type": "Foreach",
                "foreach": "@items('Bootstrap_Control')?['fields']",
                "actions": {
                  "Bootstrap_Find_Field": {
                    "runAfter": {},
                    "type": "Query",
                    "inputs": {
                      "from": "@body('Bootstrap_Read_Fields')?['value']",
                      "where": "@equals(item()?['InternalName'],items('Bootstrap_Ensure_Fields')?['name'])"
                    }
                  },
                  "Bootstrap_Add_Missing_Field": {
                    "runAfter": {
                      "Bootstrap_Find_Field": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@empty(body('Bootstrap_Find_Field'))",
                    "actions": {
                      "Bootstrap_Create_Field": {
                        "runAfter": {},
                        "type": "OpenApiConnection",
                        "inputs": {
                          "host": {
                            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                            "connectionName": "shared_sharepointonline",
                            "operationId": "HttpRequest"
                          },
                          "parameters": {
                            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                            "parameters/method": "POST",
                            "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')/fields/CreateFieldAsXml",
                            "parameters/headers": {
                              "Accept": "application/json;odata=nometadata",
                              "Content-Type": "application/json;odata=nometadata"
                            },
                            "parameters/body": "@items('Bootstrap_Ensure_Fields')?['body']"
                          },
                          "authentication": "@parameters('$authentication')"
                        }
                      }
                    },
                    "else": {
                      "actions": {
                        "Bootstrap_Check_Field_Type": {
                          "runAfter": {},
                          "type": "If",
                          "expression": "@and(equals(first(body('Bootstrap_Find_Field'))?['TypeAsString'],items('Bootstrap_Ensure_Fields')?['expectedType']),equals(first(body('Bootstrap_Find_Field'))?['ReadOnlyField'],false))",
                          "actions": {},
                          "else": {
                            "actions": {
                              "Bootstrap_Field_Contract_Error": {
                                "runAfter": {},
                                "type": "Compose",
                                "inputs": "@int('PORTAL STOP: Portal field type/writability mismatch; migration required.')"
                              }
                            }
                          }
                        }
                      }
                    }
                  }
                },
                "runtimeConfiguration": {
                  "concurrency": {
                    "repetitions": 1
                  }
                }
              },
              "Bootstrap_Read_Final_Fields": {
                "runAfter": {
                  "Bootstrap_Ensure_Fields": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,ReadOnlyField&$top=500",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Bootstrap_Verify_Field_Contracts": {
                "runAfter": {
                  "Bootstrap_Read_Final_Fields": [
                    "Succeeded"
                  ]
                },
                "type": "Foreach",
                "foreach": "@items('Bootstrap_Control')?['fields']",
                "actions": {
                  "Bootstrap_Verified_Field": {
                    "runAfter": {},
                    "type": "Query",
                    "inputs": {
                      "from": "@body('Bootstrap_Read_Final_Fields')?['value']",
                      "where": "@and(equals(item()?['InternalName'],items('Bootstrap_Verify_Field_Contracts')?['name']),equals(item()?['TypeAsString'],items('Bootstrap_Verify_Field_Contracts')?['expectedType']),equals(item()?['ReadOnlyField'],false),equals(item()?['Required'],false))"
                    }
                  },
                  "Bootstrap_Check_Created_Field": {
                    "runAfter": {
                      "Bootstrap_Verified_Field": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@equals(length(body('Bootstrap_Verified_Field')),1)",
                    "actions": {},
                    "else": {
                      "actions": {
                        "Bootstrap_Created_Field_Error": {
                          "runAfter": {},
                          "type": "Compose",
                          "inputs": "@int('PORTAL STOP: Provisioned internal field name/type differs; schema not accepted.')"
                        }
                      }
                    }
                  }
                },
                "runtimeConfiguration": {
                  "concurrency": {
                    "repetitions": 1
                  }
                }
              },
              "Bootstrap_Set_Key_And_Versioning": {
                "runAfter": {
                  "Bootstrap_Verify_Field_Contracts": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata",
                      "IF-MATCH": "*",
                      "X-HTTP-Method": "MERGE"
                    },
                    "parameters/body": {
                      "EnableVersioning": true
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Bootstrap_Ensure_Unique_Key": {
                "runAfter": {
                  "Bootstrap_Set_Key_And_Versioning": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')/fields/getbyinternalnameortitle('Title')",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata",
                      "IF-MATCH": "*",
                      "X-HTTP-Method": "MERGE"
                    },
                    "parameters/body": {
                      "Indexed": true,
                      "EnforceUniqueValues": true,
                      "Required": true
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Bootstrap_Owners_Only_Areas": {
                "runAfter": {
                  "Bootstrap_Ensure_Unique_Key": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@equals(items('Bootstrap_Control')?['private'],true)",
                "actions": {
                  "Bootstrap_Read_Private_Inheritance": {
                    "runAfter": {},
                    "type": "OpenApiConnection",
                    "inputs": {
                      "host": {
                        "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                        "connectionName": "shared_sharepointonline",
                        "operationId": "HttpRequest"
                      },
                      "parameters": {
                        "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                        "parameters/method": "GET",
                        "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')?$select=HasUniqueRoleAssignments",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  },
                  "Bootstrap_Restrict_New_Private_List": {
                    "runAfter": {
                      "Bootstrap_Read_Private_Inheritance": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@equals(body('Bootstrap_Read_Private_Inheritance')?['HasUniqueRoleAssignments'],false)",
                    "actions": {
                      "Bootstrap_Break_Private_Inheritance": {
                        "runAfter": {},
                        "type": "OpenApiConnection",
                        "inputs": {
                          "host": {
                            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                            "connectionName": "shared_sharepointonline",
                            "operationId": "HttpRequest"
                          },
                          "parameters": {
                            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                            "parameters/method": "POST",
                            "parameters/uri": "_api/web/lists/getbytitle('@{items('Bootstrap_Control')?['title']}')/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=false)",
                            "parameters/headers": {
                              "Accept": "application/json;odata=nometadata",
                              "Content-Type": "application/json;odata=nometadata"
                            }
                          },
                          "authentication": "@parameters('$authentication')"
                        }
                      }
                    },
                    "else": {
                      "actions": {}
                    }
                  }
                },
                "else": {
                  "actions": {}
                }
              }
            },
            "runtimeConfiguration": {
              "concurrency": {
                "repetitions": 1
              }
            }
          }
        },
        "else": {
          "actions": {
            "Check_Control_Owner": {
              "runAfter": {},
              "type": "If",
              "expression": "@startsWith(first(body('Find_Control_Bootstrap')?['value'])?['Description'],'NESSCO-ERP-PORTAL-1')",
              "actions": {},
              "else": {
                "actions": {
                  "Control_Name_Conflict": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('PORTAL STOP: Portal Control name belongs to another list.')"
                  }
                }
              }
            },
            "Read_Control_Key": {
              "runAfter": {
                "Check_Control_Owner": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "HttpRequest"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                  "parameters/method": "GET",
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Require_Atomic_Key": {
              "runAfter": {
                "Read_Control_Key": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@and(equals(body('Read_Control_Key')?['Indexed'],true),equals(body('Read_Control_Key')?['EnforceUniqueValues'],true),equals(body('Read_Control_Key')?['Required'],true))",
              "actions": {},
              "else": {
                "actions": {
                  "Lock_Key_Invalid": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('PORTAL STOP: Unique indexed required Title is required before acquiring the portal lock.')"
                  }
                }
              }
            }
          }
        }
      },
      "Provision_Lists": {
        "runAfter": {
          "Acquire_Portal_Lock": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@outputs('Contract')",
        "actions": {
          "Find_List": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists?$select=Id,Description&$filter=Title eq '@{items('Provision_Lists')?['title']}'",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Create_Missing_List": {
            "runAfter": {
              "Find_List": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Find_List')?['value'])",
            "actions": {
              "Create_List": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    },
                    "parameters/body": {
                      "Title": "@items('Provision_Lists')?['title']",
                      "BaseTemplate": 100,
                      "Description": "NESSCO-ERP-PORTAL-1 | Destination schema 1.0.2. Not connected until integration gate is approved. No authoritative business status implied."
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {
                "Check_List_Ownership": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@startsWith(first(body('Find_List')?['value'])?['Description'],'NESSCO-ERP-PORTAL-1')",
                  "actions": {},
                  "else": {
                    "actions": {
                      "List_Name_Conflict": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('PORTAL STOP: Existing list is not owned by this portal; no schema changes applied.')"
                      }
                    }
                  }
                }
              }
            }
          },
          "Read_Fields": {
            "runAfter": {
              "Create_Missing_List": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,ReadOnlyField&$top=500",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Check_Fields_Page": {
            "runAfter": {
              "Read_Fields": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@and(empty(body('Read_Fields')?['odata.nextLink']),empty(body('Read_Fields')?['@odata.nextLink']))",
            "actions": {},
            "else": {
              "actions": {
                "Fields_Truncated": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Field metadata is paged; no partial schema acceptance.')"
                }
              }
            }
          },
          "Ensure_Fields": {
            "runAfter": {
              "Check_Fields_Page": [
                "Succeeded"
              ]
            },
            "type": "Foreach",
            "foreach": "@items('Provision_Lists')?['fields']",
            "actions": {
              "Find_Field": {
                "runAfter": {},
                "type": "Query",
                "inputs": {
                  "from": "@body('Read_Fields')?['value']",
                  "where": "@equals(item()?['InternalName'],items('Ensure_Fields')?['name'])"
                }
              },
              "Add_Missing_Field": {
                "runAfter": {
                  "Find_Field": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@empty(body('Find_Field'))",
                "actions": {
                  "Create_Field": {
                    "runAfter": {},
                    "type": "OpenApiConnection",
                    "inputs": {
                      "host": {
                        "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                        "connectionName": "shared_sharepointonline",
                        "operationId": "HttpRequest"
                      },
                      "parameters": {
                        "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                        "parameters/method": "POST",
                        "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')/fields/CreateFieldAsXml",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        },
                        "parameters/body": "@items('Ensure_Fields')?['body']"
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  }
                },
                "else": {
                  "actions": {
                    "Check_Field_Type": {
                      "runAfter": {},
                      "type": "If",
                      "expression": "@and(equals(first(body('Find_Field'))?['TypeAsString'],items('Ensure_Fields')?['expectedType']),equals(first(body('Find_Field'))?['ReadOnlyField'],false))",
                      "actions": {},
                      "else": {
                        "actions": {
                          "Field_Contract_Error": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('PORTAL STOP: Portal field type/writability mismatch; migration required.')"
                          }
                        }
                      }
                    }
                  }
                }
              }
            },
            "runtimeConfiguration": {
              "concurrency": {
                "repetitions": 1
              }
            }
          },
          "Read_Final_Fields": {
            "runAfter": {
              "Ensure_Fields": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,ReadOnlyField&$top=500",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Verify_Field_Contracts": {
            "runAfter": {
              "Read_Final_Fields": [
                "Succeeded"
              ]
            },
            "type": "Foreach",
            "foreach": "@items('Provision_Lists')?['fields']",
            "actions": {
              "Verified_Field": {
                "runAfter": {},
                "type": "Query",
                "inputs": {
                  "from": "@body('Read_Final_Fields')?['value']",
                  "where": "@and(equals(item()?['InternalName'],items('Verify_Field_Contracts')?['name']),equals(item()?['TypeAsString'],items('Verify_Field_Contracts')?['expectedType']),equals(item()?['ReadOnlyField'],false),equals(item()?['Required'],false))"
                }
              },
              "Check_Created_Field": {
                "runAfter": {
                  "Verified_Field": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@equals(length(body('Verified_Field')),1)",
                "actions": {},
                "else": {
                  "actions": {
                    "Created_Field_Error": {
                      "runAfter": {},
                      "type": "Compose",
                      "inputs": "@int('PORTAL STOP: Provisioned internal field name/type differs; schema not accepted.')"
                    }
                  }
                }
              }
            },
            "runtimeConfiguration": {
              "concurrency": {
                "repetitions": 1
              }
            }
          },
          "Set_Key_And_Versioning": {
            "runAfter": {
              "Verify_Field_Contracts": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata",
                  "IF-MATCH": "*",
                  "X-HTTP-Method": "MERGE"
                },
                "parameters/body": {
                  "EnableVersioning": true
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Ensure_Unique_Key": {
            "runAfter": {
              "Set_Key_And_Versioning": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')/fields/getbyinternalnameortitle('Title')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata",
                  "IF-MATCH": "*",
                  "X-HTTP-Method": "MERGE"
                },
                "parameters/body": {
                  "Indexed": true,
                  "EnforceUniqueValues": true,
                  "Required": true
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Owners_Only_Areas": {
            "runAfter": {
              "Ensure_Unique_Key": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@equals(items('Provision_Lists')?['private'],true)",
            "actions": {
              "Read_Private_Inheritance": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')?$select=HasUniqueRoleAssignments",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Restrict_New_Private_List": {
                "runAfter": {
                  "Read_Private_Inheritance": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@equals(body('Read_Private_Inheritance')?['HasUniqueRoleAssignments'],false)",
                "actions": {
                  "Break_Private_Inheritance": {
                    "runAfter": {},
                    "type": "OpenApiConnection",
                    "inputs": {
                      "host": {
                        "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                        "connectionName": "shared_sharepointonline",
                        "operationId": "HttpRequest"
                      },
                      "parameters": {
                        "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                        "parameters/method": "POST",
                        "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=false)",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  }
                },
                "else": {
                  "actions": {}
                }
              }
            },
            "else": {
              "actions": {}
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Seed_Modules": {
        "runAfter": {
          "Provision_Lists": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": [
          {
            "Title": "Projects",
            "ModuleKey": "1f94af2b-66d2-5198-8539-29961125cb2d",
            "Workspace": "Overview",
            "Destination": "ERP Projects",
            "ConnectionState": "INDEXED",
            "ReadinessGate": "Registered projects are not proof of complete operational coverage.",
            "ContractVersion": "1.0.2"
          },
          {
            "Title": "Procurement",
            "ModuleKey": "59620d32-d0c6-5610-b39e-d238bffccc97",
            "Workspace": "Procurement",
            "Destination": "ERP PO Lines",
            "ConnectionState": "TRACKER CONNECTED",
            "ReadinessGate": "Currently 625003; PDF-to-PO Lines reconciliation is not implemented.",
            "ContractVersion": "1.0.2"
          },
          {
            "Title": "Requisitions",
            "ModuleKey": "33755e69-6860-5bf2-8e1a-60a85358827d",
            "Workspace": "Requisitions",
            "Destination": "ERP Requisitions",
            "ConnectionState": "HEADERS ONLY",
            "ReadinessGate": "PR workbook line ingestion is not implemented; existing demand rows are not ingestion proof.",
            "ContractVersion": "1.0.2"
          },
          {
            "Title": "Document index",
            "ModuleKey": "65593a75-272d-5560-8fbb-e673a1fc47a2",
            "Workspace": "Document Control",
            "Destination": "ERP Source Documents",
            "ConnectionState": "INDEXED",
            "ReadinessGate": "Historical links/classification and source coverage still require repair.",
            "ContractVersion": "1.0.2"
          },
          {
            "Title": "PDF reviews",
            "ModuleKey": "fce65f9a-04bf-52ae-90f2-43e279bcd964",
            "Workspace": "Administration",
            "Destination": "ERP PDF Reviews",
            "ConnectionState": "BLOCKED",
            "ReadinessGate": "Corrupt legacy jobs require recovery; validate worker-to-Results import.",
            "ContractVersion": "1.0.2"
          },
          {
            "Title": "Bids",
            "ModuleKey": "99fff276-31e1-5ada-adf5-f38551fcce57",
            "Workspace": "Bids",
            "Destination": "ERP Bids",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Invoices",
            "ModuleKey": "4eb31e9a-cb6a-5798-bcd9-ee776459b499",
            "Workspace": "Invoices",
            "Destination": "ERP Invoices",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Work Orders",
            "ModuleKey": "780ea664-e0a3-51b9-bdff-0fa8e76ae092",
            "Workspace": "Work Orders",
            "Destination": "ERP Work Orders",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Shipments",
            "ModuleKey": "b8416f8e-d35a-5d1a-8cbb-fe4d6ec487ff",
            "Workspace": "Shipments",
            "Destination": "ERP Shipments",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Receipts",
            "ModuleKey": "cf5e02e2-77ab-5fe1-a040-5c241349289e",
            "Workspace": "Receipts",
            "Destination": "ERP Receipts",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Engineering",
            "ModuleKey": "6ed23fe4-32c5-5b8c-872a-be3e2255cd53",
            "Workspace": "Engineering",
            "Destination": "ERP Engineering",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Commercial",
            "ModuleKey": "d3b348f7-a9e7-5aa6-bf6b-061853b55a0f",
            "Workspace": "Commercial",
            "Destination": "ERP Commercial",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Document Register",
            "ModuleKey": "573c2129-54de-5aed-aaaa-69a388834262",
            "Workspace": "Document Register",
            "Destination": "ERP Document Register",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Project Tasks",
            "ModuleKey": "56bcc1e3-119c-5b94-a62b-d329b8842553",
            "Workspace": "Project Tasks",
            "Destination": "ERP Project Tasks",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Project Risks",
            "ModuleKey": "c911a46d-898e-5ced-b60c-5821827068c2",
            "Workspace": "Project Risks",
            "Destination": "ERP Project Risks",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Calendar",
            "ModuleKey": "f55ae051-aa72-5a2c-934b-c1a8c792cc0b",
            "Workspace": "Calendar",
            "Destination": "ERP Calendar",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Financial Transactions",
            "ModuleKey": "aac5cdb4-82a4-5634-83f8-4f8aaadf390d",
            "Workspace": "Financial Transactions",
            "Destination": "ERP Financial Transactions",
            "ConnectionState": "ACCESS REVIEW REQUIRED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Owners-only holding area. Approve privacy, access and authority before data entry. Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Employee Directory",
            "ModuleKey": "28467f2f-cc9d-5b5e-a2d0-e273fd5d7992",
            "Workspace": "Employee Directory",
            "Destination": "ERP Employee Directory",
            "ConnectionState": "ACCESS REVIEW REQUIRED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Owners-only holding area. Approve privacy, access and authority before data entry. Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Employee Expenses",
            "ModuleKey": "cf64e4b4-2848-545e-b63b-4923ab466154",
            "Workspace": "Employee Expenses",
            "Destination": "ERP Employee Expenses",
            "ConnectionState": "ACCESS REVIEW REQUIRED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Owners-only holding area. Approve privacy, access and authority before data entry. Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Time Off",
            "ModuleKey": "28af3818-7ced-5fc8-94a3-35f5be930f95",
            "Workspace": "Time Off",
            "Destination": "ERP Time Off",
            "ConnectionState": "ACCESS REVIEW REQUIRED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Owners-only holding area. Approve privacy, access and authority before data entry. Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          },
          {
            "Title": "Service Tickets",
            "ModuleKey": "0a8d6457-5a22-52cc-8b26-48be1d186844",
            "Workspace": "Service Tickets",
            "Destination": "ERP Service Tickets",
            "ConnectionState": "NOT CONNECTED",
            "ContractVersion": "1.0.2",
            "ReadinessGate": "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. No automatic importer or financial authority is established."
          }
        ],
        "actions": {
          "Find_Module": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Modules')/items?$select=Id&$filter=Title eq '@{items('Seed_Modules')?['Title']}'&$top=2",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Seed_Missing_Module": {
            "runAfter": {
              "Find_Module": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Find_Module')?['value'])",
            "actions": {
              "Read_Module_Destination": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Seed_Modules')?['Destination']}')/RootFolder?$select=ServerRelativeUrl",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Create_Module": {
                "runAfter": {
                  "Read_Module_Destination": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Modules')/items",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    },
                    "parameters/body": "@setProperty(items('Seed_Modules'),'DestinationUrl',concat(body('Read_Module_Destination')?['ServerRelativeUrl'],'/AllItems.aspx'))"
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {}
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Read_Portal_Lock_Key": {
        "runAfter": {
          "Ensure_Lock_Store": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Portal_Lock_Key": {
        "runAfter": {
          "Read_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(equals(body('Read_Portal_Lock_Key')?['Indexed'],true),equals(body('Read_Portal_Lock_Key')?['EnforceUniqueValues'],true),equals(body('Read_Portal_Lock_Key')?['Required'],true))",
        "actions": {},
        "else": {
          "actions": {
            "Portal_Lock_Key_Changed": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Unique indexed required Title is required for portal ownership.')"
            }
          }
        }
      },
      "Acquire_Portal_Lock": {
        "runAfter": {
          "Check_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            },
            "parameters/body": {
              "Title": "PortalRunLock",
              "RunOwner": "@workflow()?['run']?['name']",
              "StartedAt": "@utcNow()",
              "PortalVersion": "1.0.2"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Release_Portal_Lock": {
        "runAfter": {
          "Log_Deploy": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items(@{body('Acquire_Portal_Lock')?['Id']})/recycle()",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Provision_Views": {
        "runAfter": {
          "Seed_Modules": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": [
          {
            "list": "ERP Portal Metrics",
            "title": "ERP Portal - Dashboard",
            "id": "2cdff299-e4b7-5966-9f19-21e587ce41ab",
            "fields": [
              "Title",
              "SnapshotKey",
              "MetricGroup",
              "MetricLabel",
              "MetricValue",
              "DisplayValue",
              "Denominator",
              "Coverage",
              "Status",
              "AsOf"
            ],
            "query": "<Where><Eq><FieldRef Name='SnapshotKey'/><Value Type='Text'>UNPUBLISHED</Value></Eq></Where><OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": "{\"$schema\":\"https://developer.microsoft.com/json-schemas/sp/v2/tile-formatting.schema.json\",\"hideSelection\":true,\"height\":\"340\",\"width\":\"360\",\"fillHorizontally\":true,\"formatter\":{\"elmType\":\"div\",\"style\":{\"display\":\"flex\",\"flex-direction\":\"column\",\"padding\":\"16px\",\"margin\":\"6px 0\",\"border-left\":\"4px solid #f26d32\",\"background-color\":\"#f4f6fa\",\"color\":\"#10335e\",\"width\":\"94%\"},\"children\":[{\"elmType\":\"div\",\"txtContent\":\"[$MetricGroup]\",\"style\":{\"font-size\":\"12px\",\"font-weight\":\"600\"}},{\"elmType\":\"div\",\"txtContent\":\"[$MetricLabel]\",\"style\":{\"font-size\":\"16px\",\"font-weight\":\"600\"}},{\"elmType\":\"div\",\"txtContent\":\"[$DisplayValue]\",\"style\":{\"font-size\":\"28px\",\"font-weight\":\"700\"}},{\"elmType\":\"div\",\"style\":{\"height\":\"8px\",\"background-color\":\"#dce3ee\"},\"children\":[{\"elmType\":\"div\",\"style\":{\"height\":\"8px\",\"background-color\":\"#f26d32\",\"width\":\"=if([$Denominator] > 0, if([$MetricValue] >= [$Denominator], '100%', if(0 > [$MetricValue], '0%', toString(100 * [$MetricValue] / if([$Denominator] > 0, [$Denominator], 1)) + '%')), '0%')\"}}]},{\"elmType\":\"div\",\"txtContent\":\"[$Status]\",\"style\":{\"font-weight\":\"600\",\"margin-top\":\"8px\"}},{\"elmType\":\"div\",\"txtContent\":\"[$Coverage]\",\"style\":{\"font-size\":\"12px\",\"white-space\":\"normal\"}},{\"elmType\":\"div\",\"txtContent\":\"='As of ' + toLocaleString([$AsOf])\",\"style\":{\"font-size\":\"11px\",\"margin-top\":\"6px\"}}]}}"
          },
          {
            "list": "ERP Portal Modules",
            "title": "ERP Portal - Readiness",
            "id": "3147e068-f370-5e18-933a-910c495815c2",
            "fields": [
              "Title",
              "Workspace",
              "ConnectionState",
              "Destination",
              "DestinationUrl",
              "ReadinessGate"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": "{\"$schema\":\"https://developer.microsoft.com/json-schemas/sp/v2/tile-formatting.schema.json\",\"hideSelection\":true,\"height\":\"360\",\"width\":\"360\",\"fillHorizontally\":true,\"formatter\":{\"elmType\":\"div\",\"style\":{\"padding\":\"18px\",\"margin\":\"6px 0\",\"background-color\":\"#f4f6fa\",\"border-left\":\"4px solid #10335e\",\"width\":\"94%\"},\"children\":[{\"elmType\":\"div\",\"txtContent\":\"[$Title]\",\"style\":{\"font-size\":\"20px\",\"font-weight\":\"600\",\"color\":\"#10335e\"}},{\"elmType\":\"div\",\"txtContent\":\"[$ConnectionState]\",\"style\":{\"color\":\"=if([$ConnectionState] == 'BLOCKED', '#b42318', '#795300')\",\"font-weight\":\"600\",\"margin-top\":\"8px\"}},{\"elmType\":\"p\",\"txtContent\":\"[$ReadinessGate]\",\"style\":{\"white-space\":\"normal\"}},{\"elmType\":\"a\",\"txtContent\":\"Open workspace\",\"attributes\":{\"href\":\"[$DestinationUrl]\",\"target\":\"_self\"},\"style\":{\"color\":\"#10335e\"}}]}}"
          },
          {
            "list": "ERP Portal Maintenance",
            "title": "ERP Portal - Housekeeping",
            "id": "be79df16-5032-55f9-b825-5225b44feb4f",
            "fields": [
              "Title",
              "SnapshotKey",
              "ProposedAction",
              "Decision",
              "ExecutionState",
              "Reason"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Portal Audit",
            "title": "ERP Portal - Audit",
            "id": "1f682522-949a-510e-86d2-412c12e54bdf",
            "fields": [
              "Title",
              "Operation",
              "Outcome",
              "OccurredAt",
              "Detail"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Bids",
            "title": "ERP Portal - Workspace",
            "id": "5bfa7958-ce60-5f2f-b0b9-a30c9c34195d",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "BidNumber",
              "CustomerReference",
              "BidType",
              "DueAt",
              "Amount"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Invoices",
            "title": "ERP Portal - Workspace",
            "id": "38263011-67ab-51c3-855c-996c48deede9",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "InvoiceNumber",
              "PoNumber",
              "PartyReference",
              "InvoiceDirection",
              "InvoiceDate"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Work Orders",
            "title": "ERP Portal - Workspace",
            "id": "3bccd4af-175f-5467-ac98-c477ffc88908",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "WorkOrderNumber",
              "EquipmentReference",
              "AssignedTeam",
              "PlannedStart",
              "PlannedEnd"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Shipments",
            "title": "ERP Portal - Workspace",
            "id": "e6c3d3a3-01d4-5179-9ad1-09c7839a0aff",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "ShipmentNumber",
              "PoNumber",
              "Carrier",
              "TrackingNumber",
              "OriginReference"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Receipts",
            "title": "ERP Portal - Workspace",
            "id": "77c08e44-4232-53a5-b189-e6394f16feb4",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "ReceiptNumber",
              "PoNumber",
              "PoLineKey",
              "ShipmentKey",
              "PartNumber"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Engineering",
            "title": "ERP Portal - Workspace",
            "id": "91622e6d-6016-5d45-a67a-a7d0e1073803",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "DocumentNumber",
              "Revision",
              "Discipline",
              "DocumentType",
              "ReviewDueAt"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Commercial",
            "title": "ERP Portal - Workspace",
            "id": "ba1bb35e-d135-54e8-9e31-a94b410f246d",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "ReferenceNumber",
              "RecordType",
              "CounterpartyReference",
              "EffectiveDate",
              "Amount"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Document Register",
            "title": "ERP Portal - Workspace",
            "id": "70784a19-5040-5159-b143-d585ddd178c5",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "DocumentNumber",
              "Revision",
              "DocumentFamily",
              "FunctionArea",
              "SourceDocumentKey"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Project Tasks",
            "title": "ERP Portal - Workspace",
            "id": "44a1113c-c321-505c-aac7-7ab7444533c4",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "TaskNumber",
              "Stage",
              "PredecessorKey",
              "PlannedStart",
              "PlannedEnd"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Project Risks",
            "title": "ERP Portal - Workspace",
            "id": "e490cb57-a798-5379-af63-a9652e1157e8",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "RiskNumber",
              "Category",
              "Likelihood",
              "Impact",
              "Mitigation"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Calendar",
            "title": "ERP Portal - Workspace",
            "id": "08100bce-0884-5087-a6fc-ac27c0afdef0",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "EventType",
              "StartsAt",
              "EndsAt",
              "TimeZoneId",
              "LocationReference"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Financial Transactions",
            "title": "ERP Portal - Workspace",
            "id": "e2dcd3a8-9627-572d-9bd5-a1a611c1ae40",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "TransactionNumber",
              "TransactionType",
              "AccountingDate",
              "AccountCode",
              "Amount"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Employee Directory",
            "title": "ERP Portal - Workspace",
            "id": "ebd513f9-7905-5443-9190-2efc3a75cb24",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "EmployeeReference",
              "DisplayName",
              "RoleTitle",
              "Department",
              "ManagerReference"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Employee Expenses",
            "title": "ERP Portal - Workspace",
            "id": "108a8c60-0cbf-5bfb-a7b3-67a06d60d002",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "ExpenseNumber",
              "EmployeeReference",
              "ExpenseDate",
              "Category",
              "Amount"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Time Off",
            "title": "ERP Portal - Workspace",
            "id": "efe231c6-0e73-557f-af79-4771b5b94fbf",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "EmployeeReference",
              "StartsAt",
              "EndsAt",
              "ApprovalState"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Service Tickets",
            "title": "ERP Portal - Workspace",
            "id": "ba3a2f4b-4a0c-5570-8903-be543605d444",
            "fields": [
              "Title",
              "ProjectNumber",
              "RecordStatus",
              "ValidationState",
              "TicketNumber",
              "Region",
              "Priority",
              "AssignedTeam",
              "OpenedAt"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Projects",
            "title": "ERP Portal - Projects",
            "id": "c0baf91d-7634-54ad-9e1e-780c2a20e6df",
            "fields": [
              "Title",
              "ProjectNumber",
              "ProjectStatus",
              "LastSourceSync"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP PO Lines",
            "title": "ERP Portal - Procurement",
            "id": "e8d27d8a-1b41-5484-86e7-0305920a9a1a",
            "fields": [
              "Title",
              "ProjectNumber",
              "PoNumber",
              "Supplier",
              "LineStatus",
              "PurchaseCurrency",
              "LineTotal",
              "QtyOrdered",
              "QtyReceived",
              "DueDate",
              "LastWrittenAt"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP PO Lines",
            "title": "ERP Portal - Receiving",
            "id": "37168bb0-0c23-552c-9b27-401eea26d153",
            "fields": [
              "Title",
              "ProjectNumber",
              "PoNumber",
              "PartNumber",
              "QtyOrdered",
              "QtyReceived",
              "LineStatus",
              "DueDate"
            ],
            "query": "<Where><And><Eq><FieldRef Name='IsActive'/><Value Type='Boolean'>1</Value></Eq><And><Eq><FieldRef Name='Importable'/><Value Type='Boolean'>1</Value></Eq><And><Neq><FieldRef Name='PoStatus'/><Value Type='Text'>CANCELLED</Value></Neq><And><IsNotNull><FieldRef Name='PoNumber'/></IsNotNull><And><Eq><FieldRef Name='LineType'/><Value Type='Text'>MATERIAL</Value></Eq><In><FieldRef Name='LineStatus'/><Values><Value Type='Text'>OPEN</Value><Value Type='Text'>PARTIALLY_RECEIVED</Value><Value Type='Text'>BACKORDERED</Value></Values></In></And></And></And></And></And></Where><OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Requisitions",
            "title": "ERP Portal - Requisitions",
            "id": "6bde408e-0912-5e15-a014-b7e12d274795",
            "fields": [
              "Title",
              "Project",
              "Requester",
              "LastSourceSync"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Material Demand Lines",
            "title": "ERP Portal - Demand",
            "id": "d9734ae9-db9e-589b-bd00-1c1ad548613a",
            "fields": [
              "Title",
              "Project",
              "QtyRequested",
              "MaterialStatus"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Source Documents",
            "title": "ERP Portal - Documents",
            "id": "f99940a8-340c-5ad5-bdff-44614a4ef79b",
            "fields": [
              "Title",
              "ProjectNumber",
              "DocumentFamily",
              "FunctionArea",
              "ReviewState",
              "SourceDocumentURL"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Import Exceptions",
            "title": "ERP Portal - Exceptions",
            "id": "fb6b3a2c-ec3e-59e2-b4e8-cc0a1e2d549e",
            "fields": [
              "Title",
              "ProjectNumber",
              "Severity",
              "ExceptionCode",
              "Message"
            ],
            "query": "<Where><Eq><FieldRef Name='IsOpen'/><Value Type='Boolean'>1</Value></Eq></Where><OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP PDF Queue",
            "title": "ERP Portal - PDF Jobs",
            "id": "c7fe89a6-378b-50b2-81f6-7196e0d90e22",
            "fields": [
              "Title",
              "ProjectNumber",
              "SourceName",
              "JobState",
              "ResultMessage"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP PDF Reviews",
            "title": "ERP Portal - PDF Reviews",
            "id": "443ba23e-75ae-56ff-b2e4-8f9459f05f2d",
            "fields": [
              "Title",
              "ProjectNumber",
              "SourceName",
              "ReviewState",
              "Route"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          },
          {
            "list": "ERP Import Runs",
            "title": "ERP Portal - Imports",
            "id": "1328e914-90a5-59f3-9a5a-77b5b992a82a",
            "fields": [
              "Title",
              "ProjectNumber",
              "RunStatus",
              "Created"
            ],
            "query": "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": ""
          }
        ],
        "actions": {
          "Read_View_Fields": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/fields?$select=InternalName&$top=500",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "View_Field_Names": {
            "runAfter": {
              "Read_View_Fields": [
                "Succeeded"
              ]
            },
            "type": "Select",
            "inputs": {
              "from": "@body('Read_View_Fields')?['value']",
              "select": "@item()?['InternalName']"
            }
          },
          "Missing_View_Fields": {
            "runAfter": {
              "View_Field_Names": [
                "Succeeded"
              ]
            },
            "type": "Query",
            "inputs": {
              "from": "@items('Provision_Views')?['fields']",
              "where": "@not(contains(body('View_Field_Names'),item()))"
            }
          },
          "Check_View_Schema": {
            "runAfter": {
              "Missing_View_Fields": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@and(empty(body('Missing_View_Fields')),empty(body('Read_View_Fields')?['odata.nextLink']),empty(body('Read_View_Fields')?['@odata.nextLink']))",
            "actions": {},
            "else": {
              "actions": {
                "View_Schema_Error": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Missing view fields; existing destination schema is not modified.')"
                }
              }
            }
          },
          "Find_View": {
            "runAfter": {
              "Check_View_Schema": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views?$select=Id,Title&$filter=Title eq '@{items('Provision_Views')?['title']}'",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Create_Missing_View": {
            "runAfter": {
              "Find_View": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Find_View')?['value'])",
            "actions": {
              "Add_View": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views/add",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    },
                    "parameters/body": {
                      "parameters": {
                        "Title": "@items('Provision_Views')?['title']",
                        "ViewFields": "@items('Provision_Views')?['fields']",
                        "ViewTypeKind": 1,
                        "RowLimit": 100,
                        "PersonalView": false,
                        "SetAsDefaultView": false,
                        "Query": "@items('Provision_Views')?['query']"
                      }
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {}
            }
          },
          "Read_Ensured_View": {
            "runAfter": {
              "Create_Missing_View": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views?$select=Id&$filter=Title eq '@{items('Provision_Views')?['title']}'",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Format_Dashboard": {
            "runAfter": {
              "Read_Ensured_View": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@not(empty(items('Provision_Views')?['format']))",
            "actions": {
              "Apply_Dashboard_Formatting": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views(guid'@{first(body('Read_Ensured_View')?['value'])?['Id']}')",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata",
                      "IF-MATCH": "*",
                      "X-HTTP-Method": "MERGE"
                    },
                    "parameters/body": {
                      "CustomFormatter": "@items('Provision_Views')?['format']",
                      "ViewType2": "TILES"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {}
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Provision_Pages": {
        "runAfter": {
          "Provision_Views": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": [
          {
            "slug": "Overview",
            "title": "Houston ERP | Operations Overview",
            "list": "ERP Portal Metrics",
            "view": "ERP Portal - Dashboard",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;629171ba-69d5-515e-ba0d-7d95381a01f8&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Houston ERP | Operations Overview</span></h1><p>Verified operational snapshots, not financial accounts. Bars describe record counts, not production completion. Run ERP Portal Refresh to update; snapshot times remain visible.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;a1ce6a96-ea64-5a02-b969-0f01fea3f036&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;a1ce6a96-ea64-5a02-b969-0f01fea3f036&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Portal Metrics&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Portal Metrics</div></div></div></div>",
            "footer": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;68f9633c-62be-5940-8179-446fe3b19849&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 3}}\"><div data-sp-rte=\"\"><h2>Workspace directory</h2><ul><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Requisitions.aspx\">Requisitions &amp; Material Demand</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Engineering.aspx\">Engineering</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Commercial.aspx\">Commercial</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Logistics.aspx\">Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Delivery.aspx\">Project Delivery</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Calendar.aspx\">Operations Calendar</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Service.aspx\">Service &amp; Support</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Exceptions.aspx\">Data Quality</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Bids.aspx\">Bids</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Invoices.aspx\">Invoices</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Work-Orders.aspx\">Work Orders</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receipts.aspx\">Receipts</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Document-Register.aspx\">Document Register</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Project-Risks.aspx\">Project Risks</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Financial-Transactions.aspx\">Financial Transactions</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Directory.aspx\">Employee Directory</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Expenses.aspx\">Employee Expenses</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Time-Off.aspx\">Time Off</a></li></ul></div></div>"
          },
          {
            "slug": "Projects",
            "title": "Projects",
            "list": "ERP Projects",
            "view": "ERP Portal - Projects",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;8b2c0e39-9fff-5671-bd70-988bc9658c7d&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Projects</span></h1><p>Registered projects and integration coverage. Registration does not imply complete source ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;12553bb9-e362-52de-a71f-0f48feebe553&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;12553bb9-e362-52de-a71f-0f48feebe553&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Projects&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Projects</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Procurement",
            "title": "Procurement",
            "list": "ERP PO Lines",
            "view": "ERP Portal - Procurement",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;7a0c4cb4-889e-5663-ba1d-7470a0a4f27c&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Procurement</span></h1><p>Tracker procurement detail; commitments are currency-separated, not paid cost or P&amp;L. PDF-to-PO Lines reconciliation remains pending.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;eaeb9826-31d3-5bd2-9108-a1901c8356cf&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;eaeb9826-31d3-5bd2-9108-a1901c8356cf&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP PO Lines&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP PO Lines</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Receiving",
            "title": "Receiving & Logistics",
            "list": "ERP PO Lines",
            "view": "ERP Portal - Receiving",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;29a4cbc9-9407-5475-bdc5-8f1d6b7ecca7&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Receiving &amp; Logistics</span></h1><p>Outstanding tracker material lines. Receipt and shipment workspaces are prepared separately; a due date is not proof of physical receipt.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;8e426d09-b89d-54c0-b918-056d6809f3ba&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;8e426d09-b89d-54c0-b918-056d6809f3ba&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP PO Lines&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP PO Lines</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Requisitions",
            "title": "Requisitions & Material Demand",
            "list": "ERP Requisitions",
            "view": "ERP Portal - Requisitions",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;fa7fa932-5c08-5f00-bb4d-1a11a9d1669e&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Requisitions &amp; Material Demand</span></h1><p>Existing requisition headers. PR workbook line ingestion is not yet connected.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;20fca0a8-d464-5260-b32c-b8cf1b731462&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;20fca0a8-d464-5260-b32c-b8cf1b731462&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Requisitions&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Requisitions</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Engineering",
            "title": "Engineering",
            "list": "ERP Engineering",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;23d36bf3-aa0e-5203-8e61-ba4bc1eb8ea9&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Engineering</span></h1><p>Prepared destination. No engineering importer or approval authority is connected.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;2dc24e4d-e13c-5ce4-852e-647f41d01593&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;2dc24e4d-e13c-5ce4-852e-647f41d01593&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Engineering&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Engineering</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Commercial",
            "title": "Commercial",
            "list": "ERP Commercial",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;4752f935-778c-51ea-93d8-c6ce28081947&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Commercial</span></h1><p>Commercial register. Bids and invoices have separate destinations; no finance posting is enabled.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;a1ebb59d-0218-5e00-a69d-bf95a780ccc5&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;a1ebb59d-0218-5e00-a69d-bf95a780ccc5&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Commercial&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Commercial</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Documents",
            "title": "Document Control",
            "list": "ERP Source Documents",
            "view": "ERP Portal - Documents",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;402ad7b2-ede4-534d-872a-ede02ca75498&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Document Control</span></h1><p>Source document index. OTHER and historical links require review. Upstream files remain read-only.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;3088cf02-998d-5c1d-ad1d-e4d5a8d43612&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;3088cf02-998d-5c1d-ad1d-e4d5a8d43612&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Source Documents&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Source Documents</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Logistics",
            "title": "Logistics",
            "list": "ERP Shipments",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;df6705ac-8201-5067-96c0-fbbac956c5d4&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Logistics</span></h1><p>Prepared shipping workspace. Connect verified carrier and receiving evidence before relying on status.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;6c0651cb-a4e2-59b7-8668-2587d41ccc22&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;6c0651cb-a4e2-59b7-8668-2587d41ccc22&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Shipments&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Shipments</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Delivery",
            "title": "Project Delivery",
            "list": "ERP Project Tasks",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;f9ec4bb0-3f04-5ed4-9f40-bda57223e27f&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Project Delivery</span></h1><p>Planned stages: Parts Received &gt; Rack Assembly &gt; Parts Integration &gt; Commission &amp; Test &gt; FAT &gt; SAT &gt; Ship. No automatic percentages, dates or completion assumptions. Define exit criteria and evidence first.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;9c49b198-89b1-57bc-8da7-beaad2bd8ef8&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;9c49b198-89b1-57bc-8da7-beaad2bd8ef8&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Project Tasks&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Project Tasks</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Calendar",
            "title": "Operations Calendar",
            "list": "ERP Calendar",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;b97a911b-de89-5756-b669-36e40d336d2b&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Operations Calendar</span></h1><p>Project meetings, training and receiving events. Store UTC times and source time-zone ID. Expected receiving dates are not confirmed receipts; private time off stays in an owners-only area.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;1f2da511-6ec3-58ea-8c88-2f9c6610ce65&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;1f2da511-6ec3-58ea-8c88-2f9c6610ce65&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Calendar&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Calendar</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Service",
            "title": "Service & Support",
            "list": "ERP Service Tickets",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;feb0f13a-378d-5d10-8de8-8480b90e460c&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Service &amp; Support</span></h1><p>Houston, Dubai and UK/Aberdeen routing destinations. Mailbox access, routing and SLAs are not connected.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;3be7915a-52de-5c6d-8360-835ef6025f56&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;3be7915a-52de-5c6d-8360-835ef6025f56&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Service Tickets&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Service Tickets</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Readiness",
            "title": "Integration Readiness",
            "list": "ERP Portal Modules",
            "view": "ERP Portal - Readiness",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;ba8dd14c-0fb9-56fe-9d69-766c628f92bf&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Integration Readiness</span></h1><p>Live, blocked and future modules are distinct. A prepared destination does not mean source ingestion exists.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;e155872c-0e7d-5fd1-96ec-a0277ef17069&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;e155872c-0e7d-5fd1-96ec-a0277ef17069&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Portal Modules&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Portal Modules</div></div></div></div>",
            "footer": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;68f9633c-62be-5940-8179-446fe3b19849&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 3}}\"><div data-sp-rte=\"\"><h2>Workspace directory</h2><ul><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Requisitions.aspx\">Requisitions &amp; Material Demand</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Engineering.aspx\">Engineering</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Commercial.aspx\">Commercial</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Logistics.aspx\">Logistics</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Delivery.aspx\">Project Delivery</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Calendar.aspx\">Operations Calendar</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Service.aspx\">Service &amp; Support</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Exceptions.aspx\">Data Quality</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Bids.aspx\">Bids</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Invoices.aspx\">Invoices</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Work-Orders.aspx\">Work Orders</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receipts.aspx\">Receipts</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Document-Register.aspx\">Document Register</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Project-Risks.aspx\">Project Risks</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Financial-Transactions.aspx\">Financial Transactions</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Directory.aspx\">Employee Directory</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Employee-Expenses.aspx\">Employee Expenses</a></li><li><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Time-Off.aspx\">Time Off</a></li></ul></div></div>"
          },
          {
            "slug": "Health",
            "title": "Automation Health",
            "list": "ERP PDF Queue",
            "view": "ERP Portal - PDF Jobs",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;b887f9fd-f765-5560-9a03-980e933facc0&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Automation Health</span></h1><p>Inspect queued and failed PDF jobs. Successful cloud runs alone do not prove usable files or imported evidence.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;d3708a71-9436-56ed-8d3a-1cc5e6d8878e&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;d3708a71-9436-56ed-8d3a-1cc5e6d8878e&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP PDF Queue&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP PDF Queue</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Exceptions",
            "title": "Data Quality",
            "list": "ERP Import Exceptions",
            "view": "ERP Portal - Exceptions",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;cbbf153a-5703-5b25-9862-fdc5815a354d&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Data Quality</span></h1><p>Open information and warning records are not all failed imports. Retain source evidence and review decisions.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;f71b8d89-4e79-5547-aeda-8c777785a507&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;f71b8d89-4e79-5547-aeda-8c777785a507&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Import Exceptions&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Import Exceptions</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Housekeeping",
            "title": "Housekeeping Control",
            "list": "ERP Portal Maintenance",
            "view": "ERP Portal - Housekeeping",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;5ddb2d50-5f7d-5fb4-a5bd-70a2e4bd9bc6&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Housekeeping Control</span></h1><p>Maintenance can recycle only retired portal metric snapshots older than 90 days, after approval. Source documents, job folders, reports, baselines, list schemas and operational records are protected.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;b832bda8-99a6-5aeb-89b6-5793f9784787&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;b832bda8-99a6-5aeb-89b6-5793f9784787&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Portal Maintenance&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Portal Maintenance</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Bids",
            "title": "Bids",
            "list": "ERP Bids",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;08e4f4bc-3bfb-5a23-9f7e-da10d672dde9&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Bids</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;a49a8c03-dd75-52a6-92c3-c8afed193223&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;a49a8c03-dd75-52a6-92c3-c8afed193223&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Bids&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Bids</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Invoices",
            "title": "Invoices",
            "list": "ERP Invoices",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;5782b4c7-719f-5069-a083-5379ac3ab2f4&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Invoices</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;3e088ef5-4141-58b1-b999-5cd96f1054bc&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;3e088ef5-4141-58b1-b999-5cd96f1054bc&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Invoices&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Invoices</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Work-Orders",
            "title": "Work Orders",
            "list": "ERP Work Orders",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;337adbe5-db8c-51f0-a200-6b23ee9adb3b&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Work Orders</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;9b738496-549a-5cd7-a00c-4e13cdc98dec&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;9b738496-549a-5cd7-a00c-4e13cdc98dec&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Work Orders&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Work Orders</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Receipts",
            "title": "Receipts",
            "list": "ERP Receipts",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;477f7917-0f72-59ab-9f68-05d338f18257&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Receipts</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;33f37a42-b089-5994-8176-756f9490798a&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;33f37a42-b089-5994-8176-756f9490798a&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Receipts&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Receipts</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Document-Register",
            "title": "Document Register",
            "list": "ERP Document Register",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;fb34827b-0f6c-55fe-aa99-529cedbc3836&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Document Register</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;e9d50b7a-6028-5f54-b174-64e49c2610ba&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;e9d50b7a-6028-5f54-b174-64e49c2610ba&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Document Register&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Document Register</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Project-Risks",
            "title": "Project Risks",
            "list": "ERP Project Risks",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;e395e9d4-434e-5005-bc17-a52ab7abf5f4&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Project Risks</span></h1><p>Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;88bc5118-8787-5f94-87cd-016f23e15bdc&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;88bc5118-8787-5f94-87cd-016f23e15bdc&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Project Risks&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Project Risks</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Financial-Transactions",
            "title": "Financial Transactions",
            "list": "ERP Financial Transactions",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;511fe2c7-d507-5cef-b342-f71cb8fdbd18&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Financial Transactions</span></h1><p>Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;5df74a4e-3668-56ac-818e-f1ee698da43e&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;5df74a4e-3668-56ac-818e-f1ee698da43e&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Financial Transactions&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Financial Transactions</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Employee-Directory",
            "title": "Employee Directory",
            "list": "ERP Employee Directory",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;e5089bfe-6c5c-5f26-89f2-7d8670baeca6&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Employee Directory</span></h1><p>Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;36b67769-d5a9-57db-9a5f-fe5e10407a11&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;36b67769-d5a9-57db-9a5f-fe5e10407a11&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Employee Directory&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Employee Directory</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Employee-Expenses",
            "title": "Employee Expenses",
            "list": "ERP Employee Expenses",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;014557e3-c9b6-5943-ab02-f9cea805c767&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Employee Expenses</span></h1><p>Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;0843bb2b-8104-5588-bd44-d676a0b7fe1f&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;0843bb2b-8104-5588-bd44-d676a0b7fe1f&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Employee Expenses&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Employee Expenses</div></div></div></div>",
            "footer": ""
          },
          {
            "slug": "Time-Off",
            "title": "Time Off",
            "list": "ERP Time Off",
            "view": "ERP Portal - Workspace",
            "intro": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 4, &quot;id&quot;: &quot;5f85b054-28d3-54bd-9359-e309ea32f6be&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 1}}\"><div data-sp-rte=\"\"><img src=\"/sites/HoustonOperationsERP/SiteAssets/Nessco/nessco-logo.png\" alt=\"Nessco logo\" style=\"max-height:52px;max-width:240px;display:block;margin-bottom:8px;\" /><h3><span style=\"color:#f26d32\">NESSCO | HOUSTON OPERATIONS ERP</span></h3><h1><span style=\"color:#10335e\">Time Off</span></h1><p>Restricted holding area; only the deploying account initially has access. Approve privacy, access and data authority before use. Destination schema prepared; no importer is connected. Agree business identity, source mapping, lifecycle and validation before ingestion.</p><p><a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx\">Houston ERP | Operations Overview</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Projects.aspx\">Projects</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Procurement.aspx\">Procurement</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Receiving.aspx\">Receiving &amp; Logistics</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Documents.aspx\">Document Control</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Readiness.aspx\">Integration Readiness</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Health.aspx\">Automation Health</a> | <a href=\"/sites/HoustonOperationsERP/SitePages/ERP-Housekeeping.aspx\">Housekeeping Control</a></p></div></div>",
            "webpart": "<div data-sp-canvascontrol=\"\" data-sp-canvasdataversion=\"1.0\" data-sp-controldata=\"{&quot;controlType&quot;: 3, &quot;id&quot;: &quot;d10aa690-2194-5ea5-8c0f-df0ed5118ded&quot;, &quot;webPartId&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;position&quot;: {&quot;layoutIndex&quot;: 1, &quot;zoneIndex&quot;: 1, &quot;sectionIndex&quot;: 1, &quot;sectionFactor&quot;: 12, &quot;controlIndex&quot;: 2}, &quot;reservedWidth&quot;: 1188}\"><div data-sp-webpart=\"\" data-sp-webpartdataversion=\"1.0\" data-sp-webpartdata=\"{&quot;id&quot;: &quot;f92bf067-bc19-489e-a556-7fe95f508720&quot;, &quot;instanceId&quot;: &quot;d10aa690-2194-5ea5-8c0f-df0ed5118ded&quot;, &quot;title&quot;: &quot;List&quot;, &quot;description&quot;: &quot;Houston ERP workspace&quot;, &quot;dataVersion&quot;: &quot;1.0&quot;, &quot;serverProcessedContent&quot;: {&quot;htmlStrings&quot;: {}, &quot;imageSources&quot;: {}, &quot;links&quot;: {}, &quot;searchablePlainTexts&quot;: {&quot;listTitle&quot;: &quot;ERP Time Off&quot;}}, &quot;properties&quot;: {&quot;isDocumentLibrary&quot;: false, &quot;selectedListId&quot;: &quot;__PORTAL_LIST_ID__&quot;, &quot;selectedListUrl&quot;: &quot;__PORTAL_LIST_ROOT__&quot;, &quot;selectedViewId&quot;: &quot;__PORTAL_VIEW_ID__&quot;, &quot;webpartHeightKey&quot;: 4}}\"><div data-sp-componentid=\"f92bf067-bc19-489e-a556-7fe95f508720\"></div><div data-sp-htmlproperties=\"\"><div data-sp-prop-name=\"listTitle\" data-sp-searchableplaintext=\"true\">ERP Time Off</div></div></div></div>",
            "footer": ""
          }
        ],
        "actions": {
          "Find_Page_List": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists?$select=Id,RootFolder/ServerRelativeUrl&$expand=RootFolder&$filter=Title eq '@{items('Provision_Pages')?['list']}'",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Find_Page_View": {
            "runAfter": {
              "Find_Page_List": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('@{items('Provision_Pages')?['list']}')/views?$select=Id&$filter=Title eq '@{items('Provision_Pages')?['view']}'",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Check_Page_Resources": {
            "runAfter": {
              "Find_Page_View": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@and(equals(length(body('Find_Page_List')?['value']),1),equals(length(body('Find_Page_View')?['value']),1))",
            "actions": {},
            "else": {
              "actions": {
                "Page_Resources_Missing": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Expected one list and one portal view.')"
                }
              }
            }
          },
          "Find_Portal_Page": {
            "runAfter": {
              "Check_Page_Resources": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('Site Pages')/items?$select=Id,Title,Description&$filter=FileLeafRef eq 'ERP-@{items('Provision_Pages')?['slug']}.aspx'&$top=2",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Create_Missing_Page": {
            "runAfter": {
              "Find_Portal_Page": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Find_Portal_Page')?['value'])",
            "actions": {
              "Copy_Modern_Template": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/GetFileByServerRelativeUrl('/sites/HoustonOperationsERP/SitePages/CollabHome.aspx')/copyto(strnewurl='/sites/HoustonOperationsERP/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx',boverwrite=false)",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Read_New_Page": {
                "runAfter": {
                  "Copy_Modern_Template": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "GET",
                    "parameters/uri": "_api/web/GetFileByServerRelativeUrl('/sites/HoustonOperationsERP/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx')/ListItemAllFields",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Write_Page": {
                "runAfter": {
                  "Read_New_Page": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('Site Pages')/items(@{body('Read_New_Page')?['Id']})",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata",
                      "IF-MATCH": "*",
                      "X-HTTP-Method": "MERGE"
                    },
                    "parameters/body": {
                      "Title": "@items('Provision_Pages')?['title']",
                      "Description": "NESSCO-ERP-PORTAL-1 | 1.0.2",
                      "CanvasContent1": "@concat('<div>',items('Provision_Pages')?['intro'],replace(replace(replace(items('Provision_Pages')?['webpart'],'__PORTAL_LIST_ID__',first(body('Find_Page_List')?['value'])?['Id']),'__PORTAL_VIEW_ID__',first(body('Find_Page_View')?['value'])?['Id']),'__PORTAL_LIST_ROOT__',first(body('Find_Page_List')?['value'])?['RootFolder']?['ServerRelativeUrl']),items('Provision_Pages')?['footer'],'</div>')",
                      "LayoutWebpartsContent": "<div></div>"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Publish_Page": {
                "runAfter": {
                  "Write_Page": [
                    "Succeeded"
                  ]
                },
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/GetFileByServerRelativeUrl('/sites/HoustonOperationsERP/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx')/Publish(comment='ERP Portal provisioned')",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {
                "Check_Page_Ownership": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@startsWith(coalesce(first(body('Find_Portal_Page')?['value'])?['Description'],''),'NESSCO-ERP-PORTAL-1')",
                  "actions": {},
                  "else": {
                    "actions": {
                      "Page_Name_Conflict": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('PORTAL STOP: Page name is occupied by a non-portal page; not overwritten.')"
                      }
                    }
                  }
                }
              }
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Read_Navigation": {
        "runAfter": {
          "Provision_Pages": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Navigation_Page": {
        "runAfter": {
          "Read_Navigation": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(empty(body('Read_Navigation')?['odata.nextLink']),empty(body('Read_Navigation')?['@odata.nextLink']))",
        "actions": {},
        "else": {
          "actions": {
            "Navigation_Page_Error": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Navigation paging unexpected; no duplicate links added.')"
            }
          }
        }
      },
      "Portal_Link": {
        "runAfter": {
          "Check_Navigation_Page": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Read_Navigation')?['value']",
          "where": "@equals(item()?['Url'],'/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx')"
        }
      },
      "Add_Portal_Link": {
        "runAfter": {
          "Portal_Link": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(body('Portal_Link'))",
        "actions": {
          "Create_Portal_Navigation": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/Navigation/QuickLaunch",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": {
                  "Title": "Houston ERP Portal",
                  "Url": "/sites/HoustonOperationsERP/SitePages/ERP-Overview.aspx",
                  "IsExternal": false
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        },
        "else": {
          "actions": {}
        }
      },
      "Remember_Original_Home": {
        "runAfter": {
          "Add_Portal_Link": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items?$select=Id&$filter=Title eq 'OriginalHomepage'&$top=2",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Save_Original_Home": {
        "runAfter": {
          "Remember_Original_Home": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(body('Remember_Original_Home')?['value'])",
        "actions": {
          "Create_Home_Backup": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": {
                  "Title": "OriginalHomepage",
                  "WelcomePageBefore": "@body('Read_Welcome')?['WelcomePage']",
                  "PortalVersion": "1.0.2",
                  "AsOf": "@utcNow()"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        },
        "else": {
          "actions": {}
        }
      },
      "Log_Deploy": {
        "runAfter": {
          "Save_Original_Home": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Audit')/items",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            },
            "parameters/body": {
              "Title": "@concat('deploy|',workflow()?['run']?['name'])",
              "Operation": "DEPLOY",
              "RunKey": "@workflow()?['run']?['name']",
              "Outcome": "COMPLETE",
              "Detail": "Portal pages and schemas prepared; existing homepage retained. Run ERP Portal Refresh. Private destinations are caller-only until explicitly delegated.",
              "OccurredAt": "@utcNow()"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      }
    }
  },
  "Refresh": {
    "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
    "contentVersion": "1.0.0.0",
    "parameters": {
      "$authentication": {
        "defaultValue": {},
        "type": "SecureObject"
      },
      "$connections": {
        "defaultValue": {},
        "type": "Object"
      }
    },
    "triggers": {
      "manual": {
        "type": "Request",
        "kind": "Button",
        "inputs": {
          "schema": {
            "type": "object",
            "properties": {},
            "required": []
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "runs": 1
          }
        }
      }
    },
    "actions": {
      "Snapshot": {
        "runAfter": {},
        "type": "Compose",
        "inputs": "@workflow()?['run']?['name']"
      },
      "As_Of": {
        "runAfter": {
          "Snapshot": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@utcNow()"
      },
      "Initialize_Next": {
        "type": "InitializeVariable",
        "inputs": {
          "variables": [
            {
              "name": "Next",
              "type": "string",
              "value": ""
            }
          ]
        },
        "runAfter": {
          "As_Of": [
            "Succeeded"
          ]
        }
      },
      "Initialize_Data": {
        "type": "InitializeVariable",
        "inputs": {
          "variables": [
            {
              "name": "Data",
              "type": "array",
              "value": []
            }
          ]
        },
        "runAfter": {
          "Initialize_Next": [
            "Succeeded"
          ]
        }
      },
      "Initialize_Metrics": {
        "type": "InitializeVariable",
        "inputs": {
          "variables": [
            {
              "name": "Metrics",
              "type": "array",
              "value": []
            }
          ]
        },
        "runAfter": {
          "Initialize_Data": [
            "Succeeded"
          ]
        }
      },
      "Reset_Projects": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Acquire_Portal_Lock": [
            "Succeeded"
          ]
        }
      },
      "Start_Projects": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP Projects')/items?$select=Id,ProjectNumber,LastSourceSync&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Projects": [
            "Succeeded"
          ]
        }
      },
      "Read_Projects": {
        "type": "Until",
        "runAfter": {
          "Start_Projects": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Projects_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Projects_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Projects": {
            "runAfter": {
              "Check_Projects_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Projects": {
            "runAfter": {
              "Page_Projects": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Projects')?['value'])"
          },
          "Append_Projects": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Projects')"
            },
            "runAfter": {
              "Combine_Projects": [
                "Succeeded"
              ]
            }
          },
          "Next_Projects": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Projects')?['odata.nextLink'],body('Page_Projects')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Projects": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Projects": {
        "runAfter": {
          "Read_Projects": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Projects_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Projects_Rows": {
        "runAfter": {
          "Complete_Projects": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_PO": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Projects_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_PO": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP PO Lines')/items?$select=Id,ProjectNumber,PoNumber,IsActive,Importable,LineStatus,PoStatus,LineType,PurchaseCurrency,LineTotal,QtyOrdered,QtyReceived,DueDate,LastWrittenAt&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_PO": [
            "Succeeded"
          ]
        }
      },
      "Read_PO": {
        "type": "Until",
        "runAfter": {
          "Start_PO": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_PO_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "PO_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_PO": {
            "runAfter": {
              "Check_PO_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_PO": {
            "runAfter": {
              "Page_PO": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_PO')?['value'])"
          },
          "Append_PO": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_PO')"
            },
            "runAfter": {
              "Combine_PO": [
                "Succeeded"
              ]
            }
          },
          "Next_PO": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_PO')?['odata.nextLink'],body('Page_PO')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_PO": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_PO": {
        "runAfter": {
          "Read_PO": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "PO_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "PO_Rows": {
        "runAfter": {
          "Complete_PO": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Documents": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "PO_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Documents": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP Source Documents')/items?$select=Id,ProjectNumber,DocumentFamily,LastSourceSync&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Documents": [
            "Succeeded"
          ]
        }
      },
      "Read_Documents": {
        "type": "Until",
        "runAfter": {
          "Start_Documents": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Documents_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Documents_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Documents": {
            "runAfter": {
              "Check_Documents_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Documents": {
            "runAfter": {
              "Page_Documents": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Documents')?['value'])"
          },
          "Append_Documents": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Documents')"
            },
            "runAfter": {
              "Combine_Documents": [
                "Succeeded"
              ]
            }
          },
          "Next_Documents": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Documents')?['odata.nextLink'],body('Page_Documents')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Documents": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Documents": {
        "runAfter": {
          "Read_Documents": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Documents_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Documents_Rows": {
        "runAfter": {
          "Complete_Documents": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Exceptions": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Documents_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Exceptions": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP Import Exceptions')/items?$select=Id,Severity,IsOpen&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Exceptions": [
            "Succeeded"
          ]
        }
      },
      "Read_Exceptions": {
        "type": "Until",
        "runAfter": {
          "Start_Exceptions": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Exceptions_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Exceptions_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Exceptions": {
            "runAfter": {
              "Check_Exceptions_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Exceptions": {
            "runAfter": {
              "Page_Exceptions": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Exceptions')?['value'])"
          },
          "Append_Exceptions": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Exceptions')"
            },
            "runAfter": {
              "Combine_Exceptions": [
                "Succeeded"
              ]
            }
          },
          "Next_Exceptions": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Exceptions')?['odata.nextLink'],body('Page_Exceptions')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Exceptions": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Exceptions": {
        "runAfter": {
          "Read_Exceptions": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Exceptions_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Exceptions_Rows": {
        "runAfter": {
          "Complete_Exceptions": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Queue": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Exceptions_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Queue": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP PDF Queue')/items?$select=Id,JobState&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Queue": [
            "Succeeded"
          ]
        }
      },
      "Read_Queue": {
        "type": "Until",
        "runAfter": {
          "Start_Queue": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Queue_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Queue_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Queue": {
            "runAfter": {
              "Check_Queue_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Queue": {
            "runAfter": {
              "Page_Queue": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Queue')?['value'])"
          },
          "Append_Queue": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Queue')"
            },
            "runAfter": {
              "Combine_Queue": [
                "Succeeded"
              ]
            }
          },
          "Next_Queue": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Queue')?['odata.nextLink'],body('Page_Queue')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Queue": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Queue": {
        "runAfter": {
          "Read_Queue": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Queue_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Queue_Rows": {
        "runAfter": {
          "Complete_Queue": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Reviews": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Queue_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Reviews": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP PDF Reviews')/items?$select=Id&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Reviews": [
            "Succeeded"
          ]
        }
      },
      "Read_Reviews": {
        "type": "Until",
        "runAfter": {
          "Start_Reviews": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Reviews_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Reviews_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Reviews": {
            "runAfter": {
              "Check_Reviews_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Reviews": {
            "runAfter": {
              "Page_Reviews": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Reviews')?['value'])"
          },
          "Append_Reviews": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Reviews')"
            },
            "runAfter": {
              "Combine_Reviews": [
                "Succeeded"
              ]
            }
          },
          "Next_Reviews": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Reviews')?['odata.nextLink'],body('Page_Reviews')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Reviews": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Reviews": {
        "runAfter": {
          "Read_Reviews": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Reviews_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Reviews_Rows": {
        "runAfter": {
          "Complete_Reviews": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Requisitions": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Reviews_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Requisitions": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP Requisitions')/items?$select=Id&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Requisitions": [
            "Succeeded"
          ]
        }
      },
      "Read_Requisitions": {
        "type": "Until",
        "runAfter": {
          "Start_Requisitions": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Requisitions_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Requisitions_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Requisitions": {
            "runAfter": {
              "Check_Requisitions_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Requisitions": {
            "runAfter": {
              "Page_Requisitions": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Requisitions')?['value'])"
          },
          "Append_Requisitions": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Requisitions')"
            },
            "runAfter": {
              "Combine_Requisitions": [
                "Succeeded"
              ]
            }
          },
          "Next_Requisitions": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Requisitions')?['odata.nextLink'],body('Page_Requisitions')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Requisitions": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Requisitions": {
        "runAfter": {
          "Read_Requisitions": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Requisitions_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Requisitions_Rows": {
        "runAfter": {
          "Complete_Requisitions": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Reset_Demand": {
        "type": "SetVariable",
        "inputs": {
          "name": "Data",
          "value": []
        },
        "runAfter": {
          "Requisitions_Rows": [
            "Succeeded"
          ]
        }
      },
      "Start_Demand": {
        "type": "SetVariable",
        "inputs": {
          "name": "Next",
          "value": "_api/web/lists/getbytitle('ERP Material Demand Lines')/items?$select=Id&$orderby=Id asc&$top=500"
        },
        "runAfter": {
          "Reset_Demand": [
            "Succeeded"
          ]
        }
      },
      "Read_Demand": {
        "type": "Until",
        "runAfter": {
          "Start_Demand": [
            "Succeeded"
          ]
        },
        "expression": "@empty(variables('Next'))",
        "limit": {
          "count": 40,
          "timeout": "PT30M"
        },
        "actions": {
          "Check_Demand_Uri": {
            "runAfter": {},
            "type": "If",
            "expression": "@startsWith(variables('Next'),'_api/web/lists/')",
            "actions": {},
            "else": {
              "actions": {
                "Demand_Bad_Uri": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Unexpected continuation URL.')"
                }
              }
            }
          },
          "Page_Demand": {
            "runAfter": {
              "Check_Demand_Uri": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "@variables('Next')",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Combine_Demand": {
            "runAfter": {
              "Page_Demand": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@union(variables('Data'),body('Page_Demand')?['value'])"
          },
          "Append_Demand": {
            "type": "SetVariable",
            "inputs": {
              "name": "Data",
              "value": "@outputs('Combine_Demand')"
            },
            "runAfter": {
              "Combine_Demand": [
                "Succeeded"
              ]
            }
          },
          "Next_Demand": {
            "type": "SetVariable",
            "inputs": {
              "name": "Next",
              "value": "@replace(coalesce(body('Page_Demand')?['odata.nextLink'],body('Page_Demand')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
            },
            "runAfter": {
              "Append_Demand": [
                "Succeeded"
              ]
            }
          }
        }
      },
      "Complete_Demand": {
        "runAfter": {
          "Read_Demand": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(variables('Next'))",
        "actions": {},
        "else": {
          "actions": {
            "Demand_Truncated": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Resource exceeds 20000 records; dashboard not published.')"
            }
          }
        }
      },
      "Demand_Rows": {
        "runAfter": {
          "Complete_Demand": [
            "Succeeded"
          ]
        },
        "type": "Compose",
        "inputs": "@variables('Data')"
      },
      "Active_PO": {
        "runAfter": {
          "Demand_Rows": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@outputs('PO_Rows')",
          "where": "@and(equals(item()?['IsActive'],true),equals(item()?['Importable'],true),not(empty(item()?['PoNumber'])),not(equals(item()?['PoStatus'],'CANCELLED')),not(equals(item()?['LineStatus'],'CANCELLED')))"
        }
      },
      "Outstanding": {
        "runAfter": {
          "Active_PO": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Active_PO')",
          "where": "@and(equals(item()?['LineType'],'MATERIAL'),contains(createArray('OPEN','PARTIALLY_RECEIVED','BACKORDERED'),item()?['LineStatus']))"
        }
      },
      "Other_Documents": {
        "runAfter": {
          "Outstanding": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@outputs('Documents_Rows')",
          "where": "@or(empty(item()?['DocumentFamily']),equals(item()?['DocumentFamily'],'OTHER'))"
        }
      },
      "Identified_PO_Projects": {
        "runAfter": {
          "Other_Documents": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Active_PO')",
          "where": "@not(empty(item()?['ProjectNumber']))"
        }
      },
      "PO_Projects": {
        "runAfter": {
          "Identified_PO_Projects": [
            "Succeeded"
          ]
        },
        "type": "Select",
        "inputs": {
          "from": "@body('Identified_PO_Projects')",
          "select": "@item()?['ProjectNumber']"
        }
      },
      "Currency_Keys": {
        "runAfter": {
          "PO_Projects": [
            "Succeeded"
          ]
        },
        "type": "Select",
        "inputs": {
          "from": "@body('Active_PO')",
          "select": "@if(empty(item()?['PurchaseCurrency']),'UNKNOWN',toUpper(coalesce(item()?['PurchaseCurrency'],'')))"
        }
      },
      "Open_Exceptions": {
        "runAfter": {
          "Currency_Keys": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@outputs('Exceptions_Rows')",
          "where": "@equals(item()?['IsOpen'],true)"
        }
      },
      "Queued_Jobs": {
        "runAfter": {
          "Open_Exceptions": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@outputs('Queue_Rows')",
          "where": "@equals(item()?['JobState'],'Queued')"
        }
      },
      "Failed_Jobs": {
        "runAfter": {
          "Queued_Jobs": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@outputs('Queue_Rows')",
          "where": "@equals(item()?['JobState'],'WorkerFailed')"
        }
      },
      "Overdue": {
        "runAfter": {
          "Failed_Jobs": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Outstanding')",
          "where": "@and(not(empty(item()?['DueDate'])),less(ticks(convertFromUtc(if(empty(item()?['DueDate']),'2999-12-31T12:00:00Z',item()?['DueDate']),'Central Standard Time','yyyy-MM-dd')),ticks(convertFromUtc(outputs('As_Of'),'Central Standard Time','yyyy-MM-dd'))))"
        }
      },
      "Missing_PO_Amounts": {
        "runAfter": {
          "Overdue": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Active_PO')",
          "where": "@equals(item()?['LineTotal'],null)"
        }
      },
      "Missing_PO_Project": {
        "runAfter": {
          "Missing_PO_Amounts": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@body('Active_PO')",
          "where": "@empty(item()?['ProjectNumber'])"
        }
      },
      "Build_Count_Metrics": {
        "runAfter": {
          "Missing_PO_Project": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": [
          {
            "key": "projects",
            "group": "Coverage",
            "label": "Registered projects",
            "value": "@length(outputs('Projects_Rows'))",
            "denominator": "@0",
            "coverage": "Registered records; not active-project or complete-ingestion claims.",
            "status": "INDEX"
          },
          {
            "key": "po-projects",
            "group": "Coverage",
            "label": "Projects represented in eligible PO lines",
            "value": "@length(union(body('PO_Projects'),body('PO_Projects')))",
            "denominator": "@length(outputs('Projects_Rows'))",
            "coverage": "Numerator is distinct PO project keys; compare identities, not just counts.",
            "status": "TRACKER COVERAGE"
          },
          {
            "key": "po-lines",
            "group": "Procurement",
            "label": "Eligible PO lines",
            "value": "@length(body('Active_PO'))",
            "denominator": "@0",
            "coverage": "Active/importable, identified PO, excluding cancelled PO and line statuses.",
            "status": "TRACKER"
          },
          {
            "key": "outstanding",
            "group": "Receiving",
            "label": "Outstanding material lines",
            "value": "@length(body('Outstanding'))",
            "denominator": "@length(body('Active_PO'))",
            "coverage": "OPEN / PARTIALLY_RECEIVED / BACKORDERED material lines; not quantity percentage.",
            "status": "ACTION"
          },
          {
            "key": "overdue",
            "group": "Receiving",
            "label": "Past-due outstanding lines",
            "value": "@length(body('Overdue'))",
            "denominator": "@length(body('Outstanding'))",
            "coverage": "Date-only due dates compared in Houston time; today is not overdue. Verify dates before escalation.",
            "status": "REVIEW"
          },
          {
            "key": "documents",
            "group": "Documents",
            "label": "Indexed source documents",
            "value": "@length(outputs('Documents_Rows'))",
            "denominator": "@0",
            "coverage": "Indexed records only; not proof that all source libraries have been scanned.",
            "status": "INDEX"
          },
          {
            "key": "other",
            "group": "Documents",
            "label": "Unclassified document records",
            "value": "@length(body('Other_Documents'))",
            "denominator": "@length(outputs('Documents_Rows'))",
            "coverage": "Blank or OTHER family; requires classification review.",
            "status": "REVIEW"
          },
          {
            "key": "exceptions",
            "group": "Data quality",
            "label": "Open import findings",
            "value": "@length(body('Open_Exceptions'))",
            "denominator": "@0",
            "coverage": "Includes informational and warning records; not a count of failed imports.",
            "status": "FINDINGS"
          },
          {
            "key": "queued",
            "group": "Automation",
            "label": "PDF jobs awaiting result import",
            "value": "@length(body('Queued_Jobs'))",
            "denominator": "@length(outputs('Queue_Rows'))",
            "coverage": "Queued does not prove a valid PDF or a functioning worker.",
            "status": "QUEUED"
          },
          {
            "key": "failed",
            "group": "Automation",
            "label": "PDF worker failures",
            "value": "@length(body('Failed_Jobs'))",
            "denominator": "@length(outputs('Queue_Rows'))",
            "coverage": "Preserve job evidence; no automatic reset or deletion.",
            "status": "REVIEW"
          },
          {
            "key": "reviews",
            "group": "Automation",
            "label": "PDF review records",
            "value": "@length(outputs('Reviews_Rows'))",
            "denominator": "@0",
            "coverage": "Review evidence only. PDF promotion to ERP PO Lines is not implemented.",
            "status": "EVIDENCE"
          },
          {
            "key": "requisitions",
            "group": "Requisitions",
            "label": "Requisition headers",
            "value": "@length(outputs('Requisitions_Rows'))",
            "denominator": "@0",
            "coverage": "Header records do not establish PR workbook line ingestion.",
            "status": "HEADERS"
          },
          {
            "key": "demand",
            "group": "Requisitions",
            "label": "Material demand records",
            "value": "@length(outputs('Demand_Rows'))",
            "denominator": "@0",
            "coverage": "Existing records; no automated PR line importer is connected.",
            "status": "RECORDS"
          },
          {
            "key": "missing-amounts",
            "group": "Data quality",
            "label": "Eligible PO lines without a line total",
            "value": "@length(body('Missing_PO_Amounts'))",
            "denominator": "@length(body('Active_PO'))",
            "coverage": "Missing amounts are excluded from commitment sums, never silently assumed to be zero.",
            "status": "REVIEW"
          },
          {
            "key": "missing-project",
            "group": "Data quality",
            "label": "Eligible PO lines without a project key",
            "value": "@length(body('Missing_PO_Project'))",
            "denominator": "@length(body('Active_PO'))",
            "coverage": "Blank project keys are excluded from distinct-project coverage.",
            "status": "REVIEW"
          }
        ],
        "actions": {
          "Append_Count_Metric": {
            "type": "AppendToArrayVariable",
            "inputs": {
              "name": "Metrics",
              "value": {
                "Title": "@concat(outputs('Snapshot'),'|',items('Build_Count_Metrics')?['key'])",
                "SnapshotKey": "@outputs('Snapshot')",
                "AsOf": "@outputs('As_Of')",
                "MetricGroup": "@items('Build_Count_Metrics')?['group']",
                "MetricLabel": "@items('Build_Count_Metrics')?['label']",
                "MetricValue": "@items('Build_Count_Metrics')?['value']",
                "DisplayValue": "@string(items('Build_Count_Metrics')?['value'])",
                "Denominator": "@items('Build_Count_Metrics')?['denominator']",
                "Coverage": "@items('Build_Count_Metrics')?['coverage']",
                "Status": "@items('Build_Count_Metrics')?['status']"
              }
            },
            "runAfter": {}
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Commitments_By_Currency": {
        "runAfter": {
          "Build_Count_Metrics": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@union(body('Currency_Keys'),body('Currency_Keys'))",
        "actions": {
          "Currency_Lines": {
            "runAfter": {},
            "type": "Query",
            "inputs": {
              "from": "@body('Active_PO')",
              "where": "@and(equals(if(empty(item()?['PurchaseCurrency']),'UNKNOWN',toUpper(coalesce(item()?['PurchaseCurrency'],''))),items('Commitments_By_Currency')),not(equals(item()?['LineTotal'],null)))"
            }
          },
          "Currency_Amounts": {
            "runAfter": {
              "Currency_Lines": [
                "Succeeded"
              ]
            },
            "type": "Select",
            "inputs": {
              "from": "@body('Currency_Lines')",
              "select": {
                "amount": "@formatNumber(item()?['LineTotal'],'0.############################','en-US')"
              }
            }
          },
          "Currency_XML": {
            "runAfter": {
              "Currency_Amounts": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": {
              "root": {
                "row": "@body('Currency_Amounts')"
              }
            }
          },
          "Currency_Total": {
            "runAfter": {
              "Currency_XML": [
                "Succeeded"
              ]
            },
            "type": "Compose",
            "inputs": "@float(string(xpath(xml(outputs('Currency_XML')),'sum(/root/row/amount)')))"
          },
          "Append_Currency_Metric": {
            "type": "AppendToArrayVariable",
            "inputs": {
              "name": "Metrics",
              "value": {
                "Title": "@concat(outputs('Snapshot'),'|currency|',items('Commitments_By_Currency'))",
                "SnapshotKey": "@outputs('Snapshot')",
                "AsOf": "@outputs('As_Of')",
                "MetricGroup": "Procurement commitments",
                "MetricLabel": "@concat('Commitment - ',items('Commitments_By_Currency'))",
                "MetricValue": "@outputs('Currency_Total')",
                "Denominator": 0,
                "DisplayValue": "@concat(items('Commitments_By_Currency'),' ',formatNumber(outputs('Currency_Total'),'N2','en-US'))",
                "Status": "@if(equals(items('Commitments_By_Currency'),'UNKNOWN'),'CURRENCY NOT RECORDED','TRACKER COMMITMENT')",
                "Coverage": "Tracker line totals only, excluding cancelled/nonimportable/inactive rows. Not actual expenditure, payment or P&L. Unknown currency is never combined with known currency."
              }
            },
            "runAfter": {
              "Currency_Total": [
                "Succeeded"
              ]
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Family_Keys": {
        "runAfter": {
          "Commitments_By_Currency": [
            "Succeeded"
          ]
        },
        "type": "Select",
        "inputs": {
          "from": "@outputs('Documents_Rows')",
          "select": "@if(empty(item()?['DocumentFamily']),'NOT RECORDED',item()?['DocumentFamily'])"
        }
      },
      "Family_Series": {
        "runAfter": {
          "Family_Keys": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@union(body('Family_Keys'),body('Family_Keys'))",
        "actions": {
          "Family_Members": {
            "runAfter": {},
            "type": "Query",
            "inputs": {
              "from": "@outputs('Documents_Rows')",
              "where": "@equals(if(empty(item()?['DocumentFamily']),'NOT RECORDED',item()?['DocumentFamily']),items('Family_Series'))"
            }
          },
          "Family_Metric": {
            "type": "AppendToArrayVariable",
            "inputs": {
              "name": "Metrics",
              "value": {
                "Title": "@concat(outputs('Snapshot'),'|Family|',items('Family_Series'))",
                "SnapshotKey": "@outputs('Snapshot')",
                "AsOf": "@outputs('As_Of')",
                "MetricGroup": "Document classification",
                "MetricLabel": "@items('Family_Series')",
                "MetricValue": "@length(body('Family_Members'))",
                "DisplayValue": "@string(length(body('Family_Members')))",
                "Denominator": "@length(outputs('Documents_Rows'))",
                "Coverage": "Share of indexed document records, not source-library completeness.",
                "Status": "RECORD DISTRIBUTION"
              }
            },
            "runAfter": {
              "Family_Members": [
                "Succeeded"
              ]
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "LineState_Keys": {
        "runAfter": {
          "Family_Series": [
            "Succeeded"
          ]
        },
        "type": "Select",
        "inputs": {
          "from": "@body('Active_PO')",
          "select": "@if(empty(item()?['LineStatus']),'NOT RECORDED',item()?['LineStatus'])"
        }
      },
      "LineState_Series": {
        "runAfter": {
          "LineState_Keys": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@union(body('LineState_Keys'),body('LineState_Keys'))",
        "actions": {
          "LineState_Members": {
            "runAfter": {},
            "type": "Query",
            "inputs": {
              "from": "@body('Active_PO')",
              "where": "@equals(if(empty(item()?['LineStatus']),'NOT RECORDED',item()?['LineStatus']),items('LineState_Series'))"
            }
          },
          "LineState_Metric": {
            "type": "AppendToArrayVariable",
            "inputs": {
              "name": "Metrics",
              "value": {
                "Title": "@concat(outputs('Snapshot'),'|LineState|',items('LineState_Series'))",
                "SnapshotKey": "@outputs('Snapshot')",
                "AsOf": "@outputs('As_Of')",
                "MetricGroup": "Eligible PO line status",
                "MetricLabel": "@items('LineState_Series')",
                "MetricValue": "@length(body('LineState_Members'))",
                "DisplayValue": "@string(length(body('LineState_Members')))",
                "Denominator": "@length(body('Active_PO'))",
                "Coverage": "Share of eligible line records, not units received, value received or production progress.",
                "Status": "RECORD DISTRIBUTION"
              }
            },
            "runAfter": {
              "LineState_Members": [
                "Succeeded"
              ]
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Write_Metrics": {
        "runAfter": {
          "LineState_Series": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@variables('Metrics')",
        "actions": {
          "Check_Metric_Fields": {
            "runAfter": {},
            "type": "If",
            "expression": "@and(lessOrEquals(length(items('Write_Metrics')?['Title']),255),lessOrEquals(length(items('Write_Metrics')?['MetricLabel']),255),lessOrEquals(length(items('Write_Metrics')?['DisplayValue']),255))",
            "actions": {},
            "else": {
              "actions": {
                "Metric_Field_Overflow": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Source label/value exceeds dashboard field length; snapshot not published.')"
                }
              }
            }
          },
          "Create_Metric": {
            "runAfter": {
              "Check_Metric_Fields": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/items",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": "@items('Write_Metrics')"
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Read_Active": {
        "runAfter": {
          "Write_Metrics": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items?$select=Id,SnapshotKey&$filter=Title eq 'ActiveDashboard'&$top=2",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Find_Dashboard_View": {
        "runAfter": {
          "Read_Active": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/views?$select=Id&$filter=Title eq 'ERP Portal - Dashboard'",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Active_View": {
        "runAfter": {
          "Find_Dashboard_View": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@equals(length(body('Find_Dashboard_View')?['value']),1)",
        "actions": {},
        "else": {
          "actions": {
            "Dashboard_View_Missing": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Deploy portal before refreshing.')"
            }
          }
        }
      },
      "Publish_Snapshot": {
        "runAfter": {
          "Check_Active_View": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/views(guid'@{first(body('Find_Dashboard_View')?['value'])?['Id']}')",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata",
              "IF-MATCH": "*",
              "X-HTTP-Method": "MERGE"
            },
            "parameters/body": {
              "ViewQuery": "@concat('<Where><Eq><FieldRef Name=\"SnapshotKey\"/><Value Type=\"Text\">',outputs('Snapshot'),'</Value></Eq></Where><OrderBy><FieldRef Name=\"ID\"/></OrderBy>')"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Save_Active_Pointer": {
        "runAfter": {
          "Publish_Snapshot": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@empty(body('Read_Active')?['value'])",
        "actions": {
          "Create_Active": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": {
                  "SnapshotKey": "@outputs('Snapshot')",
                  "AsOf": "@outputs('As_Of')",
                  "PreviousSnapshot": "@coalesce(first(body('Read_Active')?['value'])?['SnapshotKey'],'')",
                  "PortalVersion": "1.0.2",
                  "Title": "ActiveDashboard"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        },
        "else": {
          "actions": {
            "Update_Active": {
              "runAfter": {},
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "HttpRequest"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                  "parameters/method": "POST",
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items(@{first(body('Read_Active')?['value'])?['Id']})",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata",
                    "IF-MATCH": "*",
                    "X-HTTP-Method": "MERGE"
                  },
                  "parameters/body": {
                    "SnapshotKey": "@outputs('Snapshot')",
                    "AsOf": "@outputs('As_Of')",
                    "PreviousSnapshot": "@coalesce(first(body('Read_Active')?['value'])?['SnapshotKey'],'')",
                    "PortalVersion": "1.0.2"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          }
        }
      },
      "Log_Refresh": {
        "runAfter": {
          "Save_Active_Pointer": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Audit')/items",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            },
            "parameters/body": {
              "Title": "@concat('refresh|',outputs('Snapshot'))",
              "Operation": "REFRESH",
              "RunKey": "@outputs('Snapshot')",
              "Outcome": "COMPLETE",
              "OccurredAt": "@utcNow()",
              "Detail": "Snapshot published after all source reads and metric writes. Sequential snapshot; missing sources fail explicitly. Existing business records unchanged."
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Read_Portal_Lock_Key": {
        "runAfter": {
          "Initialize_Metrics": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Portal_Lock_Key": {
        "runAfter": {
          "Read_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(equals(body('Read_Portal_Lock_Key')?['Indexed'],true),equals(body('Read_Portal_Lock_Key')?['EnforceUniqueValues'],true),equals(body('Read_Portal_Lock_Key')?['Required'],true))",
        "actions": {},
        "else": {
          "actions": {
            "Portal_Lock_Key_Changed": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Unique indexed required Title is required for portal ownership.')"
            }
          }
        }
      },
      "Acquire_Portal_Lock": {
        "runAfter": {
          "Check_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            },
            "parameters/body": {
              "Title": "PortalRunLock",
              "RunOwner": "@workflow()?['run']?['name']",
              "StartedAt": "@utcNow()",
              "PortalVersion": "1.0.2"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Release_Portal_Lock": {
        "runAfter": {
          "Log_Refresh": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items(@{body('Acquire_Portal_Lock')?['Id']})/recycle()",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      }
    }
  },
  "Maintenance": {
    "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
    "contentVersion": "1.0.0.0",
    "parameters": {
      "$authentication": {
        "defaultValue": {},
        "type": "SecureObject"
      },
      "$connections": {
        "defaultValue": {},
        "type": "Object"
      }
    },
    "triggers": {
      "manual": {
        "type": "Request",
        "kind": "Button",
        "inputs": {
          "schema": {
            "type": "object",
            "properties": {},
            "required": []
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "runs": 1
          }
        }
      }
    },
    "actions": {
      "Read_Maintenance": {
        "runAfter": {
          "Acquire_Portal_Lock": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Maintenance')/items?$filter=Decision eq 'APPROVED' and ExecutionState eq 'READY'&$top=10",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Read_Active_Snapshot": {
        "runAfter": {
          "Read_Maintenance": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items?$select=SnapshotKey,PreviousSnapshot&$filter=Title eq 'ActiveDashboard'&$top=2",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Read_Visible_Snapshot": {
        "runAfter": {
          "Read_Active_Snapshot": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/views?$select=ViewQuery&$filter=Title eq 'ERP Portal - Dashboard'",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Require_Pointers": {
        "runAfter": {
          "Read_Visible_Snapshot": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(equals(length(body('Read_Active_Snapshot')?['value']),1),equals(length(body('Read_Visible_Snapshot')?['value']),1))",
        "actions": {},
        "else": {
          "actions": {
            "Missing_Active_Pointer": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Deploy and refresh before housekeeping.')"
            }
          }
        }
      },
      "Read_Retired_Metrics": {
        "runAfter": {
          "Require_Pointers": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/items?$select=SnapshotKey,Created&$filter=Created lt datetime'@{formatDateTime(addDays(utcNow(),-90),'yyyy-MM-ddTHH:mm:ssZ')}'&$top=5000",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Retired_Page": {
        "runAfter": {
          "Read_Retired_Metrics": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(less(length(body('Read_Retired_Metrics')?['value']),5000),empty(body('Read_Retired_Metrics')?['odata.nextLink']),empty(body('Read_Retired_Metrics')?['@odata.nextLink']))",
        "actions": {},
        "else": {
          "actions": {
            "Retired_Page_Overflow": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Retired metric inventory exceeds 5000 rows; use a bounded migration, not partial cleanup.')"
            }
          }
        }
      },
      "Retired_Keys": {
        "runAfter": {
          "Check_Retired_Page": [
            "Succeeded"
          ]
        },
        "type": "Select",
        "inputs": {
          "from": "@body('Read_Retired_Metrics')?['value']",
          "select": "@item()?['SnapshotKey']"
        }
      },
      "Retired_Candidates": {
        "runAfter": {
          "Retired_Keys": [
            "Succeeded"
          ]
        },
        "type": "Query",
        "inputs": {
          "from": "@union(body('Retired_Keys'),body('Retired_Keys'))",
          "where": "@and(not(empty(item())),not(contains(item(),decodeUriComponent('%27'))),not(equals(item(),first(body('Read_Active_Snapshot')?['value'])?['SnapshotKey'])),not(equals(item(),first(body('Read_Active_Snapshot')?['value'])?['PreviousSnapshot'])),not(contains(first(body('Read_Visible_Snapshot')?['value'])?['ViewQuery'],item())))"
        }
      },
      "Propose_Cleanup": {
        "runAfter": {
          "Retired_Candidates": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@body('Retired_Candidates')",
        "actions": {
          "Find_Proposal": {
            "runAfter": {},
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Maintenance')/items?$select=Id&$filter=Title eq 'retired|@{items('Propose_Cleanup')}'&$top=2",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Create_Missing_Proposal": {
            "runAfter": {
              "Find_Proposal": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Find_Proposal')?['value'])",
            "actions": {
              "Create_Proposal": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Maintenance')/items",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    },
                    "parameters/body": {
                      "Title": "@concat('retired|',items('Propose_Cleanup'))",
                      "SnapshotKey": "@items('Propose_Cleanup')",
                      "ProposedAction": "RECYCLE_RETIRED_METRICS",
                      "Decision": "REVIEW",
                      "ExecutionState": "PENDING",
                      "RequestedAt": "@utcNow()",
                      "Reason": "Portal-only metric generation has rows older than 90 days. Set Decision=APPROVED and ExecutionState=READY to execute next run. Full snapshot age and protection checks are repeated before recycling."
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "else": {
              "actions": {}
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Approved_Cleanup": {
        "runAfter": {
          "Propose_Cleanup": [
            "Succeeded"
          ]
        },
        "type": "Foreach",
        "foreach": "@body('Read_Maintenance')?['value']",
        "actions": {
          "Guard_Cleanup": {
            "runAfter": {},
            "type": "If",
            "expression": "@and(equals(items('Approved_Cleanup')?['ProposedAction'],'RECYCLE_RETIRED_METRICS'),not(empty(items('Approved_Cleanup')?['SnapshotKey'])),not(contains(items('Approved_Cleanup')?['SnapshotKey'],decodeUriComponent('%27'))),not(equals(items('Approved_Cleanup')?['SnapshotKey'],first(body('Read_Active_Snapshot')?['value'])?['SnapshotKey'])),not(equals(items('Approved_Cleanup')?['SnapshotKey'],first(body('Read_Active_Snapshot')?['value'])?['PreviousSnapshot'])),not(contains(first(body('Read_Visible_Snapshot')?['value'])?['ViewQuery'],items('Approved_Cleanup')?['SnapshotKey'])))",
            "actions": {},
            "else": {
              "actions": {
                "Protected_Snapshot": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Only retired metric snapshots may be recycled; active and previous snapshots are protected.')"
                }
              }
            }
          },
          "Find_Retired_Metrics": {
            "runAfter": {
              "Guard_Cleanup": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "GET",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/items?$select=Id,Created,SnapshotKey&$filter=SnapshotKey eq '@{items('Approved_Cleanup')?['SnapshotKey']}'&$top=200",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Check_Cleanup_Page": {
            "runAfter": {
              "Find_Retired_Metrics": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@and(empty(body('Find_Retired_Metrics')?['odata.nextLink']),empty(body('Find_Retired_Metrics')?['@odata.nextLink']))",
            "actions": {},
            "else": {
              "actions": {
                "Cleanup_Page_Overflow": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Snapshot exceeds cleanup page; no partial cleanup.')"
                }
              }
            }
          },
          "Recent_Rows": {
            "runAfter": {
              "Check_Cleanup_Page": [
                "Succeeded"
              ]
            },
            "type": "Query",
            "inputs": {
              "from": "@body('Find_Retired_Metrics')?['value']",
              "where": "@greaterOrEquals(ticks(item()?['Created']),ticks(addDays(utcNow(),-90)))"
            }
          },
          "Check_Retention": {
            "runAfter": {
              "Recent_Rows": [
                "Succeeded"
              ]
            },
            "type": "If",
            "expression": "@empty(body('Recent_Rows'))",
            "actions": {},
            "else": {
              "actions": {
                "Retention_Not_Met": {
                  "runAfter": {},
                  "type": "Compose",
                  "inputs": "@int('PORTAL STOP: Metric snapshot must be at least 90 days old.')"
                }
              }
            }
          },
          "Log_Cleanup_Start": {
            "runAfter": {
              "Check_Retention": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Audit')/items",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": {
                  "Title": "@concat('maintenance-start|',workflow()?['run']?['name'],'|',string(items('Approved_Cleanup')?['Id']))",
                  "Operation": "RECYCLE_RETIRED_METRICS",
                  "Outcome": "STARTED",
                  "RunKey": "@workflow()?['run']?['name']",
                  "OccurredAt": "@utcNow()",
                  "Detail": "@concat('Approved snapshot ',items('Approved_Cleanup')?['SnapshotKey'],'; operational records and files are not touched.')"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Recycle_Metrics": {
            "runAfter": {
              "Log_Cleanup_Start": [
                "Succeeded"
              ]
            },
            "type": "Foreach",
            "foreach": "@body('Find_Retired_Metrics')?['value']",
            "actions": {
              "Recycle_Metric": {
                "runAfter": {},
                "type": "OpenApiConnection",
                "inputs": {
                  "host": {
                    "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                    "connectionName": "shared_sharepointonline",
                    "operationId": "HttpRequest"
                  },
                  "parameters": {
                    "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                    "parameters/method": "POST",
                    "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Metrics')/items(@{items('Recycle_Metrics')?['Id']})/recycle()",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              }
            },
            "runtimeConfiguration": {
              "concurrency": {
                "repetitions": 1
              }
            }
          },
          "Mark_Cleanup_Complete": {
            "runAfter": {
              "Recycle_Metrics": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Maintenance')/items(@{items('Approved_Cleanup')?['Id']})",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata",
                  "IF-MATCH": "*",
                  "X-HTTP-Method": "MERGE"
                },
                "parameters/body": {
                  "ExecutionState": "COMPLETE"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          },
          "Log_Cleanup_Complete": {
            "runAfter": {
              "Mark_Cleanup_Complete": [
                "Succeeded"
              ]
            },
            "type": "OpenApiConnection",
            "inputs": {
              "host": {
                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                "connectionName": "shared_sharepointonline",
                "operationId": "HttpRequest"
              },
              "parameters": {
                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                "parameters/method": "POST",
                "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Audit')/items",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata"
                },
                "parameters/body": {
                  "Title": "@concat('maintenance-done|',workflow()?['run']?['name'],'|',string(items('Approved_Cleanup')?['Id']))",
                  "Operation": "RECYCLE_RETIRED_METRICS",
                  "Outcome": "COMPLETE",
                  "RunKey": "@workflow()?['run']?['name']",
                  "OccurredAt": "@utcNow()",
                  "Detail": "@items('Approved_Cleanup')?['SnapshotKey']"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        },
        "runtimeConfiguration": {
          "concurrency": {
            "repetitions": 1
          }
        }
      },
      "Read_Portal_Lock_Key": {
        "runAfter": {},
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "GET",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Check_Portal_Lock_Key": {
        "runAfter": {
          "Read_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "If",
        "expression": "@and(equals(body('Read_Portal_Lock_Key')?['Indexed'],true),equals(body('Read_Portal_Lock_Key')?['EnforceUniqueValues'],true),equals(body('Read_Portal_Lock_Key')?['Required'],true))",
        "actions": {},
        "else": {
          "actions": {
            "Portal_Lock_Key_Changed": {
              "runAfter": {},
              "type": "Compose",
              "inputs": "@int('PORTAL STOP: Unique indexed required Title is required for portal ownership.')"
            }
          }
        }
      },
      "Acquire_Portal_Lock": {
        "runAfter": {
          "Check_Portal_Lock_Key": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            },
            "parameters/body": {
              "Title": "PortalRunLock",
              "RunOwner": "@workflow()?['run']?['name']",
              "StartedAt": "@utcNow()",
              "PortalVersion": "1.0.2"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      },
      "Release_Portal_Lock": {
        "runAfter": {
          "Approved_Cleanup": [
            "Succeeded"
          ]
        },
        "type": "OpenApiConnection",
        "inputs": {
          "host": {
            "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
            "connectionName": "shared_sharepointonline",
            "operationId": "HttpRequest"
          },
          "parameters": {
            "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
            "parameters/method": "POST",
            "parameters/uri": "_api/web/lists/getbytitle('ERP Portal Control')/items(@{body('Acquire_Portal_Lock')?['Id']})/recycle()",
            "parameters/headers": {
              "Accept": "application/json;odata=nometadata",
              "Content-Type": "application/json;odata=nometadata"
            }
          },
          "authentication": "@parameters('$authentication')"
        }
      }
    }
  }
}
'@
 $utf8=New-Object System.Text.UTF8Encoding($false)
 [IO.File]::WriteAllText((Join-Path $work "build.py"),$code,$utf8)
 [IO.File]::WriteAllText((Join-Path $work "contracts.json"),$contracts,$utf8)
 & $PythonPath (Join-Path $work "build.py") $StarterPackage $OutputDirectory (Join-Path $work "contracts.json")
 if ($LASTEXITCODE -ne 0) { throw "Portal ZIP build failed." }
 Write-Host "Import Deploy, Refresh and Maintenance as NEW flows with your ERP SharePoint connection."
 Write-Host "Run Deploy, then Refresh. Keep Maintenance manual. Do not overlap the three flows."
 Write-Host "Open SitePages/ERP-Overview.aspx. Current homepage and all working source flows are preserved."
}
finally {
 foreach ($name in @("build.py","contracts.json")) {
  Remove-Item -LiteralPath (Join-Path $work $name) -Force -ErrorAction SilentlyContinue
 }
 Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
