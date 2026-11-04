param(
    [string]$StarterPackage,
    [string]$OutputDirectory = $PSScriptRoot,
    [string]$PythonPath
)
$ErrorActionPreference = "Stop"
if (-not $StarterPackage) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    $picker.Title = "Select an existing exported ERP flow ZIP with a SharePoint connection (read-only template)"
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
FM='shared_flowmanagement'
FM_API='/providers/Microsoft.PowerApps/apis/shared_flowmanagement'
NAME='ERP Flow Inventory'
DESCRIPTION='Manual, read-only Power Automate inventory: flows, state, connections, definitions (admin only).'
def build_package(starter, output, contract, *, name, description):
    """SharePoint connection comes from the starter export; the Power Automate Management connection
    reference is added in the same shape as the starter's, to be selected or created at import."""
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the starter export.")
    with zipfile.ZipFile(starter) as archive:
        names = [n for n in archive.namelist() if n.endswith("/definition.json")]
        if len(names) != 1:
            raise ValueError("Starter must contain one flow.")
        path = names[0]
        original_id = path.split("/")[-2]
        old = json.loads(archive.read(path).decode("utf-8-sig"))
        api = json.loads(archive.read(path.replace("definition.json", "apisMap.json")))
        connections = json.loads(archive.read(path.replace("definition.json", "connectionsMap.json")))
        manifest = json.loads(archive.read("manifest.json"))
    sp_api = manifest["resources"][api[SP]]
    sp_conn = manifest["resources"][connections[SP]]
    fm_api_id, fm_conn_id, identity = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    icon = sp_api["details"].get("iconUri", "").replace("sharepointonline", "flowmanagement")
    fm_api = copy.deepcopy(sp_api)
    fm_api.update(id=FM_API, name=FM, details={"displayName": "Power Automate Management", "iconUri": icon})
    fm_conn = copy.deepcopy(sp_conn)
    fm_conn.update(details={"displayName": "Power Automate Management", "iconUri": icon}, dependsOn=[fm_api_id])
    dependencies = [api[SP], connections[SP], fm_api_id, fm_conn_id]
    resource = copy.deepcopy(manifest["resources"][original_id])
    resource.update(suggestedCreationType="New", dependsOn=dependencies)
    resource["details"]["displayName"] = name
    manifest["resources"] = {identity: resource, api[SP]: sp_api, connections[SP]: sp_conn,
                             fm_api_id: fm_api, fm_conn_id: fm_conn}
    manifest["details"].update(displayName=name, description=description)
    sp_ref = copy.deepcopy(old["properties"]["connectionReferences"][SP])
    sp_ref["source"] = "Embedded"
    fm_ref = {"connectionName": "shared-flowmanagemen-" + str(uuid.uuid4()), "source": "Embedded",
              "id": FM_API, "tier": "NotSpecified", "apiName": "flowmanagement"}
    old["name"] = identity
    old["id"] = f"/providers/Microsoft.Flow/flows/{identity}"
    old["properties"].update(displayName=name, definition=contract,
                             connectionReferences={SP: sp_ref, FM: fm_ref})
    files = {
        "manifest.json": manifest,
        "Microsoft.Flow/flows/manifest.json": {"packageSchemaVersion": "1.0", "flowAssets": {"assetPaths": [identity]}},
        f"Microsoft.Flow/flows/{identity}/definition.json": old,
        f"Microsoft.Flow/flows/{identity}/apisMap.json": {SP: api[SP], FM: fm_api_id},
        f"Microsoft.Flow/flows/{identity}/connectionsMap.json": {SP: connections[SP], FM: fm_conn_id},
    }
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
        for member, value in files.items():
            out.writestr(member, json.dumps(value, indent=2))

