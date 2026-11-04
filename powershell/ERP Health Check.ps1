param(
    [string]$StarterPackage,
    [string]$OutputDirectory = $PSScriptRoot,
    [string]$PythonPath
)
$ErrorActionPreference = "Stop"
if (-not $StarterPackage) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    $picker.Title = "Select an existing exported ERP flow ZIP (read-only template)"
    $picker.Filter = "Power Automate ZIP (*.zip)|*.zip"
    if ($picker.ShowDialog() -ne "OK") { throw "No starter selected." }
    $StarterPackage = $picker.FileName
}
if (-not $PythonPath) {
    $PythonPath = Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        $PythonPath = (Get-Command python -ErrorAction Stop).Source
    }
}
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$work = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null = New-Item -ItemType Directory -Path $work
try {
    $code = @'
import copy, json, sys, uuid, zipfile
from pathlib import Path
SP='shared_sharepointonline'
NAME='ERP Health Check'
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

build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')), name=NAME, description='Manual ERP health check: full ERP export, ERP-only write probe, read-only source metadata and PO Tracker content.')
'@
    $contract = @'
{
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
          "properties": {
            "text": {
              "type": "string",
              "default": "ALL",
              "title": "Part: ALL, ERP or SOURCE"
            },
            "text_1": {
              "type": "string",
              "default": "",
              "title": "ALL/SOURCE: source library numbers, comma-separated (blank = all)"
            }
          },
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
    "Run_Id": {
      "runAfter": {},
      "type": "Compose",
      "inputs": "@concat('ERP-Health-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),'-',workflow()?['run']?['name'])"
    },
    "Export_Folder": {
      "runAfter": {
        "Run_Id": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@concat('/sites/HoustonOperationsERP/ERP Staging/',outputs('Run_Id'))"
    },
    "Part": {
      "runAfter": {
        "Export_Folder": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@if(empty(trim(coalesce(triggerBody()?['text'],''))),'ALL',toUpper(trim(coalesce(triggerBody()?['text'],''))))"
    },
    "Requested_Input": {
      "runAfter": {
        "Part": [
          "Succeeded"
        ]
      },
      "type": "Select",
      "inputs": {
        "from": "@split(coalesce(triggerBody()?['text_1'],''),',')",
        "select": "@trim(item())"
      }
    },
    "Requested_Libraries": {
      "runAfter": {
        "Requested_Input": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Requested_Input')",
        "where": "@not(empty(item()))"
      }
    },
    "Source_Catalog": {
      "runAfter": {
        "Requested_Libraries": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": [
        {
          "root": "518000 Projects",
          "id": "a604db52-2519-4829-9d5f-2d61645b87bf",
          "token": "518000"
        },
        {
          "root": "519000 Projects",
          "id": "be4cd923-42d7-443f-a7c9-47b58147f69a",
          "token": "519000"
        },
        {
          "root": "520000 Projects",
          "id": "ed3838ee-5896-4e18-9992-f87b7c6f10d6",
          "token": "520000"
        },
        {
          "root": "521000 Projects",
          "id": "8da3bb46-b10f-4a69-8403-bea69331a791",
          "token": "521000"
        },
        {
          "root": "522000 Projects",
          "id": "d8ae3bac-04d4-4a5f-a133-4a52754b236a",
          "token": "522000"
        },
        {
          "root": "523000 Projects",
          "id": "03e8dc34-b267-4d7e-bacd-f60c68d4164e",
          "token": "523000"
        },
        {
          "root": "524000 Projects",
          "id": "56b77d41-79e5-488b-87ae-23794e0e8e43",
          "token": "524000"
        },
        {
          "root": "525000 Projects",
          "id": "c599cdeb-ff2e-4d56-9db7-fc5653ce1c8c",
          "token": "525000"
        },
        {
          "root": "526000 Projects",
          "id": "0c9c8559-17f6-47c1-ab34-0a334e5bceac",
          "token": "526000"
        },
        {
          "root": "600000 Projects",
          "id": "494e1496-2d79-4408-b7f7-b61c009de82d",
          "token": "600000"
        },
        {
          "root": "700000 Projects",
          "id": "37a5a269-ce08-4ac4-bffa-e2e733e17d9a",
          "token": "700000"
        },
        {
          "root": "800000 Projects",
          "id": "43af5797-6672-4916-858a-d1548f2ef8aa",
          "token": "800000"
        },
        {
          "root": "900000 Projects Dubai",
          "id": "1e65178c-dc66-4234-8e96-8eeacc9096c5",
          "token": "900000"
        }
      ]
    },
    "Unknown_Libraries": {
      "runAfter": {
        "Source_Catalog": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Requested_Libraries')",
        "where": "@not(contains(createArray('518000','519000','520000','521000','522000','523000','524000','525000','526000','600000','700000','800000','900000'),item()))"
      }
    },
    "Selected_Sources": {
      "runAfter": {
        "Unknown_Libraries": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@outputs('Source_Catalog')",
        "where": "@or(empty(body('Requested_Libraries')),contains(body('Requested_Libraries'),item()?['token']))"
      }
    },
    "Check_Part": {
      "runAfter": {
        "Selected_Sources": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@contains(createArray('ALL','ERP','SOURCE'),outputs('Part'))",
      "actions": {},
      "else": {
        "actions": {
          "Part_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('HEALTH STOP: ','Part ',outputs('Part'),' is not ALL, ERP or SOURCE. Nothing was read or written.'))"
          }
        }
      }
    },
    "Check_Library_Filter": {
      "runAfter": {
        "Check_Part": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@or(not(equals(outputs('Part'),'ERP')),empty(body('Requested_Libraries')))",
      "actions": {},
      "else": {
        "actions": {
          "Library_Filter_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('HEALTH STOP: ','A library list applies only to Part ALL or SOURCE. Nothing was read or written.'))"
          }
        }
      }
    },
    "Check_Libraries": {
      "runAfter": {
        "Check_Library_Filter": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Unknown_Libraries'))",
      "actions": {},
      "else": {
        "actions": {
          "Library_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('HEALTH STOP: ','Unknown source library ',join(body('Unknown_Libraries'),', '),'. Use the 6-digit numbers, for example 600000. Nothing was read or written.'))"
          }
        }
      }
    },
    "Initialize_RequestCount": {
      "type": "InitializeVariable",
      "runAfter": {
        "Check_Libraries": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "RequestCount",
            "type": "integer",
            "value": 3
          }
        ]
      }
    },
    "Initialize_PageNumber": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_RequestCount": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "PageNumber",
            "type": "integer",
            "value": 0
          }
        ]
      }
    },
    "Initialize_NextUri": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_PageNumber": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "NextUri",
            "type": "string",
            "value": ""
          }
        ]
      }
    },
    "Initialize_ListCatalog": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_NextUri": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "ListCatalog",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_EmptyArray": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ListCatalog": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "EmptyArray",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_Errors": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_EmptyArray": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "Errors",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_ProbeResults": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_Errors": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "ProbeResults",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_ProbeId": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ProbeResults": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "ProbeId",
            "type": "string",
            "value": ""
          }
        ]
      }
    },
    "Initialize_ProbeSteps": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ProbeId": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "ProbeSteps",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_TrackerFiles": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ProbeSteps": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "TrackerFiles",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Create_Export_Folder": {
      "runAfter": {
        "Initialize_TrackerFiles": [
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
          "parameters/uri": "_api/web/folders",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": {
            "ServerRelativeUrl": "@outputs('Export_Folder')"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Health_Contract": {
      "runAfter": {
        "Create_Export_Folder": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": {
        "schemaVersion": "ERP-HEALTH-CHECK-1",
        "version": "1.1.2",
        "site": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
        "sourceSite": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
        "runId": "@outputs('Run_Id')",
        "startedUtc": "@utcNow()",
        "part": "@outputs('Part')",
        "requestedLibraries": "@body('Requested_Libraries')",
        "sourceLibraries": "@if(equals(outputs('Part'),'ERP'),variables('EmptyArray'),body('Selected_Sources'))",
        "parts": "ALL = ERP part then source part. ERP = site, lists, fields, records and probes. SOURCE = source library metadata and PO Tracker copies only; analyze it together with the ALL or ERP export it resumes.",
        "inventoryCompatible": "lists-1.json and <listId>-fields-N.json match ERP Site Inventory.",
        "records": "Every record of every visible ERP list and library (ERP Staging excluded).",
        "probe": "Visible generic ERP lists: create DIAG-PROBE item, read back, update, recycle.",
        "source": "Read-only file metadata of the approved source libraries; content only of the newest 30 'PO Tracker*.xlsx' files (GET), copied into this export folder.",
        "budget": "996 connector requests. Source reads keep 2 requests per PO Tracker found (up to 30) for the tracker copies. Unread resources are listed in errors.json; COMPLETE.json resumeLibraries is the library list for a Part SOURCE run.",
        "consistency": "Sequential read, not a transactionally consistent snapshot.",
        "completion": "COMPLETE.json status COMPLETE only when errors.json is empty.",
        "privacy": "ERP data is alpha test data (owner decision 2026-10-26); folder inherits ERP Staging access."
      }
    },
    "Write_Start": {
      "runAfter": {
        "Health_Contract": [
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='START.json',overwrite=false)",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": "@string(outputs('Health_Contract'))"
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Site_Resource_List": {
      "runAfter": {
        "Write_Start": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": [
        {
          "key": "site-web",
          "uri": "_api/web?$select=Id,Title,Url,ServerRelativeUrl,HasUniqueRoleAssignments,LastItemModifiedDate,LastItemUserModifiedDate,Created"
        },
        {
          "key": "site-currentuser",
          "uri": "_api/web/currentuser?$select=Id,Title,Email,IsSiteAdmin"
        },
        {
          "key": "site-permissions",
          "uri": "_api/web/effectiveBasePermissions"
        },
        {
          "key": "site-timezone",
          "uri": "_api/web/RegionalSettings/TimeZone"
        },
        {
          "key": "lists",
          "uri": "_api/web/lists?$select=*,HasUniqueRoleAssignments,RootFolder/ServerRelativeUrl&$expand=RootFolder&$top=200"
        }
      ]
    },
    "Site_Resources": {
      "runAfter": {
        "Site_Resource_List": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@if(equals(outputs('Part'),'SOURCE'),variables('EmptyArray'),outputs('Site_Resource_List'))",
      "actions": {
        "Site_Start": {
          "type": "SetVariable",
          "runAfter": {},
          "inputs": {
            "name": "NextUri",
            "value": "@items('Site_Resources')?['uri']"
          }
        },
        "Site_Reset_Page": {
          "type": "SetVariable",
          "runAfter": {
            "Site_Start": [
              "Succeeded"
            ]
          },
          "inputs": {
            "name": "PageNumber",
            "value": 0
          }
        },
        "Site_Pages": {
          "type": "Until",
          "runAfter": {
            "Site_Reset_Page": [
              "Succeeded"
            ]
          },
          "expression": "@empty(variables('NextUri'))",
          "limit": {
            "count": 100,
            "timeout": "PT1H"
          },
          "actions": {
            "Site_Guard": {
              "runAfter": {},
              "type": "If",
              "expression": "@and(lessOrEquals(variables('RequestCount'),994),startsWith(variables('NextUri'),'_api/web'))",
              "actions": {
                "Site_Read": {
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
                      "parameters/uri": "@variables('NextUri')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Site_Count": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Site_Read": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 2
                  }
                },
                "Site_Outcome": {
                  "runAfter": {
                    "Site_Count": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@equals(actions('Site_Read')?['status'],'Succeeded')",
                  "actions": {
                    "Site_Page": {
                      "type": "IncrementVariable",
                      "runAfter": {},
                      "inputs": {
                        "name": "PageNumber",
                        "value": 1
                      }
                    },
                    "Site_Save": {
                      "runAfter": {
                        "Site_Page": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(items('Site_Resources')?['key'],'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(body('Site_Read'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Site_Save_Error": {
                      "type": "AppendToArrayVariable",
                      "runAfter": {
                        "Site_Save": [
                          "Failed",
                          "TimedOut"
                        ]
                      },
                      "inputs": {
                        "name": "Errors",
                        "value": {
                          "resource": "@items('Site_Resources')?['key']",
                          "code": "SAVE_FAILED",
                          "utc": "@utcNow()",
                          "reason": "",
                          "statusCode": "@outputs('Site_Save')?['statusCode']",
                          "detail": "@take(string(coalesce(body('Site_Save'),actions('Site_Save')?['error'],'')),1500)"
                        }
                      }
                    },
                    "Site_End_After_Save_Error": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Site_Save_Error": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@string('')"
                      }
                    },
                    "Site_Catalog_Page": {
                      "runAfter": {
                        "Site_Save": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@equals(items('Site_Resources')?['key'],'lists')",
                      "actions": {
                        "Site_Catalog_Rows": {
                          "runAfter": {},
                          "type": "Foreach",
                          "foreach": "@coalesce(body('Site_Read')?['value'],variables('EmptyArray'))",
                          "actions": {
                            "Site_Append": {
                              "type": "AppendToArrayVariable",
                              "runAfter": {},
                              "inputs": {
                                "name": "ListCatalog",
                                "value": "@items('Site_Catalog_Rows')"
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
                        "actions": {}
                      }
                    },
                    "Site_Next": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Site_Catalog_Page": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@replace(coalesce(body('Site_Read')?['odata.nextLink'],body('Site_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Site_Record_Read_Error": {
                        "type": "AppendToArrayVariable",
                        "runAfter": {},
                        "inputs": {
                          "name": "Errors",
                          "value": {
                            "resource": "@items('Site_Resources')?['key']",
                            "code": "READ_FAILED",
                            "utc": "@utcNow()",
                            "reason": "",
                            "statusCode": "@outputs('Site_Read')?['statusCode']",
                            "detail": "@take(string(coalesce(body('Site_Read'),actions('Site_Read')?['error'],'')),1500)"
                          }
                        }
                      },
                      "Site_End_After_Read_Error": {
                        "type": "SetVariable",
                        "runAfter": {
                          "Site_Record_Read_Error": [
                            "Succeeded"
                          ]
                        },
                        "inputs": {
                          "name": "NextUri",
                          "value": "@string('')"
                        }
                      }
                    }
                  }
                }
              },
              "else": {
                "actions": {
                  "Site_Record_Not_Read": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@items('Site_Resources')?['key']",
                        "code": "NOT_READ",
                        "utc": "@utcNow()",
                        "reason": "@if(lessOrEquals(variables('RequestCount'),994),'UNSAFE_CONTINUATION_URL','REQUEST_BUDGET_REACHED')",
                        "statusCode": null,
                        "detail": ""
                      }
                    }
                  },
                  "Site_End_Not_Read": {
                    "type": "SetVariable",
                    "runAfter": {
                      "Site_Record_Not_Read": [
                        "Succeeded"
                      ]
                    },
                    "inputs": {
                      "name": "NextUri",
                      "value": "@string('')"
                    }
                  }
                }
              }
            }
          }
        },
        "Site_Complete": {
          "runAfter": {
            "Site_Pages": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "If",
          "expression": "@empty(variables('NextUri'))",
          "actions": {},
          "else": {
            "actions": {
              "Site_Record_Truncated": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@items('Site_Resources')?['key']",
                    "code": "PAGE_LIMIT",
                    "utc": "@utcNow()",
                    "reason": "100-page limit reached; later pages not read",
                    "statusCode": null,
                    "detail": ""
                  }
                }
              },
              "Site_End_Truncated": {
                "type": "SetVariable",
                "runAfter": {
                  "Site_Record_Truncated": [
                    "Succeeded"
                  ]
                },
                "inputs": {
                  "name": "NextUri",
                  "value": "@string('')"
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
    "Inspect_Lists": {
      "runAfter": {
        "Site_Resources": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Foreach",
      "foreach": "@variables('ListCatalog')",
      "actions": {
        "Fields_Start": {
          "type": "SetVariable",
          "runAfter": {},
          "inputs": {
            "name": "NextUri",
            "value": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/fields?$select=*,SchemaXml&$top=200')"
          }
        },
        "Fields_Reset_Page": {
          "type": "SetVariable",
          "runAfter": {
            "Fields_Start": [
              "Succeeded"
            ]
          },
          "inputs": {
            "name": "PageNumber",
            "value": 0
          }
        },
        "Fields_Pages": {
          "type": "Until",
          "runAfter": {
            "Fields_Reset_Page": [
              "Succeeded"
            ]
          },
          "expression": "@empty(variables('NextUri'))",
          "limit": {
            "count": 100,
            "timeout": "PT1H"
          },
          "actions": {
            "Fields_Guard": {
              "runAfter": {},
              "type": "If",
              "expression": "@and(lessOrEquals(variables('RequestCount'),994),startsWith(variables('NextUri'),'_api/web'))",
              "actions": {
                "Fields_Read": {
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
                      "parameters/uri": "@variables('NextUri')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Fields_Count": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Fields_Read": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 2
                  }
                },
                "Fields_Outcome": {
                  "runAfter": {
                    "Fields_Count": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@equals(actions('Fields_Read')?['status'],'Succeeded')",
                  "actions": {
                    "Fields_Page": {
                      "type": "IncrementVariable",
                      "runAfter": {},
                      "inputs": {
                        "name": "PageNumber",
                        "value": 1
                      }
                    },
                    "Fields_Save": {
                      "runAfter": {
                        "Fields_Page": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(concat(items('Inspect_Lists')?['Id'],'-fields'),'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(body('Fields_Read'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Fields_Save_Error": {
                      "type": "AppendToArrayVariable",
                      "runAfter": {
                        "Fields_Save": [
                          "Failed",
                          "TimedOut"
                        ]
                      },
                      "inputs": {
                        "name": "Errors",
                        "value": {
                          "resource": "@concat(items('Inspect_Lists')?['Id'],'-fields')",
                          "code": "SAVE_FAILED",
                          "utc": "@utcNow()",
                          "reason": "",
                          "statusCode": "@outputs('Fields_Save')?['statusCode']",
                          "detail": "@take(string(coalesce(body('Fields_Save'),actions('Fields_Save')?['error'],'')),1500)"
                        }
                      }
                    },
                    "Fields_End_After_Save_Error": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Fields_Save_Error": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@string('')"
                      }
                    },
                    "Fields_Next": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Fields_Save": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@replace(coalesce(body('Fields_Read')?['odata.nextLink'],body('Fields_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Fields_Record_Read_Error": {
                        "type": "AppendToArrayVariable",
                        "runAfter": {},
                        "inputs": {
                          "name": "Errors",
                          "value": {
                            "resource": "@concat(items('Inspect_Lists')?['Id'],'-fields')",
                            "code": "READ_FAILED",
                            "utc": "@utcNow()",
                            "reason": "",
                            "statusCode": "@outputs('Fields_Read')?['statusCode']",
                            "detail": "@take(string(coalesce(body('Fields_Read'),actions('Fields_Read')?['error'],'')),1500)"
                          }
                        }
                      },
                      "Fields_End_After_Read_Error": {
                        "type": "SetVariable",
                        "runAfter": {
                          "Fields_Record_Read_Error": [
                            "Succeeded"
                          ]
                        },
                        "inputs": {
                          "name": "NextUri",
                          "value": "@string('')"
                        }
                      }
                    }
                  }
                }
              },
              "else": {
                "actions": {
                  "Fields_Record_Not_Read": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@concat(items('Inspect_Lists')?['Id'],'-fields')",
                        "code": "NOT_READ",
                        "utc": "@utcNow()",
                        "reason": "@if(lessOrEquals(variables('RequestCount'),994),'UNSAFE_CONTINUATION_URL','REQUEST_BUDGET_REACHED')",
                        "statusCode": null,
                        "detail": ""
                      }
                    }
                  },
                  "Fields_End_Not_Read": {
                    "type": "SetVariable",
                    "runAfter": {
                      "Fields_Record_Not_Read": [
                        "Succeeded"
                      ]
                    },
                    "inputs": {
                      "name": "NextUri",
                      "value": "@string('')"
                    }
                  }
                }
              }
            }
          }
        },
        "Fields_Complete": {
          "runAfter": {
            "Fields_Pages": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "If",
          "expression": "@empty(variables('NextUri'))",
          "actions": {},
          "else": {
            "actions": {
              "Fields_Record_Truncated": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat(items('Inspect_Lists')?['Id'],'-fields')",
                    "code": "PAGE_LIMIT",
                    "utc": "@utcNow()",
                    "reason": "100-page limit reached; later pages not read",
                    "statusCode": null,
                    "detail": ""
                  }
                }
              },
              "Fields_End_Truncated": {
                "type": "SetVariable",
                "runAfter": {
                  "Fields_Record_Truncated": [
                    "Succeeded"
                  ]
                },
                "inputs": {
                  "name": "NextUri",
                  "value": "@string('')"
                }
              }
            }
          }
        },
        "Records": {
          "runAfter": {
            "Fields_Complete": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "If",
          "expression": "@and(equals(items('Inspect_Lists')?['Hidden'],false),not(equals(items('Inspect_Lists')?['BaseTemplate'],112)),not(equals(toLower(coalesce(items('Inspect_Lists')?['RootFolder']?['ServerRelativeUrl'],'')),'/sites/houstonoperationserp/erp staging')))",
          "actions": {
            "Items_Start": {
              "type": "SetVariable",
              "runAfter": {},
              "inputs": {
                "name": "NextUri",
                "value": "@if(equals(items('Inspect_Lists')?['BaseType'],1),concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items?$select=*,File/Length,File/UniqueId,File/ServerRelativeUrl,File/TimeLastModified,Folder/ServerRelativeUrl&$expand=File,Folder&$orderby=Id asc&$top=500'),concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items?$select=*&$orderby=Id asc&$top=500'))"
              }
            },
            "Items_Reset_Page": {
              "type": "SetVariable",
              "runAfter": {
                "Items_Start": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "PageNumber",
                "value": 0
              }
            },
            "Items_Pages": {
              "type": "Until",
              "runAfter": {
                "Items_Reset_Page": [
                  "Succeeded"
                ]
              },
              "expression": "@empty(variables('NextUri'))",
              "limit": {
                "count": 100,
                "timeout": "PT1H"
              },
              "actions": {
                "Items_Guard": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@and(lessOrEquals(variables('RequestCount'),994),startsWith(variables('NextUri'),'_api/web'))",
                  "actions": {
                    "Items_Read": {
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
                          "parameters/uri": "@variables('NextUri')",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Items_Count": {
                      "type": "IncrementVariable",
                      "runAfter": {
                        "Items_Read": [
                          "Succeeded",
                          "Failed",
                          "TimedOut"
                        ]
                      },
                      "inputs": {
                        "name": "RequestCount",
                        "value": 2
                      }
                    },
                    "Items_Outcome": {
                      "runAfter": {
                        "Items_Count": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@equals(actions('Items_Read')?['status'],'Succeeded')",
                      "actions": {
                        "Items_Page": {
                          "type": "IncrementVariable",
                          "runAfter": {},
                          "inputs": {
                            "name": "PageNumber",
                            "value": 1
                          }
                        },
                        "Items_Save": {
                          "runAfter": {
                            "Items_Page": [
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
                              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(concat(items('Inspect_Lists')?['Id'],'-items'),'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                              "parameters/headers": {
                                "Accept": "application/json;odata=nometadata",
                                "Content-Type": "application/json;odata=nometadata"
                              },
                              "parameters/body": "@string(body('Items_Read'))"
                            },
                            "authentication": "@parameters('$authentication')"
                          }
                        },
                        "Items_Save_Error": {
                          "type": "AppendToArrayVariable",
                          "runAfter": {
                            "Items_Save": [
                              "Failed",
                              "TimedOut"
                            ]
                          },
                          "inputs": {
                            "name": "Errors",
                            "value": {
                              "resource": "@concat(items('Inspect_Lists')?['Id'],'-items')",
                              "code": "SAVE_FAILED",
                              "utc": "@utcNow()",
                              "reason": "",
                              "statusCode": "@outputs('Items_Save')?['statusCode']",
                              "detail": "@take(string(coalesce(body('Items_Save'),actions('Items_Save')?['error'],'')),1500)"
                            }
                          }
                        },
                        "Items_End_After_Save_Error": {
                          "type": "SetVariable",
                          "runAfter": {
                            "Items_Save_Error": [
                              "Succeeded"
                            ]
                          },
                          "inputs": {
                            "name": "NextUri",
                            "value": "@string('')"
                          }
                        },
                        "Items_Next": {
                          "type": "SetVariable",
                          "runAfter": {
                            "Items_Save": [
                              "Succeeded"
                            ]
                          },
                          "inputs": {
                            "name": "NextUri",
                            "value": "@replace(coalesce(body('Items_Read')?['odata.nextLink'],body('Items_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
                          }
                        }
                      },
                      "else": {
                        "actions": {
                          "Items_Record_Read_Error": {
                            "type": "AppendToArrayVariable",
                            "runAfter": {},
                            "inputs": {
                              "name": "Errors",
                              "value": {
                                "resource": "@concat(items('Inspect_Lists')?['Id'],'-items')",
                                "code": "READ_FAILED",
                                "utc": "@utcNow()",
                                "reason": "",
                                "statusCode": "@outputs('Items_Read')?['statusCode']",
                                "detail": "@take(string(coalesce(body('Items_Read'),actions('Items_Read')?['error'],'')),1500)"
                              }
                            }
                          },
                          "Items_End_After_Read_Error": {
                            "type": "SetVariable",
                            "runAfter": {
                              "Items_Record_Read_Error": [
                                "Succeeded"
                              ]
                            },
                            "inputs": {
                              "name": "NextUri",
                              "value": "@string('')"
                            }
                          }
                        }
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Items_Record_Not_Read": {
                        "type": "AppendToArrayVariable",
                        "runAfter": {},
                        "inputs": {
                          "name": "Errors",
                          "value": {
                            "resource": "@concat(items('Inspect_Lists')?['Id'],'-items')",
                            "code": "NOT_READ",
                            "utc": "@utcNow()",
                            "reason": "@if(lessOrEquals(variables('RequestCount'),994),'UNSAFE_CONTINUATION_URL','REQUEST_BUDGET_REACHED')",
                            "statusCode": null,
                            "detail": ""
                          }
                        }
                      },
                      "Items_End_Not_Read": {
                        "type": "SetVariable",
                        "runAfter": {
                          "Items_Record_Not_Read": [
                            "Succeeded"
                          ]
                        },
                        "inputs": {
                          "name": "NextUri",
                          "value": "@string('')"
                        }
                      }
                    }
                  }
                }
              }
            },
            "Items_Complete": {
              "runAfter": {
                "Items_Pages": [
                  "Succeeded",
                  "Failed",
                  "TimedOut",
                  "Skipped"
                ]
              },
              "type": "If",
              "expression": "@empty(variables('NextUri'))",
              "actions": {},
              "else": {
                "actions": {
                  "Items_Record_Truncated": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@concat(items('Inspect_Lists')?['Id'],'-items')",
                        "code": "PAGE_LIMIT",
                        "utc": "@utcNow()",
                        "reason": "100-page limit reached; later pages not read",
                        "statusCode": null,
                        "detail": ""
                      }
                    }
                  },
                  "Items_End_Truncated": {
                    "type": "SetVariable",
                    "runAfter": {
                      "Items_Record_Truncated": [
                        "Succeeded"
                      ]
                    },
                    "inputs": {
                      "name": "NextUri",
                      "value": "@string('')"
                    }
                  }
                }
              }
            }
          },
          "else": {
            "actions": {}
          }
        },
        "Probe": {
          "runAfter": {
            "Records": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "If",
          "expression": "@and(equals(items('Inspect_Lists')?['Hidden'],false),equals(items('Inspect_Lists')?['BaseTemplate'],100),lessOrEquals(variables('RequestCount'),991))",
          "actions": {
            "Probe_Reset": {
              "type": "SetVariable",
              "runAfter": {},
              "inputs": {
                "name": "ProbeId",
                "value": "@string('')"
              }
            },
            "Probe_Reset_Steps": {
              "type": "SetVariable",
              "runAfter": {
                "Probe_Reset": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "ProbeSteps",
                "value": []
              }
            },
            "Probe_Create": {
              "runAfter": {
                "Probe_Reset_Steps": [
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
                  "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items')",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": {
                    "Title": "@concat('DIAG-PROBE-',outputs('Run_Id'))"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Probe_Create_Log": {
              "type": "AppendToArrayVariable",
              "runAfter": {
                "Probe_Create": [
                  "Succeeded",
                  "Failed",
                  "TimedOut"
                ]
              },
              "inputs": {
                "name": "ProbeSteps",
                "value": {
                  "step": "create",
                  "status": "@actions('Probe_Create')?['status']",
                  "statusCode": "@outputs('Probe_Create')?['statusCode']",
                  "detail": "@if(equals(actions('Probe_Create')?['status'],'Succeeded'),'',take(string(coalesce(body('Probe_Create'),actions('Probe_Create')?['error'],'')),1500))",
                  "itemId": "@if(equals(actions('Probe_Create')?['status'],'Succeeded'),body('Probe_Create')?['Id'],null)"
                }
              }
            },
            "Probe_Count": {
              "type": "IncrementVariable",
              "runAfter": {
                "Probe_Create_Log": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "RequestCount",
                "value": 1
              }
            },
            "Probe_Created": {
              "runAfter": {
                "Probe_Count": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(actions('Probe_Create')?['status'],'Succeeded')",
              "actions": {
                "Probe_Keep_Id": {
                  "type": "SetVariable",
                  "runAfter": {},
                  "inputs": {
                    "name": "ProbeId",
                    "value": "@string(body('Probe_Create')?['Id'])"
                  }
                },
                "Probe_Read": {
                  "runAfter": {
                    "Probe_Keep_Id": [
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
                      "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items(',variables('ProbeId'),')?$select=Id,Title')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Probe_Read_Log": {
                  "type": "AppendToArrayVariable",
                  "runAfter": {
                    "Probe_Read": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "ProbeSteps",
                    "value": {
                      "step": "read",
                      "status": "@actions('Probe_Read')?['status']",
                      "statusCode": "@outputs('Probe_Read')?['statusCode']",
                      "detail": "@if(equals(actions('Probe_Read')?['status'],'Succeeded'),'',take(string(coalesce(body('Probe_Read'),actions('Probe_Read')?['error'],'')),1500))",
                      "title": "@if(equals(actions('Probe_Read')?['status'],'Succeeded'),body('Probe_Read')?['Title'],'')"
                    }
                  }
                },
                "Probe_Update": {
                  "runAfter": {
                    "Probe_Read_Log": [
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
                      "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items(',variables('ProbeId'),')')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": {
                        "Title": "@concat('DIAG-PROBE-UPDATED-',outputs('Run_Id'))"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Probe_Update_Log": {
                  "type": "AppendToArrayVariable",
                  "runAfter": {
                    "Probe_Update": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "ProbeSteps",
                    "value": {
                      "step": "update",
                      "status": "@actions('Probe_Update')?['status']",
                      "statusCode": "@outputs('Probe_Update')?['statusCode']",
                      "detail": "@if(equals(actions('Probe_Update')?['status'],'Succeeded'),'',take(string(coalesce(body('Probe_Update'),actions('Probe_Update')?['error'],'')),1500))"
                    }
                  }
                },
                "Probe_Recycle": {
                  "runAfter": {
                    "Probe_Update_Log": [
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
                      "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items(',variables('ProbeId'),')/recycle()')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Probe_Recycle_Log": {
                  "type": "AppendToArrayVariable",
                  "runAfter": {
                    "Probe_Recycle": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "ProbeSteps",
                    "value": {
                      "step": "recycle",
                      "status": "@actions('Probe_Recycle')?['status']",
                      "statusCode": "@outputs('Probe_Recycle')?['statusCode']",
                      "detail": "@if(equals(actions('Probe_Recycle')?['status'],'Succeeded'),'',take(string(coalesce(body('Probe_Recycle'),actions('Probe_Recycle')?['error'],'')),1500))"
                    }
                  }
                },
                "Probe_Count_Rest": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Probe_Recycle_Log": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 3
                  }
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Probe_Record": {
              "type": "AppendToArrayVariable",
              "runAfter": {
                "Probe_Created": [
                  "Succeeded",
                  "Failed",
                  "TimedOut",
                  "Skipped"
                ]
              },
              "inputs": {
                "name": "ProbeResults",
                "value": {
                  "listId": "@items('Inspect_Lists')?['Id']",
                  "list": "@items('Inspect_Lists')?['Title']",
                  "utc": "@utcNow()",
                  "steps": "@variables('ProbeSteps')"
                }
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
    "Inspect_Sources": {
      "runAfter": {
        "Inspect_Lists": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Foreach",
      "foreach": "@if(equals(outputs('Part'),'ERP'),variables('EmptyArray'),body('Selected_Sources'))",
      "actions": {
        "Source_Meta_Guard": {
          "runAfter": {},
          "type": "If",
          "expression": "@lessOrEquals(add(variables('RequestCount'),mul(2,min(add(length(variables('TrackerFiles')),1),30))),994)",
          "actions": {
            "Source_Meta_Read": {
              "runAfter": {},
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "HttpRequest"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                  "parameters/method": "GET",
                  "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Sources')?['id'],''')?$select=Id,Title,BaseTemplate,Hidden,ItemCount,LastItemModifiedDate,RootFolder/ServerRelativeUrl&$expand=RootFolder')",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Source_Meta_Count": {
              "type": "IncrementVariable",
              "runAfter": {
                "Source_Meta_Read": [
                  "Succeeded",
                  "Failed",
                  "TimedOut"
                ]
              },
              "inputs": {
                "name": "RequestCount",
                "value": 2
              }
            },
            "Source_Meta_Outcome": {
              "runAfter": {
                "Source_Meta_Count": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(actions('Source_Meta_Read')?['status'],'Succeeded')",
              "actions": {
                "Source_Meta_Save": {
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
                      "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat('source-',items('Inspect_Sources')?['id'],'-list.json')}',overwrite=false)",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@string(body('Source_Meta_Read'))"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "else": {
                "actions": {
                  "Source_Meta_Error": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-list')",
                        "code": "READ_FAILED",
                        "utc": "@utcNow()",
                        "reason": "@items('Inspect_Sources')?['root']",
                        "statusCode": "@outputs('Source_Meta_Read')?['statusCode']",
                        "detail": "@take(string(coalesce(body('Source_Meta_Read'),actions('Source_Meta_Read')?['error'],'')),1500)"
                      }
                    }
                  }
                }
              }
            }
          },
          "else": {
            "actions": {
              "Source_Meta_Not_Read": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-list')",
                    "code": "NOT_READ",
                    "utc": "@utcNow()",
                    "reason": "REQUEST_BUDGET_REACHED",
                    "statusCode": null,
                    "detail": ""
                  }
                }
              }
            }
          }
        },
        "Source_Start": {
          "type": "SetVariable",
          "runAfter": {
            "Source_Meta_Guard": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "inputs": {
            "name": "NextUri",
            "value": "@concat('_api/web/lists(guid''',items('Inspect_Sources')?['id'],''')/items?$select=Id,UniqueId,FileRef,FileLeafRef,FSObjType,Modified,Created,Editor/Title,File/Length&$expand=Editor,File&$orderby=Id asc&$top=2000')"
          }
        },
        "Source_Reset_Page": {
          "type": "SetVariable",
          "runAfter": {
            "Source_Start": [
              "Succeeded"
            ]
          },
          "inputs": {
            "name": "PageNumber",
            "value": 0
          }
        },
        "Source_Pages": {
          "type": "Until",
          "runAfter": {
            "Source_Reset_Page": [
              "Succeeded"
            ]
          },
          "expression": "@empty(variables('NextUri'))",
          "limit": {
            "count": 100,
            "timeout": "PT1H"
          },
          "actions": {
            "Source_Guard": {
              "runAfter": {},
              "type": "If",
              "expression": "@and(lessOrEquals(add(variables('RequestCount'),mul(2,min(add(length(variables('TrackerFiles')),1),30))),994),startsWith(variables('NextUri'),'_api/web'))",
              "actions": {
                "Source_Read": {
                  "runAfter": {},
                  "type": "OpenApiConnection",
                  "inputs": {
                    "host": {
                      "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                      "connectionName": "shared_sharepointonline",
                      "operationId": "HttpRequest"
                    },
                    "parameters": {
                      "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                      "parameters/method": "GET",
                      "parameters/uri": "@variables('NextUri')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Source_Count": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Source_Read": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 2
                  }
                },
                "Source_Outcome": {
                  "runAfter": {
                    "Source_Count": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@equals(actions('Source_Read')?['status'],'Succeeded')",
                  "actions": {
                    "Source_Page": {
                      "type": "IncrementVariable",
                      "runAfter": {},
                      "inputs": {
                        "name": "PageNumber",
                        "value": 1
                      }
                    },
                    "Source_Save": {
                      "runAfter": {
                        "Source_Page": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(concat('source-',items('Inspect_Sources')?['id'],'-items'),'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(body('Source_Read'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Source_Save_Error": {
                      "type": "AppendToArrayVariable",
                      "runAfter": {
                        "Source_Save": [
                          "Failed",
                          "TimedOut"
                        ]
                      },
                      "inputs": {
                        "name": "Errors",
                        "value": {
                          "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-items')",
                          "code": "SAVE_FAILED",
                          "utc": "@utcNow()",
                          "reason": "",
                          "statusCode": "@outputs('Source_Save')?['statusCode']",
                          "detail": "@take(string(coalesce(body('Source_Save'),actions('Source_Save')?['error'],'')),1500)"
                        }
                      }
                    },
                    "Source_End_After_Save_Error": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Source_Save_Error": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@string('')"
                      }
                    },
                    "Source_Trackers": {
                      "runAfter": {
                        "Source_Save": [
                          "Succeeded"
                        ]
                      },
                      "type": "Query",
                      "inputs": {
                        "from": "@coalesce(body('Source_Read')?['value'],variables('EmptyArray'))",
                        "where": "@and(equals(string(item()?['FSObjType']),'0'),startsWith(toLower(coalesce(item()?['FileLeafRef'],'')),'po tracker'),endsWith(toLower(coalesce(item()?['FileLeafRef'],'')),'.xlsx'))"
                      }
                    },
                    "Source_Tracker_Rows": {
                      "runAfter": {
                        "Source_Trackers": [
                          "Succeeded"
                        ]
                      },
                      "type": "Foreach",
                      "foreach": "@body('Source_Trackers')",
                      "actions": {
                        "Source_Tracker_Append": {
                          "type": "AppendToArrayVariable",
                          "runAfter": {},
                          "inputs": {
                            "name": "TrackerFiles",
                            "value": "@items('Source_Tracker_Rows')"
                          }
                        }
                      },
                      "runtimeConfiguration": {
                        "concurrency": {
                          "repetitions": 1
                        }
                      }
                    },
                    "Source_Next": {
                      "type": "SetVariable",
                      "runAfter": {
                        "Source_Tracker_Rows": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@replace(coalesce(body('Source_Read')?['odata.nextLink'],body('Source_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/','')"
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Source_Record_Read_Error": {
                        "type": "AppendToArrayVariable",
                        "runAfter": {},
                        "inputs": {
                          "name": "Errors",
                          "value": {
                            "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-items')",
                            "code": "READ_FAILED",
                            "utc": "@utcNow()",
                            "reason": "",
                            "statusCode": "@outputs('Source_Read')?['statusCode']",
                            "detail": "@take(string(coalesce(body('Source_Read'),actions('Source_Read')?['error'],'')),1500)"
                          }
                        }
                      },
                      "Source_End_After_Read_Error": {
                        "type": "SetVariable",
                        "runAfter": {
                          "Source_Record_Read_Error": [
                            "Succeeded"
                          ]
                        },
                        "inputs": {
                          "name": "NextUri",
                          "value": "@string('')"
                        }
                      }
                    }
                  }
                }
              },
              "else": {
                "actions": {
                  "Source_Record_Not_Read": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-items')",
                        "code": "NOT_READ",
                        "utc": "@utcNow()",
                        "reason": "@if(lessOrEquals(add(variables('RequestCount'),mul(2,min(add(length(variables('TrackerFiles')),1),30))),994),'UNSAFE_CONTINUATION_URL','REQUEST_BUDGET_REACHED')",
                        "statusCode": null,
                        "detail": ""
                      }
                    }
                  },
                  "Source_End_Not_Read": {
                    "type": "SetVariable",
                    "runAfter": {
                      "Source_Record_Not_Read": [
                        "Succeeded"
                      ]
                    },
                    "inputs": {
                      "name": "NextUri",
                      "value": "@string('')"
                    }
                  }
                }
              }
            }
          }
        },
        "Source_Complete": {
          "runAfter": {
            "Source_Pages": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "If",
          "expression": "@empty(variables('NextUri'))",
          "actions": {},
          "else": {
            "actions": {
              "Source_Record_Truncated": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat('source-',items('Inspect_Sources')?['id'],'-items')",
                    "code": "PAGE_LIMIT",
                    "utc": "@utcNow()",
                    "reason": "100-page limit reached; later pages not read",
                    "statusCode": null,
                    "detail": ""
                  }
                }
              },
              "Source_End_Truncated": {
                "type": "SetVariable",
                "runAfter": {
                  "Source_Record_Truncated": [
                    "Succeeded"
                  ]
                },
                "inputs": {
                  "name": "NextUri",
                  "value": "@string('')"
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
    "Write_Trackers": {
      "runAfter": {
        "Inspect_Sources": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='trackers.json',overwrite=false)",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": "@string(reverse(sort(variables('TrackerFiles'),'Modified')))"
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Inspect_Trackers": {
      "runAfter": {
        "Write_Trackers": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Foreach",
      "foreach": "@take(reverse(sort(variables('TrackerFiles'),'Modified')),30)",
      "actions": {
        "Tracker_Guard": {
          "runAfter": {},
          "type": "If",
          "expression": "@lessOrEquals(variables('RequestCount'),994)",
          "actions": {
            "Tracker_Read": {
              "runAfter": {},
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "GetFileContentByPath"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                  "inferContentType": false,
                  "path": "@replace(items('Inspect_Trackers')?['FileRef'],'/sites/SystemsIntegrationProjects','')"
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Tracker_Count": {
              "type": "IncrementVariable",
              "runAfter": {
                "Tracker_Read": [
                  "Succeeded",
                  "Failed",
                  "TimedOut"
                ]
              },
              "inputs": {
                "name": "RequestCount",
                "value": 2
              }
            },
            "Tracker_Outcome": {
              "runAfter": {
                "Tracker_Count": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(actions('Tracker_Read')?['status'],'Succeeded')",
              "actions": {
                "Tracker_Save": {
                  "runAfter": {},
                  "type": "OpenApiConnection",
                  "inputs": {
                    "host": {
                      "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                      "connectionName": "shared_sharepointonline",
                      "operationId": "CreateFile"
                    },
                    "parameters": {
                      "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                      "folderPath": "@replace(outputs('Export_Folder'),'/sites/HoustonOperationsERP','')",
                      "name": "@concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']),'.xlsx')",
                      "body": "@base64ToBinary(body('Tracker_Read')?['$content'])"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Tracker_Save_Error": {
                  "type": "AppendToArrayVariable",
                  "runAfter": {
                    "Tracker_Save": [
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "inputs": {
                    "name": "Errors",
                    "value": {
                      "resource": "@concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']))",
                      "code": "SAVE_FAILED",
                      "utc": "@utcNow()",
                      "reason": "",
                      "statusCode": "@outputs('Tracker_Save')?['statusCode']",
                      "detail": "@take(string(coalesce(body('Tracker_Save'),actions('Tracker_Save')?['error'],'')),1500)"
                    }
                  }
                }
              },
              "else": {
                "actions": {
                  "Tracker_Read_Error": {
                    "type": "AppendToArrayVariable",
                    "runAfter": {},
                    "inputs": {
                      "name": "Errors",
                      "value": {
                        "resource": "@concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']))",
                        "code": "READ_FAILED",
                        "utc": "@utcNow()",
                        "reason": "@items('Inspect_Trackers')?['FileRef']",
                        "statusCode": "@outputs('Tracker_Read')?['statusCode']",
                        "detail": "@take(string(coalesce(body('Tracker_Read'),actions('Tracker_Read')?['error'],'')),1500)"
                      }
                    }
                  }
                }
              }
            }
          },
          "else": {
            "actions": {
              "Tracker_Not_Read": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']))",
                    "code": "NOT_READ",
                    "utc": "@utcNow()",
                    "reason": "REQUEST_BUDGET_REACHED",
                    "statusCode": null,
                    "detail": ""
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
    "Trackers_Over_Limit": {
      "runAfter": {
        "Inspect_Trackers": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "If",
      "expression": "@greater(length(variables('TrackerFiles')),30)",
      "actions": {
        "Trackers_Record_Limit": {
          "type": "AppendToArrayVariable",
          "runAfter": {},
          "inputs": {
            "name": "Errors",
            "value": {
              "resource": "trackers",
              "code": "NOT_READ",
              "utc": "@utcNow()",
              "reason": "@concat(string(sub(length(variables('TrackerFiles')),30)),' older PO Tracker file(s) beyond the 30-file limit; metadata is in trackers.json')",
              "statusCode": null,
              "detail": ""
            }
          }
        }
      },
      "else": {
        "actions": {}
      }
    },
    "Write_Probes": {
      "runAfter": {
        "Trackers_Over_Limit": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='probe-results.json',overwrite=false)",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": "@string(variables('ProbeResults'))"
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Write_Errors": {
      "runAfter": {
        "Write_Probes": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='errors.json',overwrite=false)",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": "@string(variables('Errors'))"
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Unread_Sources": {
      "runAfter": {
        "Write_Errors": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@if(equals(outputs('Part'),'ERP'),variables('EmptyArray'),body('Selected_Sources'))",
        "where": "@contains(string(variables('Errors')),concat('source-',item()?['id'],'-'))"
      }
    },
    "Unread_Source_Tokens": {
      "runAfter": {
        "Unread_Sources": [
          "Succeeded"
        ]
      },
      "type": "Select",
      "inputs": {
        "from": "@body('Unread_Sources')",
        "select": "@item()?['token']"
      }
    },
    "Completion": {
      "runAfter": {
        "Unread_Source_Tokens": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Compose",
      "inputs": {
        "schemaVersion": "ERP-HEALTH-CHECK-1",
        "runId": "@outputs('Run_Id')",
        "completedUtc": "@utcNow()",
        "status": "@if(empty(variables('Errors')),'COMPLETE','COMPLETE_WITH_ERRORS')",
        "errorCount": "@length(variables('Errors'))",
        "part": "@outputs('Part')",
        "requestedLibraries": "@body('Requested_Libraries')",
        "catalogListCount": "@length(variables('ListCatalog'))",
        "probeCount": "@length(variables('ProbeResults'))",
        "sourceLibraries": "@length(if(equals(outputs('Part'),'ERP'),variables('EmptyArray'),body('Selected_Sources')))",
        "resumeLibraries": "@join(body('Unread_Source_Tokens'),',')",
        "trackersFound": "@length(variables('TrackerFiles'))",
        "connectorRequestsWithoutRetries": "@variables('RequestCount')",
        "folder": "@outputs('Export_Folder')"
      }
    },
    "Write_Complete": {
      "runAfter": {
        "Completion": [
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='COMPLETE.json',overwrite=false)",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          },
          "parameters/body": "@string(outputs('Completion'))"
        },
        "authentication": "@parameters('$authentication')"
      }
    }
  }
}
'@
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $work "build.py"), $code, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $work "contract.json"), $contract, $utf8)
    $output = Join-Path $OutputDirectory "ERP_Health_Check_v1.1.2.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Health check ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Health Check. Select your existing SharePoint connection."
    Write-Host "Run manually. Output: ERP Staging / ERP-Health-<timestamp>-<run>."
    Write-Host "Download that folder and analyze: python -m tools.diag health <folder or ZIP>"
}
finally {
    Remove-Item -LiteralPath (Join-Path $work "build.py") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $work "contract.json") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
