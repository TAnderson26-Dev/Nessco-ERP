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
NAME='ERP Site Inventory'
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

build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')))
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
              "default": "SCHEMA",
              "title": "Mode: SCHEMA, PAGES or RECORDS"
            },
            "text_1": {
              "type": "string",
              "default": "",
              "title": "RECORDS only: list titles, comma-separated (blank = all)"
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
      "inputs": "@concat('ERP-Inventory-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),'-',workflow()?['run']?['name'])"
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
    "Mode": {
      "runAfter": {
        "Export_Folder": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@if(empty(trim(coalesce(triggerBody()?['text'],''))),'SCHEMA',toUpper(trim(coalesce(triggerBody()?['text'],''))))"
    },
    "Requested_Input": {
      "runAfter": {
        "Mode": [
          "Succeeded"
        ]
      },
      "type": "Select",
      "inputs": {
        "from": "@split(coalesce(triggerBody()?['text_1'],''),',')",
        "select": "@toLower(trim(item()))"
      }
    },
    "Requested_Names": {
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
    "Check_Mode": {
      "runAfter": {
        "Requested_Names": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@contains(createArray('SCHEMA','PAGES','RECORDS'),outputs('Mode'))",
      "actions": {},
      "else": {
        "actions": {
          "Mode_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('INVENTORY STOP: ','Mode ',outputs('Mode'),' is not SCHEMA, PAGES or RECORDS. Nothing was read or written.'))"
          }
        }
      }
    },
    "Check_List_Filter": {
      "runAfter": {
        "Check_Mode": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@or(equals(outputs('Mode'),'RECORDS'),empty(body('Requested_Names')))",
      "actions": {},
      "else": {
        "actions": {
          "List_Filter_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('INVENTORY STOP: ','A list filter applies only to RECORDS mode. Nothing was read or written.'))"
          }
        }
      }
    },
    "Initialize_RequestCount": {
      "type": "InitializeVariable",
      "runAfter": {
        "Check_List_Filter": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "RequestCount",
            "type": "integer",
            "value": 4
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
    "Initialize_ViewCatalog": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ListCatalog": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "ViewCatalog",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_RecordEstimate": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_ViewCatalog": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "RecordEstimate",
            "type": "integer",
            "value": 0
          }
        ]
      }
    },
    "Create_Export_Folder": {
      "runAfter": {
        "Initialize_RecordEstimate": [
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
    "Inventory_Contract": {
      "runAfter": {
        "Create_Export_Folder": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": {
        "schemaVersion": "ERP-SITE-INVENTORY-1",
        "version": "1.1.0",
        "site": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
        "runId": "@outputs('Run_Id')",
        "startedUtc": "@utcNow()",
        "mode": "@outputs('Mode')",
        "requestedLists": "@body('Requested_Names')",
        "schema": "SCHEMA and PAGES: fields, views, view fields and content types of every list, including hidden lists. RECORDS: list catalog only.",
        "records": "SCHEMA: none. PAGES: Site Pages only. RECORDS: the named visible lists, or every visible non-user-information list when none are named.",
        "permissions": "Inheritance flags only. No ACLs, role assignments or membership.",
        "excluded": [
          "Document/attachment bytes",
          "Version history",
          "Hidden/system list records",
          "External sites",
          "Power Automate definitions",
          "Tenant administration"
        ],
        "navigation": "Top-level nodes and two child levels; deeper navigation is not traversed.",
        "budget": "1000 connector requests per run, excluding retries; record reads are estimated from ItemCount and refused before reading if they cannot fit.",
        "consistency": "Sequential read, not a transactionally consistent snapshot.",
        "completion": "Only COMPLETE.json indicates all requested reads succeeded.",
        "privacy": "Business records may be sensitive; folder inherits ERP Staging access."
      }
    },
    "Write_Start": {
      "runAfter": {
        "Inventory_Contract": [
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
          "parameters/body": "@string(outputs('Inventory_Contract'))"
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Site_Resources": {
      "runAfter": {
        "Write_Start": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": [
        {
          "key": "site",
          "uri": "_api/web?$select=Id,Title,Description,Url,ServerRelativeUrl,HasUniqueRoleAssignments"
        },
        {
          "key": "root-folder",
          "uri": "_api/web/RootFolder?$select=ServerRelativeUrl,WelcomePage"
        },
        {
          "key": "theme",
          "uri": "_api/web/ThemeInfo"
        },
        {
          "key": "quick-launch",
          "uri": "_api/web/Navigation/QuickLaunch?$expand=Children/Children"
        },
        {
          "key": "top-navigation",
          "uri": "_api/web/Navigation/TopNavigationBar?$expand=Children/Children"
        },
        {
          "key": "lists",
          "uri": "_api/web/lists?$select=*,HasUniqueRoleAssignments,RootFolder/ServerRelativeUrl&$expand=RootFolder&$top=200"
        }
      ],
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
          "expression": "@equals(variables('NextUri'),'')",
          "limit": {
            "count": 100,
            "timeout": "PT1H"
          },
          "actions": {
            "Site_Check_Budget": {
              "runAfter": {},
              "type": "If",
              "expression": "@lessOrEquals(variables('RequestCount'),996)",
              "actions": {},
              "else": {
                "actions": {
                  "Site_Budget_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('INVENTORY STOP: 1000-connector-request safety limit reached; partial export retained.')"
                  }
                }
              }
            },
            "Site_Check_Uri": {
              "runAfter": {
                "Site_Check_Budget": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@startsWith(variables('NextUri'),'_api/web')",
              "actions": {},
              "else": {
                "actions": {
                  "Site_Uri_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('INVENTORY STOP: Unexpected continuation URL; partial export retained.')"
                  }
                }
              }
            },
            "Site_Read": {
              "runAfter": {
                "Site_Check_Uri": [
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
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "RequestCount",
                "value": 2
              }
            },
            "Site_Page": {
              "type": "IncrementVariable",
              "runAfter": {
                "Site_Count": [
                  "Succeeded"
                ]
              },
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
            "Site_Catalog": {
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
                  "foreach": "@body('Site_Read')?['value']",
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
                "Site_Catalog": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "NextUri",
                "value": "@replace(coalesce(body('Site_Read')?['odata.nextLink'],body('Site_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
              }
            }
          }
        },
        "Site_Complete": {
          "runAfter": {
            "Site_Pages": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@empty(variables('NextUri'))",
          "actions": {},
          "else": {
            "actions": {
              "Site_Truncated": {
                "runAfter": {},
                "type": "Compose",
                "inputs": "@int('INVENTORY STOP: 100-page resource limit reached; export is incomplete.')"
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
    "Eligible_Lists": {
      "runAfter": {
        "Site_Resources": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@variables('ListCatalog')",
        "where": "@and(equals(item()?['Hidden'],false),not(equals(item()?['BaseTemplate'],112)))"
      }
    },
    "Eligible_Titles": {
      "runAfter": {
        "Eligible_Lists": [
          "Succeeded"
        ]
      },
      "type": "Select",
      "inputs": {
        "from": "@body('Eligible_Lists')",
        "select": "@toLower(item()?['Title'])"
      }
    },
    "Unknown_Lists": {
      "runAfter": {
        "Eligible_Titles": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Requested_Names')",
        "where": "@not(contains(body('Eligible_Titles'),item()))"
      }
    },
    "Check_Requested_Lists": {
      "runAfter": {
        "Unknown_Lists": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Unknown_Lists'))",
      "actions": {},
      "else": {
        "actions": {
          "Unknown_Lists_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('INVENTORY STOP: ','Not found, hidden or not exportable: ',join(body('Unknown_Lists'),', '),'. Check the list titles.'))"
          }
        }
      }
    },
    "Record_Targets": {
      "runAfter": {
        "Check_Requested_Lists": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Eligible_Lists')",
        "where": "@or(and(equals(outputs('Mode'),'PAGES'),equals(item()?['BaseTemplate'],119)),and(equals(outputs('Mode'),'RECORDS'),or(empty(body('Requested_Names')),contains(body('Requested_Names'),toLower(item()?['Title'])))))"
      }
    },
    "Oversize_Lists": {
      "runAfter": {
        "Record_Targets": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Record_Targets')",
        "where": "@greater(coalesce(item()?['ItemCount'],0),19800)"
      }
    },
    "Oversize_Titles": {
      "runAfter": {
        "Oversize_Lists": [
          "Succeeded"
        ]
      },
      "type": "Select",
      "inputs": {
        "from": "@body('Oversize_Lists')",
        "select": "@item()?['Title']"
      }
    },
    "Check_List_Size": {
      "runAfter": {
        "Oversize_Titles": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Oversize_Titles'))",
      "actions": {},
      "else": {
        "actions": {
          "Oversize_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('INVENTORY STOP: ','More than 19800 items (100-page limit): ',join(body('Oversize_Titles'),', ')))"
          }
        }
      }
    },
    "Schema_Phase": {
      "runAfter": {
        "Check_List_Size": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(equals(outputs('Mode'),'RECORDS'))",
      "actions": {
        "Inspect_Lists": {
          "runAfter": {},
          "type": "Foreach",
          "foreach": "@variables('ListCatalog')",
          "actions": {
            "Reset_Views": {
              "type": "SetVariable",
              "runAfter": {},
              "inputs": {
                "name": "ViewCatalog",
                "value": []
              }
            },
            "List_Resources": {
              "runAfter": {
                "Reset_Views": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": [
                {
                  "key": "fields",
                  "uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/fields?$select=*,SchemaXml&$top=200')"
                },
                {
                  "key": "views",
                  "uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/views?$top=200')"
                },
                {
                  "key": "content-types",
                  "uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/ContentTypes?$top=200')"
                }
              ],
              "actions": {
                "List_Start": {
                  "type": "SetVariable",
                  "runAfter": {},
                  "inputs": {
                    "name": "NextUri",
                    "value": "@items('List_Resources')?['uri']"
                  }
                },
                "List_Reset_Page": {
                  "type": "SetVariable",
                  "runAfter": {
                    "List_Start": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "PageNumber",
                    "value": 0
                  }
                },
                "List_Pages": {
                  "type": "Until",
                  "runAfter": {
                    "List_Reset_Page": [
                      "Succeeded"
                    ]
                  },
                  "expression": "@equals(variables('NextUri'),'')",
                  "limit": {
                    "count": 100,
                    "timeout": "PT1H"
                  },
                  "actions": {
                    "List_Check_Budget": {
                      "runAfter": {},
                      "type": "If",
                      "expression": "@lessOrEquals(variables('RequestCount'),996)",
                      "actions": {},
                      "else": {
                        "actions": {
                          "List_Budget_Error": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('INVENTORY STOP: 1000-connector-request safety limit reached; partial export retained.')"
                          }
                        }
                      }
                    },
                    "List_Check_Uri": {
                      "runAfter": {
                        "List_Check_Budget": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@startsWith(variables('NextUri'),'_api/web')",
                      "actions": {},
                      "else": {
                        "actions": {
                          "List_Uri_Error": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('INVENTORY STOP: Unexpected continuation URL; partial export retained.')"
                          }
                        }
                      }
                    },
                    "List_Read": {
                      "runAfter": {
                        "List_Check_Uri": [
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
                          "parameters/uri": "@variables('NextUri')",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "List_Count": {
                      "type": "IncrementVariable",
                      "runAfter": {
                        "List_Read": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "RequestCount",
                        "value": 2
                      }
                    },
                    "List_Page": {
                      "type": "IncrementVariable",
                      "runAfter": {
                        "List_Count": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "PageNumber",
                        "value": 1
                      }
                    },
                    "List_Save": {
                      "runAfter": {
                        "List_Page": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(items('Inspect_Lists')?['Id'],'-',items('List_Resources')?['key'],'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(body('List_Read'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "List_Catalog": {
                      "runAfter": {
                        "List_Save": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@equals(items('List_Resources')?['key'],'views')",
                      "actions": {
                        "List_Catalog_Rows": {
                          "runAfter": {},
                          "type": "Foreach",
                          "foreach": "@body('List_Read')?['value']",
                          "actions": {
                            "List_Append": {
                              "type": "AppendToArrayVariable",
                              "runAfter": {},
                              "inputs": {
                                "name": "ViewCatalog",
                                "value": "@items('List_Catalog_Rows')"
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
                    "List_Next": {
                      "type": "SetVariable",
                      "runAfter": {
                        "List_Catalog": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "NextUri",
                        "value": "@replace(coalesce(body('List_Read')?['odata.nextLink'],body('List_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
                      }
                    }
                  }
                },
                "List_Complete": {
                  "runAfter": {
                    "List_Pages": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@empty(variables('NextUri'))",
                  "actions": {},
                  "else": {
                    "actions": {
                      "List_Truncated": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('INVENTORY STOP: 100-page resource limit reached; export is incomplete.')"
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
            "View_Fields": {
              "runAfter": {
                "List_Resources": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@variables('ViewCatalog')",
              "actions": {
                "Check_View_Budget": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@lessOrEquals(variables('RequestCount'),996)",
                  "actions": {},
                  "else": {
                    "actions": {
                      "View_Budget_Error": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('INVENTORY STOP: 1000-connector-request safety limit reached; partial export retained.')"
                      }
                    }
                  }
                },
                "Read_View_Fields": {
                  "runAfter": {
                    "Check_View_Budget": [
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
                      "parameters/uri": "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/views(guid''',items('View_Fields')?['Id'],''')/ViewFields')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Count_View_Requests": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Read_View_Fields": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 2
                  }
                },
                "Save_View_Fields": {
                  "runAfter": {
                    "Count_View_Requests": [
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
                      "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(items('Inspect_Lists')?['Id'],'-view-',items('View_Fields')?['Id'],'-fields.json')}',overwrite=false)",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@string(body('Read_View_Fields'))"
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
    "Estimate_Records": {
      "runAfter": {
        "Schema_Phase": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@body('Record_Targets')",
      "actions": {
        "Add_Estimate": {
          "type": "IncrementVariable",
          "runAfter": {},
          "inputs": {
            "name": "RecordEstimate",
            "value": "@mul(2,max(1,div(add(coalesce(items('Estimate_Records')?['ItemCount'],0),199),200)))"
          }
        }
      },
      "runtimeConfiguration": {
        "concurrency": {
          "repetitions": 1
        }
      }
    },
    "Check_Record_Budget": {
      "runAfter": {
        "Estimate_Records": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@lessOrEquals(add(add(variables('RequestCount'),variables('RecordEstimate')),2),996)",
      "actions": {},
      "else": {
        "actions": {
          "Record_Estimate_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int(concat('INVENTORY STOP: ','Records need about ',string(variables('RecordEstimate')),' requests; ',string(variables('RequestCount')),' already used of 1000. No records were read. Rerun in RECORDS mode naming fewer lists.'))"
          }
        }
      }
    },
    "Export_Records": {
      "runAfter": {
        "Check_Record_Budget": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@body('Record_Targets')",
      "actions": {
        "Record_Resources": {
          "runAfter": {},
          "type": "Foreach",
          "foreach": [
            {
              "key": "@concat(items('Export_Records')?['Id'],'-items')",
              "uri": "@if(equals(items('Export_Records')?['BaseType'],1),concat('_api/web/lists(guid''',items('Export_Records')?['Id'],''')/items?$select=*,HasUniqueRoleAssignments,File/Length,File/UniqueId,File/ServerRelativeUrl,Folder/ServerRelativeUrl&$expand=File,Folder&$orderby=Id asc&$top=200'),concat('_api/web/lists(guid''',items('Export_Records')?['Id'],''')/items?$select=*,HasUniqueRoleAssignments&$orderby=Id asc&$top=200'))"
            }
          ],
          "actions": {
            "Record_Start": {
              "type": "SetVariable",
              "runAfter": {},
              "inputs": {
                "name": "NextUri",
                "value": "@items('Record_Resources')?['uri']"
              }
            },
            "Record_Reset_Page": {
              "type": "SetVariable",
              "runAfter": {
                "Record_Start": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "name": "PageNumber",
                "value": 0
              }
            },
            "Record_Pages": {
              "type": "Until",
              "runAfter": {
                "Record_Reset_Page": [
                  "Succeeded"
                ]
              },
              "expression": "@equals(variables('NextUri'),'')",
              "limit": {
                "count": 100,
                "timeout": "PT1H"
              },
              "actions": {
                "Record_Check_Budget": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@lessOrEquals(variables('RequestCount'),996)",
                  "actions": {},
                  "else": {
                    "actions": {
                      "Record_Budget_Error": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('INVENTORY STOP: 1000-connector-request safety limit reached; partial export retained.')"
                      }
                    }
                  }
                },
                "Record_Check_Uri": {
                  "runAfter": {
                    "Record_Check_Budget": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@startsWith(variables('NextUri'),'_api/web')",
                  "actions": {},
                  "else": {
                    "actions": {
                      "Record_Uri_Error": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('INVENTORY STOP: Unexpected continuation URL; partial export retained.')"
                      }
                    }
                  }
                },
                "Record_Read": {
                  "runAfter": {
                    "Record_Check_Uri": [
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
                      "parameters/uri": "@variables('NextUri')",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Record_Count": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Record_Read": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "RequestCount",
                    "value": 2
                  }
                },
                "Record_Page": {
                  "type": "IncrementVariable",
                  "runAfter": {
                    "Record_Count": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "PageNumber",
                    "value": 1
                  }
                },
                "Record_Save": {
                  "runAfter": {
                    "Record_Page": [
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
                      "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat(items('Record_Resources')?['key'],'-',string(variables('PageNumber')),'.json')}',overwrite=false)",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@string(body('Record_Read'))"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Record_Next": {
                  "type": "SetVariable",
                  "runAfter": {
                    "Record_Save": [
                      "Succeeded"
                    ]
                  },
                  "inputs": {
                    "name": "NextUri",
                    "value": "@replace(coalesce(body('Record_Read')?['odata.nextLink'],body('Record_Read')?['@odata.nextLink'],''),'https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP/','')"
                  }
                }
              }
            },
            "Record_Complete": {
              "runAfter": {
                "Record_Pages": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@empty(variables('NextUri'))",
              "actions": {},
              "else": {
                "actions": {
                  "Record_Truncated": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('INVENTORY STOP: 100-page resource limit reached; export is incomplete.')"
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
    "Completion": {
      "runAfter": {
        "Export_Records": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": {
        "schemaVersion": "ERP-SITE-INVENTORY-1",
        "version": "1.1.0",
        "runId": "@outputs('Run_Id')",
        "completedUtc": "@utcNow()",
        "mode": "@outputs('Mode')",
        "schemaExported": "@not(equals(outputs('Mode'),'RECORDS'))",
        "requestedLists": "@body('Requested_Names')",
        "catalogListCount": "@length(variables('ListCatalog'))",
        "recordListCount": "@length(body('Record_Targets'))",
        "recordRequestEstimate": "@variables('RecordEstimate')",
        "connectorRequestsWithoutRetries": "@variables('RequestCount')",
        "folder": "@outputs('Export_Folder')",
        "status": "COMPLETE"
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
    $output = Join-Path $OutputDirectory "ERP_Site_Inventory_v1.1.0.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Inventory ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Site Inventory. Select your existing SharePoint connection."
    Write-Host "Run manually once. Output: ERP Staging / ERP-Inventory-<timestamp>-<run>."
    Write-Host "Accept only a folder containing COMPLETE.json. Business records may be sensitive."
}
finally {
    Remove-Item -LiteralPath (Join-Path $work "build.py") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $work "contract.json") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