build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')), name=NAME, description=DESCRIPTION)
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
    "Run_Id": {
      "runAfter": {},
      "type": "Compose",
      "inputs": "@concat('ERP-Flows-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),'-',workflow()?['run']?['name'])"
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
    "Initialize_Errors": {
      "type": "InitializeVariable",
      "runAfter": {
        "Export_Folder": [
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
    "Initialize_EmptyArray": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_Errors": [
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
    "Initialize_AdminDenied": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_EmptyArray": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "AdminDenied",
            "type": "boolean",
            "value": false
          }
        ]
      }
    },
    "Initialize_FlowCount": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_AdminDenied": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "FlowCount",
            "type": "integer",
            "value": 0
          }
        ]
      }
    },
    "Initialize_DefinitionCount": {
      "type": "InitializeVariable",
      "runAfter": {
        "Initialize_FlowCount": [
          "Succeeded"
        ]
      },
      "inputs": {
        "variables": [
          {
            "name": "DefinitionCount",
            "type": "integer",
            "value": 0
          }
        ]
      }
    },
    "Create_Export_Folder": {
      "runAfter": {
        "Initialize_DefinitionCount": [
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
        "schemaVersion": "ERP-FLOW-INVENTORY-1",
        "version": "1.0.1",
        "site": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
        "runId": "@outputs('Run_Id')",
        "startedUtc": "@utcNow()",
        "environment": "@workflow()?['tags']?['environmentName']",
        "operations": [
          "ListUserEnvironments",
          "ListMyFlows",
          "ListFlowsInEnvironment_V2",
          "AdminGetFlow"
        ],
        "scope": "Flows the run account created, in every environment it can see; tenant-wide flow list and full definitions only when the account is an environment admin.",
        "readOnly": "Power Automate Management read operations only; no flow is changed, started or stopped.",
        "completion": "COMPLETE.json status COMPLETE only when errors.json is empty."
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
    "List_Environments": {
      "runAfter": {
        "Write_Start": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "OpenApiConnection",
      "inputs": {
        "host": {
          "apiId": "/providers/Microsoft.PowerApps/apis/shared_flowmanagement",
          "connectionName": "shared_flowmanagement",
          "operationId": "ListUserEnvironments"
        },
        "parameters": {},
        "authentication": "@parameters('$authentication')"
      }
    },
    "List_Environments_Outcome": {
      "runAfter": {
        "List_Environments": [
          "Succeeded",
          "Failed",
          "TimedOut"
        ]
      },
      "type": "If",
      "expression": "@equals(actions('List_Environments')?['status'],'Succeeded')",
      "actions": {
        "List_Environments_Save": {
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
              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='environments.json',overwrite=false)",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": "@string(body('List_Environments'))"
            },
            "authentication": "@parameters('$authentication')"
          }
        }
      },
      "else": {
        "actions": {
          "List_Environments_Error": {
            "type": "AppendToArrayVariable",
            "runAfter": {},
            "inputs": {
              "name": "Errors",
              "value": {
                "resource": "environments",
                "code": "READ_FAILED",
                "utc": "@utcNow()",
                "statusCode": "@outputs('List_Environments')?['statusCode']",
                "detail": "@take(string(coalesce(body('List_Environments'),actions('List_Environments')?['error'],'')),1500)"
              }
            }
          }
        }
      }
    },
    "Each_Environment": {
      "runAfter": {
        "List_Environments_Outcome": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Foreach",
      "foreach": "@coalesce(body('List_Environments')?['value'],variables('EmptyArray'))",
      "actions": {
        "List_My_Flows": {
          "runAfter": {},
          "type": "OpenApiConnection",
          "inputs": {
            "host": {
              "apiId": "/providers/Microsoft.PowerApps/apis/shared_flowmanagement",
              "connectionName": "shared_flowmanagement",
              "operationId": "ListMyFlows"
            },
            "parameters": {
              "environmentName": "@items('Each_Environment')?['name']"
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "List_My_Flows_Outcome": {
          "runAfter": {
            "List_My_Flows": [
              "Succeeded",
              "Failed",
              "TimedOut"
            ]
          },
          "type": "If",
          "expression": "@equals(actions('List_My_Flows')?['status'],'Succeeded')",
          "actions": {
            "List_My_Flows_Save": {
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
                  "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat('flows-',items('Each_Environment')?['name'],'.json')}',overwrite=false)",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": "@string(body('List_My_Flows'))"
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          },
          "else": {
            "actions": {
              "List_My_Flows_Error": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat('flows-',items('Each_Environment')?['name'])",
                    "code": "READ_FAILED",
                    "utc": "@utcNow()",
                    "statusCode": "@outputs('List_My_Flows')?['statusCode']",
                    "detail": "@take(string(coalesce(body('List_My_Flows'),actions('List_My_Flows')?['error'],'')),1500)"
                  }
                }
              }
            }
          }
        },
        "List_Admin_Flows": {
          "runAfter": {
            "List_My_Flows_Outcome": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "OpenApiConnection",
          "inputs": {
            "host": {
              "apiId": "/providers/Microsoft.PowerApps/apis/shared_flowmanagement",
              "connectionName": "shared_flowmanagement",
              "operationId": "ListFlowsInEnvironment_V2"
            },
            "parameters": {
              "environmentName": "@items('Each_Environment')?['name']",
              "expandSuspensionInfo": true,
              "includeSoftDeletedFlows": true
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "List_Admin_Flows_Outcome": {
          "runAfter": {
            "List_Admin_Flows": [
              "Succeeded",
              "Failed",
              "TimedOut"
            ]
          },
          "type": "If",
          "expression": "@equals(actions('List_Admin_Flows')?['status'],'Succeeded')",
          "actions": {
            "List_Admin_Flows_Save": {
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
                  "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat('admin-flows-',items('Each_Environment')?['name'],'.json')}',overwrite=false)",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": "@string(body('List_Admin_Flows'))"
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          },
          "else": {
            "actions": {
              "List_Admin_Flows_Error": {
                "type": "AppendToArrayVariable",
                "runAfter": {},
                "inputs": {
                  "name": "Errors",
                  "value": {
                    "resource": "@concat('admin-flows-',items('Each_Environment')?['name'])",
                    "code": "ADMIN_LIST_NOT_AVAILABLE",
                    "utc": "@utcNow()",
                    "statusCode": "@outputs('List_Admin_Flows')?['statusCode']",
                    "detail": "@take(string(coalesce(body('List_Admin_Flows'),actions('List_Admin_Flows')?['error'],'')),1500)"
                  }
                }
              }
            }
          }
        },
        "Each_Flow": {
          "runAfter": {
            "List_Admin_Flows_Outcome": [
              "Succeeded",
              "Failed",
              "TimedOut",
              "Skipped"
            ]
          },
          "type": "Foreach",
          "foreach": "@coalesce(body('List_My_Flows')?['value'],variables('EmptyArray'))",
          "actions": {
            "Definition_Guard": {
              "runAfter": {},
              "type": "If",
              "expression": "@not(variables('AdminDenied'))",
              "actions": {
                "Get_Definition": {
                  "runAfter": {},
                  "type": "OpenApiConnection",
                  "inputs": {
                    "host": {
                      "apiId": "/providers/Microsoft.PowerApps/apis/shared_flowmanagement",
                      "connectionName": "shared_flowmanagement",
                      "operationId": "AdminGetFlow"
                    },
                    "parameters": {
                      "environmentName": "@items('Each_Environment')?['name']",
                      "flowName": "@items('Each_Flow')?['name']",
                      "includeFlowDefinition": true
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Get_Definition_Outcome": {
                  "runAfter": {
                    "Get_Definition": [
                      "Succeeded",
                      "Failed",
                      "TimedOut"
                    ]
                  },
                  "type": "If",
                  "expression": "@equals(actions('Get_Definition')?['status'],'Succeeded')",
                  "actions": {
                    "Get_Definition_Save": {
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/Files/add(url='@{concat('definition-',items('Each_Flow')?['name'],'.json')}',overwrite=false)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(body('Get_Definition'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Count_Definition": {
                      "type": "IncrementVariable",
                      "runAfter": {
                        "Get_Definition_Save": [
                          "Succeeded"
                        ]
                      },
                      "inputs": {
                        "name": "DefinitionCount",
                        "value": 1
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Admin_Refused": {
                        "type": "SetVariable",
                        "runAfter": {},
                        "inputs": {
                          "name": "AdminDenied",
                          "value": true
                        }
                      },
                      "Admin_Refused_Error": {
                        "type": "AppendToArrayVariable",
                        "runAfter": {
                          "Admin_Refused": [
                            "Succeeded"
                          ]
                        },
                        "inputs": {
                          "name": "Errors",
                          "value": {
                            "resource": "@concat('definition-',items('Each_Flow')?['name'])",
                            "code": "DEFINITIONS_NOT_AVAILABLE",
                            "utc": "@utcNow()",
                            "statusCode": "@outputs('Get_Definition')?['statusCode']",
                            "detail": "@take(string(coalesce(body('Get_Definition'),actions('Get_Definition')?['error'],'')),1500)"
                          }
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
            "Count_Flow": {
              "type": "IncrementVariable",
              "runAfter": {
                "Definition_Guard": [
                  "Succeeded",
                  "Failed",
                  "TimedOut",
                  "Skipped"
                ]
              },
              "inputs": {
                "name": "FlowCount",
                "value": 1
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
    "Write_Errors": {
      "runAfter": {
        "Each_Environment": [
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
    "Completion": {
      "runAfter": {
        "Write_Errors": [
          "Succeeded",
          "Failed",
          "TimedOut",
          "Skipped"
        ]
      },
      "type": "Compose",
      "inputs": {
        "schemaVersion": "ERP-FLOW-INVENTORY-1",
        "runId": "@outputs('Run_Id')",
        "completedUtc": "@utcNow()",
        "status": "@if(empty(variables('Errors')),'COMPLETE','COMPLETE_WITH_ERRORS')",
        "errorCount": "@length(variables('Errors'))",
        "environments": "@length(coalesce(body('List_Environments')?['value'],variables('EmptyArray')))",
        "flows": "@variables('FlowCount')",
        "definitions": "@variables('DefinitionCount')",
        "adminDefinitions": "@not(variables('AdminDenied'))",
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
    $output = Join-Path $OutputDirectory "ERP_Flow_Inventory_v1.0.1.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Flow inventory ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Flow Inventory. Select your SharePoint connection and select or"
    Write-Host "create a Power Automate Management connection (same account that owns the ERP flows)."
    Write-Host "Run manually. Output: ERP Staging / ERP-Flows-<timestamp>-<run>."
    Write-Host "Download that folder and analyze: python -m tools.diag health <flows ZIP> [<health ZIP>]"
}
finally {
    Remove-Item -LiteralPath (Join-Path $work "build.py") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $work "contract.json") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
