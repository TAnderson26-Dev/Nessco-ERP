param(
    [string]$StarterPackage,
    [string]$OutputDirectory = $PSScriptRoot,
    [string]$StagingPath = "C:\Users\TreyAnderson\Nessco Group\Houston Operations ERP - ERP Staging",
    [string]$PythonPath,
    [switch]$BuildOnly
)
$ErrorActionPreference = "Stop"
$version = "1.0.6"
$intakeJson = @'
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
    "Recurrence": {
      "type": "Recurrence",
      "runtimeConfiguration": {
        "concurrency": {
          "runs": 1
        }
      },
      "recurrence": {
        "frequency": "Minute",
        "interval": 60
      }
    }
  },
  "actions": {
    "Schema": {
      "runAfter": {},
      "type": "Compose",
      "inputs": [
        {
          "title": "ERP PDF Control",
          "fields": [
            {
              "name": "SourceModified",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "LastId",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LastId\" StaticName=\"LastId\" DisplayName=\"LastId\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Number"
            }
          ],
          "signatures": [
            "Title|Text|1|0|1|1",
            "SourceModified|Text|0|0|0|0",
            "LastId|Number|0|0|0|0"
          ]
        },
        {
          "title": "ERP PDF Queue",
          "fields": [
            {
              "name": "JobState",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"JobState\" StaticName=\"JobState\" DisplayName=\"JobState\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              },
              "indexed": true,
              "expectedType": "Text"
            },
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "SourceName",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceName\" StaticName=\"SourceName\" DisplayName=\"SourceName\" />",
                  "Options": 24
                }
              },
              "indexed": false,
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
              "indexed": false,
              "expectedType": "Note"
            },
            {
              "name": "SourceModified",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "SourceBytes",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"SourceBytes\" StaticName=\"SourceBytes\" DisplayName=\"SourceBytes\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Number"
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
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "SourceItemId",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"SourceItemId\" StaticName=\"SourceItemId\" DisplayName=\"SourceItemId\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              },
              "indexed": true,
              "expectedType": "Number"
            },
            {
              "name": "SourceLibraryId",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceLibraryId\" StaticName=\"SourceLibraryId\" DisplayName=\"SourceLibraryId\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "JobFolder",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"JobFolder\" StaticName=\"JobFolder\" DisplayName=\"JobFolder\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Note"
            },
            {
              "name": "ResultMessage",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ResultMessage\" StaticName=\"ResultMessage\" DisplayName=\"ResultMessage\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Note"
            }
          ],
          "signatures": [
            "Title|Text|1|0|1|1",
            "JobState|Text|0|0|0|1",
            "ProjectNumber|Text|0|0|0|0",
            "SourceName|Text|0|0|0|0",
            "SourcePath|Note|0|0|0|0",
            "SourceModified|Text|0|0|0|0",
            "SourceBytes|Number|0|0|0|0",
            "SourceUniqueId|Text|0|0|0|0",
            "SourceItemId|Number|0|0|0|1",
            "SourceLibraryId|Text|0|0|0|0",
            "JobFolder|Note|0|0|0|0",
            "ResultMessage|Note|0|0|0|0"
          ]
        },
        {
          "title": "ERP PDF Reviews",
          "fields": [
            {
              "name": "JobKey",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"JobKey\" StaticName=\"JobKey\" DisplayName=\"JobKey\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              },
              "indexed": true,
              "expectedType": "Text"
            },
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "SourceName",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceName\" StaticName=\"SourceName\" DisplayName=\"SourceName\" />",
                  "Options": 24
                }
              },
              "indexed": false,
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
              "indexed": false,
              "expectedType": "Note"
            },
            {
              "name": "SourceModified",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"SourceModified\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "_x0053_ha256",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Sha256\" StaticName=\"Sha256\" DisplayName=\"Sha256\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "Route",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Route\" StaticName=\"Route\" DisplayName=\"Route\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "ReviewState",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ReviewState\" StaticName=\"ReviewState\" DisplayName=\"ReviewState\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "EvidenceJson",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"EvidenceJson\" StaticName=\"EvidenceJson\" DisplayName=\"EvidenceJson\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Note"
            }
          ],
          "signatures": [
            "Title|Text|1|0|1|1",
            "JobKey|Text|0|0|0|1",
            "ProjectNumber|Text|0|0|0|0",
            "SourceName|Text|0|0|0|0",
            "SourcePath|Note|0|0|0|0",
            "SourceModified|Text|0|0|0|0",
            "_x0053_ha256|Text|0|0|0|0",
            "Route|Text|0|0|0|0",
            "ReviewState|Text|0|0|0|0",
            "EvidenceJson|Note|0|0|0|0"
          ]
        },
        {
          "title": "ERP PDF Review Lines",
          "fields": [
            {
              "name": "JobKey",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"JobKey\" StaticName=\"JobKey\" DisplayName=\"JobKey\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              },
              "indexed": true,
              "expectedType": "Text"
            },
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"ProjectNumber\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "ReviewState",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ReviewState\" StaticName=\"ReviewState\" DisplayName=\"ReviewState\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "ItemNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ItemNumber\" StaticName=\"ItemNumber\" DisplayName=\"ItemNumber\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "ItemDescription",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ItemDescription\" StaticName=\"ItemDescription\" DisplayName=\"ItemDescription\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Note"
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
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "Qty",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Qty\" StaticName=\"Qty\" DisplayName=\"Qty\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "UnitPrice",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"UnitPrice\" StaticName=\"UnitPrice\" DisplayName=\"UnitPrice\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "LineTotal",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LineTotal\" StaticName=\"LineTotal\" DisplayName=\"LineTotal\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Text"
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
              "indexed": false,
              "expectedType": "Text"
            },
            {
              "name": "EvidenceJson",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"EvidenceJson\" StaticName=\"EvidenceJson\" DisplayName=\"EvidenceJson\" />",
                  "Options": 24
                }
              },
              "indexed": false,
              "expectedType": "Note"
            }
          ],
          "signatures": [
            "Title|Text|1|0|1|1",
            "JobKey|Text|0|0|0|1",
            "ProjectNumber|Text|0|0|0|0",
            "ReviewState|Text|0|0|0|0",
            "ItemNumber|Text|0|0|0|0",
            "ItemDescription|Note|0|0|0|0",
            "PartNumber|Text|0|0|0|0",
            "Qty|Text|0|0|0|0",
            "UnitPrice|Text|0|0|0|0",
            "LineTotal|Text|0|0|0|0",
            "UoM|Text|0|0|0|0",
            "EvidenceJson|Note|0|0|0|0"
          ]
        }
      ]
    },
    "Find_Control_List": {
      "runAfter": {
        "Schema": [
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
          "parameters/uri": "_api/web/lists?$select=Title&$filter=Title eq 'ERP PDF Control'",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Initialize_Schema_Date": {
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "SchemaDate",
            "value": "",
            "type": "string"
          }
        ]
      },
      "runAfter": {
        "Find_Control_List": [
          "Succeeded"
        ]
      }
    },
    "Initialize_Schema_Errors": {
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "SchemaErrors",
            "value": [],
            "type": "array"
          }
        ]
      },
      "runAfter": {
        "Initialize_Schema_Date": [
          "Succeeded"
        ]
      }
    },
    "Read_Schema_Stamp_If_Present": {
      "runAfter": {
        "Initialize_Schema_Errors": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(empty(body('Find_Control_List')?['value']))",
      "actions": {
        "Read_Schema_Stamp": {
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items?$filter=Title eq '_Schema_1.0.6'&$top=2",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Set_Schema_Date": {
          "type": "SetVariable",
          "inputs": {
            "name": "SchemaDate",
            "value": "@coalesce(first(body('Read_Schema_Stamp')?['value'])?['SourceModified'],'')"
          },
          "runAfter": {
            "Read_Schema_Stamp": [
              "Succeeded"
            ]
          }
        }
      },
      "else": {
        "actions": {}
      }
    },
    "Ensure_Schema": {
      "runAfter": {
        "Read_Schema_Stamp_If_Present": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(equals(variables('SchemaDate'),formatDateTime(utcNow(),'yyyy-MM-dd')))",
      "actions": {
        "Ensure_Lists": {
          "runAfter": {},
          "type": "Foreach",
          "foreach": "@outputs('Schema')",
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
                  "parameters/uri": "_api/web/lists?$select=Title&$filter=Title eq '@{items('Ensure_Lists')?['title']}'",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Create_List_If_Missing": {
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
                        "BaseTemplate": 100,
                        "Title": "@items('Ensure_Lists')?['title']",
                        "Description": "PDF automation review/control only. Not approved procurement totals."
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
            "Get_Fields": {
              "runAfter": {
                "Create_List_If_Missing": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('@{items('Ensure_Lists')?['title']}')/fields?$select=InternalName,TypeAsString,Required,ReadOnlyField,Hidden,EnforceUniqueValues,Indexed",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Select_Names": {
              "runAfter": {
                "Get_Fields": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Fields')?['value']",
                "select": "@item()?['InternalName']"
              }
            },
            "Ensure_Fields": {
              "runAfter": {
                "Select_Names": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@items('Ensure_Lists')?['fields']",
              "actions": {
                "Filter_Field": {
                  "runAfter": {},
                  "type": "Query",
                  "inputs": {
                    "from": "@body('Get_Fields')?['value']",
                    "where": "@equals(item()?['InternalName'],items('Ensure_Fields')?['name'])"
                  }
                },
                "Field_Missing": {
                  "runAfter": {
                    "Filter_Field": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@empty(body('Filter_Field'))",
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
                          "parameters/uri": "_api/web/lists/getbytitle('@{items('Ensure_Lists')?['title']}')/fields/CreateFieldAsXml",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(items('Ensure_Fields')?['body'])"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    }
                  },
                  "else": {
                    "actions": {
                      "Validate_Field": {
                        "runAfter": {},
                        "type": "If",
                        "expression": "@and(equals(first(body('Filter_Field'))?['TypeAsString'],items('Ensure_Fields')?['expectedType']),equals(first(body('Filter_Field'))?['Required'],false),equals(first(body('Filter_Field'))?['ReadOnlyField'],false),or(equals(items('Ensure_Fields')?['indexed'],false),equals(first(body('Filter_Field'))?['Indexed'],true)))",
                        "actions": {},
                        "else": {
                          "actions": {
                            "Schema_Mismatch": {
                              "runAfter": {},
                              "type": "Compose",
                              "inputs": "@int('ERP PDF STOP: Incompatible review-list field; no data imported.')"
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
            "Find_Title": {
              "runAfter": {
                "Ensure_Fields": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Get_Fields')?['value']",
                "where": "@equals(item()?['InternalName'],'Title')"
              }
            },
            "Check_Title_Type": {
              "runAfter": {
                "Find_Title": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@and(equals(length(body('Find_Title')),1),equals(first(body('Find_Title'))?['TypeAsString'],'Text'),equals(first(body('Find_Title'))?['ReadOnlyField'],false))",
              "actions": {},
              "else": {
                "actions": {
                  "Title_Type_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Title must be a writable Text field.')"
                  }
                }
              }
            },
            "Ensure_Unique_Title": {
              "runAfter": {
                "Check_Title_Type": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@not(and(equals(first(body('Find_Title'))?['EnforceUniqueValues'],true),equals(first(body('Find_Title'))?['Indexed'],true),equals(first(body('Find_Title'))?['Required'],true)))",
              "actions": {
                "Set_Unique_Title": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('@{items('Ensure_Lists')?['title']}')/fields/getbyinternalnameortitle('Title')",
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
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Extra_Required_Fields": {
              "runAfter": {
                "Ensure_Unique_Title": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Get_Fields')?['value']",
                "where": "@and(equals(item()?['Required'],true),equals(item()?['Hidden'],false),equals(item()?['ReadOnlyField'],false),not(equals(item()?['InternalName'],'Title')))"
              }
            },
            "Check_Required_Fields": {
              "runAfter": {
                "Extra_Required_Fields": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@empty(body('Extra_Required_Fields'))",
              "actions": {},
              "else": {
                "actions": {
                  "Required_Field_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Unexpected required fields in a PDF automation list.')"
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
        "Find_Schema_Stamp": {
          "runAfter": {
            "Ensure_Lists": [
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items?$filter=Title eq '_Schema_1.0.6'&$top=2",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Stamp_Schema": {
          "runAfter": {
            "Find_Schema_Stamp": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@empty(body('Find_Schema_Stamp')?['value'])",
          "actions": {
            "Create_Schema_Stamp": {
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": {
                    "Title": "_Schema_1.0.6",
                    "SourceModified": "@formatDateTime(utcNow(),'yyyy-MM-dd')"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          },
          "else": {
            "actions": {
              "Update_Schema_Stamp": {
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
                    "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items(@{first(body('Find_Schema_Stamp')?['value'])?['Id']})",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata",
                      "IF-MATCH": "*",
                      "X-HTTP-Method": "MERGE"
                    },
                    "parameters/body": {
                      "SourceModified": "@formatDateTime(utcNow(),'yyyy-MM-dd')"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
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
    "Verify_Schema": {
      "runAfter": {
        "Ensure_Schema": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@outputs('Schema')",
      "actions": {
        "Read_Verification_Fields": {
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
              "parameters/uri": "_api/web/lists/getbytitle('@{items('Verify_Schema')?['title']}')/fields?$select=InternalName,TypeAsString,Required,ReadOnlyField,Hidden,EnforceUniqueValues,Indexed",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Actual_Field_Signatures": {
          "runAfter": {
            "Read_Verification_Fields": [
              "Succeeded"
            ]
          },
          "type": "Select",
          "inputs": {
            "from": "@body('Read_Verification_Fields')?['value']",
            "select": "@concat(item()?['InternalName'],'|',item()?['TypeAsString'],'|',if(equals(item()?['Required'],true),'1','0'),'|',if(equals(item()?['ReadOnlyField'],true),'1','0'),'|',if(equals(item()?['EnforceUniqueValues'],true),'1','0'),'|',if(and(contains(createArray('Title','JobState','JobKey','SourceItemId'),item()?['InternalName']),equals(item()?['Indexed'],true)),'1','0'))"
          }
        },
        "Missing_Field_Signatures": {
          "runAfter": {
            "Actual_Field_Signatures": [
              "Succeeded"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@items('Verify_Schema')?['signatures']",
            "where": "@not(contains(body('Actual_Field_Signatures'),item()))"
          }
        },
        "Unexpected_Required_Fields": {
          "runAfter": {
            "Missing_Field_Signatures": [
              "Succeeded"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@body('Read_Verification_Fields')?['value']",
            "where": "@and(equals(item()?['Required'],true),equals(item()?['ReadOnlyField'],false),equals(item()?['Hidden'],false),not(equals(item()?['InternalName'],'Title')))"
          }
        },
        "Field_Contract_Diagnostics": {
          "runAfter": {
            "Unexpected_Required_Fields": [
              "Succeeded"
            ]
          },
          "type": "Compose",
          "inputs": {
            "list": "@items('Verify_Schema')?['title']",
            "missingSignatures": "@body('Missing_Field_Signatures')",
            "unexpectedRequiredFields": "@body('Unexpected_Required_Fields')",
            "actualSignatures": "@body('Actual_Field_Signatures')",
            "signatureFormat": "InternalName|Type|Required|ReadOnly|Unique|Indexed"
          }
        },
        "Verify_Field_Contracts": {
          "runAfter": {
            "Field_Contract_Diagnostics": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@and(empty(outputs('Field_Contract_Diagnostics')?['missingSignatures']),empty(outputs('Field_Contract_Diagnostics')?['unexpectedRequiredFields']))",
          "actions": {},
          "else": {
            "actions": {
              "Record_Field_Contract_Error": {
                "type": "AppendToArrayVariable",
                "inputs": {
                  "name": "SchemaErrors",
                  "value": "@outputs('Field_Contract_Diagnostics')"
                },
                "runAfter": {}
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
    "Check_Schema_Errors": {
      "runAfter": {
        "Verify_Schema": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(empty(variables('SchemaErrors')))",
      "actions": {
        "Fail_Schema_Validation": {
          "type": "Terminate",
          "runAfter": {},
          "inputs": {
            "runStatus": "Failed",
            "runError": {
              "code": "PDF_SCHEMA_MISMATCH",
              "message": "@concat('PDF schema validation failed: ',string(variables('SchemaErrors')))"
            }
          }
        }
      },
      "else": {
        "actions": {}
      }
    },
    "Ensure_Automation_Folder": {
      "runAfter": {
        "Check_Schema_Errors": [
          "Succeeded"
        ]
      },
      "type": "Scope",
      "actions": {
        "Find_Automation": {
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
              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('/sites/HoustonOperationsERP/ERP Staging')/Folders?$select=Name&$filter=Name eq 'PO Automation'",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Ensure_Automation": {
          "runAfter": {
            "Find_Automation": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@empty(body('Find_Automation')?['value'])",
          "actions": {
            "Create_Automation": {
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
                  "parameters/uri": "_api/web/folders",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": {
                    "ServerRelativeUrl": "/sites/HoustonOperationsERP/ERP Staging/PO Automation"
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
      }
    },
    "Ensure_Jobs_Folder": {
      "runAfter": {
        "Ensure_Automation_Folder": [
          "Succeeded"
        ]
      },
      "type": "Scope",
      "actions": {
        "Find_Jobs": {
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
              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('/sites/HoustonOperationsERP/ERP Staging/PO Automation')/Folders?$select=Name&$filter=Name eq 'Jobs'",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Ensure_Jobs": {
          "runAfter": {
            "Find_Jobs": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@empty(body('Find_Jobs')?['value'])",
          "actions": {
            "Create_Jobs": {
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
                  "parameters/uri": "_api/web/folders",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": {
                    "ServerRelativeUrl": "/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs"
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
      }
    },
    "Initialize_Count": {
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "StagedCount",
            "value": 0,
            "type": "integer"
          }
        ]
      },
      "runAfter": {
        "Ensure_Jobs_Folder": [
          "Succeeded"
        ]
      }
    },
    "Initialize_Cursor_Id": {
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "CursorId",
            "value": 0,
            "type": "integer"
          }
        ]
      },
      "runAfter": {
        "Initialize_Count": [
          "Succeeded"
        ]
      }
    },
    "Scan_Cutoff": {
      "runAfter": {
        "Initialize_Cursor_Id": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@addMinutes(utcNow(),-2)"
    },
    "Discover_Libraries": {
      "runAfter": {
        "Scan_Cutoff": [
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
          "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
          "parameters/method": "GET",
          "parameters/uri": "_api/web/lists?$select=Id,Title,RootFolder/ServerRelativeUrl&$expand=RootFolder&$filter=BaseTemplate eq 101 and Hidden eq false&$orderby=Title asc&$top=5000",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Check_Library_Page": {
      "runAfter": {
        "Discover_Libraries": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@and(less(length(body('Discover_Libraries')?['value']),5000),empty(body('Discover_Libraries')?['odata.nextLink']),empty(body('Discover_Libraries')?['@odata.nextLink']))",
      "actions": {},
      "else": {
        "actions": {
          "Library_Page_Error": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int('ERP PDF STOP: Library discovery was truncated; no scan performed.')"
          }
        }
      }
    },
    "Project_Libraries": {
      "runAfter": {
        "Check_Library_Page": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('Discover_Libraries')?['value']",
        "where": "@and(startsWith(item()?['RootFolder']?['ServerRelativeUrl'],'/sites/SystemsIntegrationProjects/'),isInt(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6)),not(contains(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6),'-')),not(contains(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6),'+')),or(equals(length(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/'))),6),and(equals(length(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/'))),15),endsWith(toLower(item()?['RootFolder']?['ServerRelativeUrl']),' projects'))))"
      }
    },
    "Check_Project_Libraries": {
      "runAfter": {
        "Project_Libraries": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(empty(body('Project_Libraries')))",
      "actions": {},
      "else": {
        "actions": {
          "No_Project_Libraries": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int('ERP PDF STOP: No numbered project libraries discovered. Verify source access.')"
          }
        }
      }
    },
    "Read_Rotation": {
      "runAfter": {
        "Check_Project_Libraries": [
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
          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items?$filter=Title eq '_LibraryRotation'&$top=2",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Library_Offset": {
      "runAfter": {
        "Read_Rotation": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@mod(int(coalesce(first(body('Read_Rotation')?['value'])?['LastId'],0)),length(body('Project_Libraries')))"
    },
    "Rotated_Libraries": {
      "runAfter": {
        "Library_Offset": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@union(skip(body('Project_Libraries'),outputs('Library_Offset')),take(body('Project_Libraries'),outputs('Library_Offset')))"
    },
    "Scan_Libraries": {
      "runAfter": {
        "Rotated_Libraries": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@take(outputs('Rotated_Libraries'),3)",
      "actions": {
        "Scan_If_Budget": {
          "runAfter": {},
          "type": "If",
          "expression": "@less(variables('StagedCount'),3)",
          "actions": {
            "Read_Cursor": {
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items?$filter=Title eq '@{items('Scan_Libraries')?['Id']}'&$top=2",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Set_Cursor_Id": {
              "type": "SetVariable",
              "inputs": {
                "name": "CursorId",
                "value": "@int(coalesce(first(body('Read_Cursor')?['value'])?['LastId'],0))"
              },
              "runAfter": {
                "Read_Cursor": [
                  "Succeeded"
                ]
              }
            },
            "List_Source_Page": {
              "runAfter": {
                "Set_Cursor_Id": [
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
                  "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                  "parameters/method": "GET",
                  "parameters/uri": "_api/web/lists(guid'@{items('Scan_Libraries')?['Id']}')/items?$select=Id,UniqueId,FileRef,FileLeafRef,FSObjType,File/Length,Modified&$expand=File&$filter=Id gt @{variables('CursorId')}&$orderby=Id asc&$top=500",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Read_Page_Queue": {
              "runAfter": {
                "List_Source_Page": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items?$select=Id,Title,JobState&$filter=SourceItemId gt @{variables('CursorId')} and SourceItemId le @{if(empty(body('List_Source_Page')?['value']),variables('CursorId'),last(body('List_Source_Page')?['value'])?['Id'])} and SourceLibraryId eq '@{items('Scan_Libraries')?['Id']}'&$top=5000",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Check_Queue_Page": {
              "runAfter": {
                "Read_Page_Queue": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@and(less(length(body('Read_Page_Queue')?['value']),5000),empty(body('Read_Page_Queue')?['odata.nextLink']),empty(body('Read_Page_Queue')?['@odata.nextLink']))",
              "actions": {},
              "else": {
                "actions": {
                  "Queue_Page_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Queue version range exceeds one page; cursor not advanced.')"
                  }
                }
              }
            },
            "Finalized_Queue_Rows": {
              "runAfter": {
                "Check_Queue_Page": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Read_Page_Queue')?['value']",
                "where": "@not(equals(item()?['JobState'],'Staging'))"
              }
            },
            "Finalized_Queue_Keys": {
              "runAfter": {
                "Finalized_Queue_Rows": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Finalized_Queue_Rows')",
                "select": "@item()?['Title']"
              }
            },
            "Unprocessed_PDFs": {
              "runAfter": {
                "Finalized_Queue_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('List_Source_Page')?['value']",
                "where": "@and(equals(item()?['FSObjType'],0),startsWith(toLower(item()?['FileLeafRef']),'po'),endsWith(toLower(item()?['FileLeafRef']),'.pdf'),greaterOrEquals(length(item()?['FileLeafRef']),7),less(ticks(item()?['Modified']),ticks(outputs('Scan_Cutoff'))),contains('0123456789 -_',substring(concat(item()?['FileLeafRef'],'___'),2,1)),not(contains(body('Finalized_Queue_Keys'),toLower(concat(item()?['UniqueId'],'-',string(ticks(item()?['Modified'])))))))"
              }
            },
            "Selected_PDFs": {
              "runAfter": {
                "Unprocessed_PDFs": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": "@take(body('Unprocessed_PDFs'),min(sub(3,variables('StagedCount')),2))"
            },
            "Scan_Files": {
              "runAfter": {
                "Selected_PDFs": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@outputs('Selected_PDFs')",
              "actions": {
                "Check_Source_Identity": {
                  "runAfter": {},
                  "type": "If",
                  "expression": "@equals(length(coalesce(items('Scan_Files')?['UniqueId'],'')),36)",
                  "actions": {},
                  "else": {
                    "actions": {
                      "Source_Identity_Error": {
                        "runAfter": {},
                        "type": "Compose",
                        "inputs": "@int('ERP PDF STOP: Source file UniqueId is missing or malformed; no job created.')"
                      }
                    }
                  }
                },
                "Job_Id": {
                  "runAfter": {
                    "Check_Source_Identity": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@toLower(concat(items('Scan_Files')?['UniqueId'],'-',string(ticks(items('Scan_Files')?['Modified']))))"
                },
                "Project_Number": {
                  "runAfter": {
                    "Job_Id": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@first(split(first(split(last(split(items('Scan_Files')?['FileRef'],concat(items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl'],'/'))),'/')),' '))"
                },
                "Find_Queue_Row": {
                  "runAfter": {
                    "Project_Number": [
                      "Succeeded"
                    ]
                  },
                  "type": "Query",
                  "inputs": {
                    "from": "@body('Read_Page_Queue')?['value']",
                    "where": "@equals(item()?['Title'],outputs('Job_Id'))"
                  }
                },
                "Queue_Missing": {
                  "runAfter": {
                    "Find_Queue_Row": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@empty(body('Find_Queue_Row'))",
                  "actions": {
                    "Create_Queue_Row": {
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": {
                            "Title": "@outputs('Job_Id')",
                            "JobState": "Staging",
                            "ProjectNumber": "@outputs('Project_Number')",
                            "SourceName": "@items('Scan_Files')?['FileLeafRef']",
                            "SourcePath": "@items('Scan_Files')?['FileRef']",
                            "SourceModified": "@items('Scan_Files')?['Modified']",
                            "SourceBytes": "@int(items('Scan_Files')?['File']?['Length'])",
                            "SourceUniqueId": "@items('Scan_Files')?['UniqueId']",
                            "SourceItemId": "@items('Scan_Files')?['Id']",
                            "SourceLibraryId": "@items('Scan_Libraries')?['Id']",
                            "JobFolder": "@concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id'))",
                            "ResultMessage": "Staging ERP-owned copy. Source is read-only."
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
                "Reject_Invalid_Input": {
                  "runAfter": {
                    "Queue_Missing": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@and(or(empty(body('Find_Queue_Row')),equals(first(body('Find_Queue_Row'))?['JobState'],'Staging')),not(and(or(and(or(equals(length(outputs('Project_Number')),6),and(equals(length(outputs('Project_Number')),7),contains('ABCDEFGHIJKLMNOPQRSTUVWXYZ',last(outputs('Project_Number'))))),isInt(take(outputs('Project_Number'),6)),not(contains(outputs('Project_Number'),'-')),not(contains(outputs('Project_Number'),'+'))),and(startsWith(outputs('Project_Number'),'NES-AMS'),equals(length(outputs('Project_Number')),11),isInt(substring(concat(outputs('Project_Number'),'00000000000'),7,4)))),greater(int(items('Scan_Files')?['File']?['Length']),0),lessOrEquals(int(items('Scan_Files')?['File']?['Length']),10485760))))",
                  "actions": {
                    "Find_Rejected_Queue": {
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items?$select=Id&$filter=Title eq '@{outputs('Job_Id')}'&$top=2",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Reject_Queue": {
                      "runAfter": {
                        "Find_Rejected_Queue": [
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items(@{first(body('Find_Rejected_Queue')?['value'])?['Id']})",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata",
                            "IF-MATCH": "*",
                            "X-HTTP-Method": "MERGE"
                          },
                          "parameters/body": {
                            "JobState": "Rejected",
                            "ResultMessage": "Invalid project folder identifier or PDF outside 1 byte-10 MB limit."
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Count_Rejected": {
                      "type": "IncrementVariable",
                      "inputs": {
                        "name": "StagedCount",
                        "value": 1
                      },
                      "runAfter": {
                        "Reject_Queue": [
                          "Succeeded"
                        ]
                      }
                    }
                  },
                  "else": {
                    "actions": {}
                  }
                },
                "Stage_Only_Unfinished": {
                  "runAfter": {
                    "Reject_Invalid_Input": [
                      "Succeeded"
                    ]
                  },
                  "type": "If",
                  "expression": "@and(or(empty(body('Find_Queue_Row')),equals(first(body('Find_Queue_Row'))?['JobState'],'Staging')),and(or(and(or(equals(length(outputs('Project_Number')),6),and(equals(length(outputs('Project_Number')),7),contains('ABCDEFGHIJKLMNOPQRSTUVWXYZ',last(outputs('Project_Number'))))),isInt(take(outputs('Project_Number'),6)),not(contains(outputs('Project_Number'),'-')),not(contains(outputs('Project_Number'),'+'))),and(startsWith(outputs('Project_Number'),'NES-AMS'),equals(length(outputs('Project_Number')),11),isInt(substring(concat(outputs('Project_Number'),'00000000000'),7,4)))),greater(int(items('Scan_Files')?['File']?['Length']),0),lessOrEquals(int(items('Scan_Files')?['File']?['Length']),10485760)))",
                  "actions": {
                    "Read_Source_Before": {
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
                          "parameters/uri": "_api/web/lists(guid'@{items('Scan_Libraries')?['Id']}')/items?$select=Id,UniqueId,Modified,File/Length,File/TimeLastModified&$expand=File&$filter=Id eq @{items('Scan_Files')?['Id']}&$top=2",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Check_Source_Before": {
                      "runAfter": {
                        "Read_Source_Before": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@and(equals(length(body('Read_Source_Before')?['value']),1),equals(first(body('Read_Source_Before')?['value'])?['UniqueId'],items('Scan_Files')?['UniqueId']),equals(ticks(first(body('Read_Source_Before')?['value'])?['Modified']),ticks(items('Scan_Files')?['Modified'])),equals(int(first(body('Read_Source_Before')?['value'])?['File']?['Length']),int(items('Scan_Files')?['File']?['Length'])))",
                      "actions": {},
                      "else": {
                        "actions": {
                          "Source_Changed_Before": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('ERP PDF STOP: Source version changed before reading; retry next run.')"
                          }
                        }
                      }
                    },
                    "Read_Source_Content": {
                      "runAfter": {
                        "Check_Source_Before": [
                          "Succeeded"
                        ]
                      },
                      "type": "OpenApiConnection",
                      "inputs": {
                        "host": {
                          "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                          "connectionName": "shared_sharepointonline",
                          "operationId": "GetFileContentByPath"
                        },
                        "parameters": {
                          "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                          "path": "@replace(items('Scan_Files')?['FileRef'],'/sites/SystemsIntegrationProjects','')",
                          "inferContentType": false
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Read_Source_After": {
                      "runAfter": {
                        "Read_Source_Content": [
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
                          "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                          "parameters/method": "GET",
                          "parameters/uri": "_api/web/lists(guid'@{items('Scan_Libraries')?['Id']}')/items?$select=Id,UniqueId,Modified,File/Length,File/TimeLastModified&$expand=File&$filter=Id eq @{items('Scan_Files')?['Id']}&$top=2",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Check_Source_After": {
                      "runAfter": {
                        "Read_Source_After": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@and(equals(length(body('Read_Source_After')?['value']),1),equals(first(body('Read_Source_Before')?['value'])?['UniqueId'],first(body('Read_Source_After')?['value'])?['UniqueId']),equals(ticks(first(body('Read_Source_Before')?['value'])?['File']?['TimeLastModified']),ticks(first(body('Read_Source_After')?['value'])?['File']?['TimeLastModified'])),equals(ticks(first(body('Read_Source_Before')?['value'])?['Modified']),ticks(first(body('Read_Source_After')?['value'])?['Modified'])),equals(int(first(body('Read_Source_Before')?['value'])?['File']?['Length']),int(first(body('Read_Source_After')?['value'])?['File']?['Length'])))",
                      "actions": {},
                      "else": {
                        "actions": {
                          "Source_Changed_After": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('ERP PDF STOP: Source changed during reading; staging not published.')"
                          }
                        }
                      }
                    },
                    "Find_Job_Folder": {
                      "runAfter": {
                        "Check_Source_After": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs')/Folders?$select=Name&$filter=Name eq '@{outputs('Job_Id')}'",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Ensure_Job_Folder": {
                      "runAfter": {
                        "Find_Job_Folder": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@empty(body('Find_Job_Folder')?['value'])",
                      "actions": {
                        "Create_Job_Folder": {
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
                              "parameters/uri": "_api/web/folders",
                              "parameters/headers": {
                                "Accept": "application/json;odata=nometadata",
                                "Content-Type": "application/json;odata=nometadata"
                              },
                              "parameters/body": {
                                "ServerRelativeUrl": "@{concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id'))}"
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
                    "Find_Input": {
                      "runAfter": {
                        "Ensure_Job_Folder": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id'))}')/Files?$select=Name,Length&$filter=Name eq 'input.pdf'",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Write_Input": {
                      "runAfter": {
                        "Find_Input": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@empty(body('Find_Input')?['value'])",
                      "actions": {
                        "Create_Input": {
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
                              "folderPath": "@replace(concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id')),'/sites/HoustonOperationsERP','')",
                              "name": "input.pdf",
                              "body": "@base64ToBinary(body('Read_Source_Content')?['$content'])"
                            },
                            "authentication": "@parameters('$authentication')"
                          }
                        }
                      },
                      "else": {
                        "actions": {
                          "Read_Input_Metadata": {
                            "runAfter": {},
                            "type": "OpenApiConnection",
                            "inputs": {
                              "host": {
                                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                                "connectionName": "shared_sharepointonline",
                                "operationId": "GetFileMetadataByPath"
                              },
                              "parameters": {
                                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                                "path": "@replace(concat(concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id')),'/input.pdf'),'/sites/HoustonOperationsERP','')"
                              },
                              "authentication": "@parameters('$authentication')"
                            }
                          },
                          "Update_Input": {
                            "runAfter": {
                              "Read_Input_Metadata": [
                                "Succeeded"
                              ]
                            },
                            "type": "OpenApiConnection",
                            "inputs": {
                              "host": {
                                "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                                "connectionName": "shared_sharepointonline",
                                "operationId": "UpdateFile"
                              },
                              "parameters": {
                                "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                                "id": "@body('Read_Input_Metadata')?['Id']",
                                "body": "@base64ToBinary(body('Read_Source_Content')?['$content'])"
                              },
                              "authentication": "@parameters('$authentication')"
                            }
                          }
                        }
                      }
                    },
                    "Read_Stored_Input": {
                      "runAfter": {
                        "Write_Input": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id'))}')/Files?$select=Name,Length&$filter=Name eq 'input.pdf'",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Verify_Stored_Input": {
                      "runAfter": {
                        "Read_Stored_Input": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@and(equals(length(body('Read_Stored_Input')?['value']),1),equals(int(first(body('Read_Stored_Input')?['value'])?['Length']),int(items('Scan_Files')?['File']?['Length'])))",
                      "actions": {},
                      "else": {
                        "actions": {
                          "Stored_Input_Size_Error": {
                            "runAfter": {},
                            "type": "Compose",
                            "inputs": "@int('ERP PDF STOP: Staged PDF byte count differs from the source; manifest not published.')"
                          }
                        }
                      }
                    },
                    "Manifest": {
                      "runAfter": {
                        "Verify_Stored_Input": [
                          "Succeeded"
                        ]
                      },
                      "type": "Compose",
                      "inputs": {
                        "schemaVersion": "ERP-PO-AUTOMATION-1",
                        "jobId": "@outputs('Job_Id')",
                        "projectNumber": "@outputs('Project_Number')",
                        "sourceName": "@items('Scan_Files')?['FileLeafRef']",
                        "sourcePath": "@items('Scan_Files')?['FileRef']",
                        "sourceModified": "@items('Scan_Files')?['Modified']",
                        "sourceLibraryRoot": "@items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl']",
                        "sourceBytes": "@int(items('Scan_Files')?['File']?['Length'])"
                      }
                    },
                    "Write_Manifest_Last": {
                      "runAfter": {
                        "Manifest": [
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{concat('/sites/HoustonOperationsERP/ERP Staging/PO Automation/Jobs/',outputs('Job_Id'))}')/Files/add(url='manifest.json',overwrite=true)",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          },
                          "parameters/body": "@string(outputs('Manifest'))"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Find_Staged_Queue_Row": {
                      "runAfter": {
                        "Write_Manifest_Last": [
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items?$select=Id&$filter=Title eq '@{outputs('Job_Id')}'&$top=2",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Mark_Queued": {
                      "runAfter": {
                        "Find_Staged_Queue_Row": [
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items(@{first(body('Find_Staged_Queue_Row')?['value'])?['Id']})",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata",
                            "IF-MATCH": "*",
                            "X-HTTP-Method": "MERGE"
                          },
                          "parameters/body": {
                            "JobState": "Queued",
                            "ResultMessage": "Manifest published. Awaiting workstation."
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Count_Staged": {
                      "type": "IncrementVariable",
                      "inputs": {
                        "name": "StagedCount",
                        "value": 1
                      },
                      "runAfter": {
                        "Mark_Queued": [
                          "Succeeded"
                        ]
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
            "Advance_Cursor_Id": {
              "type": "SetVariable",
              "inputs": {
                "name": "CursorId",
                "value": "@int(coalesce(if(greater(length(body('Unprocessed_PDFs')),length(outputs('Selected_PDFs'))),last(outputs('Selected_PDFs'))?['Id'],last(body('List_Source_Page')?['value'])?['Id']),0))"
              },
              "runAfter": {
                "Scan_Files": [
                  "Succeeded"
                ]
              }
            },
            "Reset_At_End_Of_Sweep": {
              "runAfter": {
                "Advance_Cursor_Id": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@or(empty(body('List_Source_Page')?['value']),and(less(length(body('List_Source_Page')?['value']),500),equals(variables('CursorId'),if(empty(body('List_Source_Page')?['value']),0,last(body('List_Source_Page')?['value'])?['Id']))))",
              "actions": {
                "Reset_Cursor": {
                  "type": "SetVariable",
                  "inputs": {
                    "name": "CursorId",
                    "value": 0
                  },
                  "runAfter": {}
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Cursor_Missing": {
              "runAfter": {
                "Reset_At_End_Of_Sweep": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@empty(body('Read_Cursor')?['value'])",
              "actions": {
                "Create_Cursor": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": {
                        "Title": "@items('Scan_Libraries')?['Id']",
                        "SourceModified": "@utcNow()",
                        "LastId": "@variables('CursorId')"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "else": {
                "actions": {
                  "Update_Cursor": {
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
                        "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items(@{first(body('Read_Cursor')?['value'])?['Id']})",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata",
                          "IF-MATCH": "*",
                          "X-HTTP-Method": "MERGE"
                        },
                        "parameters/body": {
                          "SourceModified": "@utcNow()",
                          "LastId": "@variables('CursorId')"
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  }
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
    "Save_Rotation": {
      "runAfter": {
        "Scan_Libraries": [
          "Succeeded",
          "Failed",
          "TimedOut"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Read_Rotation')?['value'])",
      "actions": {
        "Create_Rotation": {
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": {
                "Title": "_LibraryRotation",
                "LastId": "@mod(add(outputs('Library_Offset'),1),length(body('Project_Libraries')))"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        }
      },
      "else": {
        "actions": {
          "Update_Rotation": {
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
                "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items(@{first(body('Read_Rotation')?['value'])?['Id']})",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata",
                  "IF-MATCH": "*",
                  "X-HTTP-Method": "MERGE"
                },
                "parameters/body": {
                  "LastId": "@mod(add(outputs('Library_Offset'),1),length(body('Project_Libraries')))"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        }
      }
    },
    "Surface_Scan_Failures": {
      "runAfter": {
        "Save_Rotation": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@contains(createArray('Failed','TimedOut'),actions('Scan_Libraries')?['status'])",
      "actions": {
        "Fail_PDF_Discovery": {
          "type": "Terminate",
          "runAfter": {},
          "inputs": {
            "runStatus": "Failed",
            "runError": {
              "code": "PDF_DISCOVERY_FAILED",
              "message": "PDF library scan failed; rotation advanced but failed library cursor was retained. See run history."
            }
          }
        }
      },
      "else": {
        "actions": {}
      }
    }
  }
}
'@
$resultsJson = @'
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
    "Recurrence": {
      "type": "Recurrence",
      "runtimeConfiguration": {
        "concurrency": {
          "runs": 1
        }
      },
      "recurrence": {
        "frequency": "Minute",
        "interval": 60
      }
    }
  },
  "actions": {
    "Initialize_Worker_Failures": {
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "WorkerFailures",
            "value": [],
            "type": "array"
          }
        ]
      },
      "runAfter": {}
    },
    "Read_Result_Cursor": {
      "runAfter": {
        "Initialize_Worker_Failures": [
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
          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items?$filter=Title eq '_ResultsCursor'&$top=2",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Check_Result_Cursor": {
      "runAfter": {
        "Read_Result_Cursor": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@lessOrEquals(length(body('Read_Result_Cursor')?['value']),1)",
      "actions": {},
      "else": {
        "actions": {
          "Duplicate_Result_Cursor": {
            "runAfter": {},
            "type": "Compose",
            "inputs": "@int('ERP PDF STOP: Duplicate Results cursor; repair control identity.')"
          }
        }
      }
    },
    "List_Queued_Jobs": {
      "runAfter": {
        "Check_Result_Cursor": [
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
          "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items?$filter=JobState eq 'Queued' and Id gt @{int(coalesce(first(body('Read_Result_Cursor')?['value'])?['LastId'],0))}&$orderby=Id asc&$top=3",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Next_Result_Cursor": {
      "runAfter": {
        "List_Queued_Jobs": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": "@if(less(length(body('List_Queued_Jobs')?['value']),3),0,int(coalesce(last(body('List_Queued_Jobs')?['value'])?['Id'],0)))"
    },
    "Advance_Result_Cursor": {
      "runAfter": {
        "Next_Result_Cursor": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Read_Result_Cursor')?['value'])",
      "actions": {
        "Create_Result_Cursor": {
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": {
                "Title": "_ResultsCursor",
                "LastId": "@outputs('Next_Result_Cursor')"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        }
      },
      "else": {
        "actions": {
          "Update_Result_Cursor": {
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
                "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Control')/items(@{first(body('Read_Result_Cursor')?['value'])?['Id']})",
                "parameters/headers": {
                  "Accept": "application/json;odata=nometadata",
                  "Content-Type": "application/json;odata=nometadata",
                  "IF-MATCH": "*",
                  "X-HTTP-Method": "MERGE"
                },
                "parameters/body": {
                  "LastId": "@outputs('Next_Result_Cursor')"
                }
              },
              "authentication": "@parameters('$authentication')"
            }
          }
        }
      }
    },
    "Import_Jobs": {
      "runAfter": {
        "Advance_Result_Cursor": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@body('List_Queued_Jobs')?['value']",
      "actions": {
        "Find_Result_File": {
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
              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{items('Import_Jobs')?['JobFolder']}')/Files?$select=Name,Length&$filter=Name eq 'result.json'",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Result_Available": {
          "runAfter": {
            "Find_Result_File": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@not(empty(body('Find_Result_File')?['value']))",
          "actions": {
            "Check_Result_Size": {
              "runAfter": {},
              "type": "If",
              "expression": "@lessOrEquals(int(first(body('Find_Result_File')?['value'])?['Length']),1048576)",
              "actions": {},
              "else": {
                "actions": {
                  "Result_Too_Large": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Result exceeds 1 MB limit.')"
                  }
                }
              }
            },
            "Read_Result": {
              "runAfter": {
                "Check_Result_Size": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "GetFileContentByPath"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                  "path": "@replace(concat(items('Import_Jobs')?['JobFolder'],'/result.json'),'/sites/HoustonOperationsERP','')",
                  "inferContentType": false
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Parse_Result": {
              "type": "ParseJson",
              "runAfter": {
                "Read_Result": [
                  "Succeeded"
                ]
              },
              "inputs": {
                "content": "@json(base64ToString(body('Read_Result')?['$content']))",
                "schema": {
                  "type": "object",
                  "required": [
                    "schemaVersion",
                    "jobId",
                    "outcome",
                    "message"
                  ],
                  "properties": {
                    "schemaVersion": {
                      "type": "string",
                      "enum": [
                        "ERP-PO-AUTOMATION-1"
                      ]
                    },
                    "jobId": {
                      "type": "string",
                      "maxLength": 255
                    },
                    "outcome": {
                      "type": "string",
                      "enum": [
                        "NEEDS_REVIEW",
                        "WORKER_FAILED"
                      ]
                    },
                    "message": {
                      "type": "string",
                      "maxLength": 4000
                    },
                    "projectNumber": {
                      "type": "string",
                      "maxLength": 255
                    },
                    "sourcePath": {
                      "type": "string",
                      "maxLength": 4000
                    },
                    "sourceModified": {
                      "type": "string",
                      "maxLength": 255
                    },
                    "sha256": {
                      "type": "string",
                      "minLength": 64,
                      "maxLength": 64
                    },
                    "route": {
                      "type": "string",
                      "maxLength": 255
                    },
                    "metadataJson": {
                      "type": "string",
                      "maxLength": 50000
                    },
                    "publishable": {
                      "type": "boolean",
                      "enum": [
                        false
                      ]
                    },
                    "lines": {
                      "type": "array",
                      "maxItems": 200,
                      "items": {
                        "type": "object",
                        "required": [
                          "key",
                          "evidenceJson",
                          "description",
                          "itemNumber",
                          "partNumber",
                          "qty",
                          "unitPrice",
                          "lineTotal",
                          "uom"
                        ],
                        "properties": {
                          "key": {
                            "type": "string",
                            "maxLength": 255
                          },
                          "evidenceJson": {
                            "type": "string",
                            "maxLength": 50000
                          },
                          "description": {
                            "type": "string",
                            "maxLength": 50000
                          },
                          "itemNumber": {
                            "type": "string",
                            "maxLength": 255
                          },
                          "partNumber": {
                            "type": "string",
                            "maxLength": 255
                          },
                          "qty": {
                            "type": [
                              "string",
                              "null"
                            ],
                            "maxLength": 255
                          },
                          "unitPrice": {
                            "type": [
                              "string",
                              "null"
                            ],
                            "maxLength": 255
                          },
                          "lineTotal": {
                            "type": [
                              "string",
                              "null"
                            ],
                            "maxLength": 255
                          },
                          "uom": {
                            "type": "string",
                            "maxLength": 255
                          }
                        }
                      }
                    }
                  },
                  "oneOf": [
                    {
                      "properties": {
                        "outcome": {
                          "enum": [
                            "WORKER_FAILED"
                          ]
                        }
                      }
                    },
                    {
                      "properties": {
                        "outcome": {
                          "enum": [
                            "NEEDS_REVIEW"
                          ]
                        }
                      },
                      "required": [
                        "publishable",
                        "projectNumber",
                        "sourcePath",
                        "sourceModified",
                        "sha256",
                        "metadataJson",
                        "route",
                        "lines"
                      ]
                    }
                  ]
                }
              }
            },
            "Check_Job_Identity": {
              "runAfter": {
                "Parse_Result": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(body('Parse_Result')?['jobId'],items('Import_Jobs')?['Title'])",
              "actions": {},
              "else": {
                "actions": {
                  "Job_Identity_Error": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Result job identity mismatch.')"
                  }
                }
              }
            },
            "Worker_Failed": {
              "runAfter": {
                "Check_Job_Identity": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(body('Parse_Result')?['outcome'],'WORKER_FAILED')",
              "actions": {
                "Record_Worker_Failure": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items(@{items('Import_Jobs')?['Id']})",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": {
                        "JobState": "WorkerFailed",
                        "ResultMessage": "@body('Parse_Result')?['message']"
                      }
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                },
                "Append_Worker_Failure": {
                  "type": "AppendToArrayVariable",
                  "inputs": {
                    "name": "WorkerFailures",
                    "value": "@items('Import_Jobs')?['Title']"
                  },
                  "runAfter": {
                    "Record_Worker_Failure": [
                      "Succeeded"
                    ]
                  }
                }
              },
              "else": {
                "actions": {
                  "Check_Result_Binding": {
                    "runAfter": {},
                    "type": "If",
                    "expression": "@and(equals(body('Parse_Result')?['publishable'],false),equals(body('Parse_Result')?['projectNumber'],items('Import_Jobs')?['ProjectNumber']),equals(body('Parse_Result')?['sourcePath'],items('Import_Jobs')?['SourcePath']),equals(body('Parse_Result')?['sourceModified'],items('Import_Jobs')?['SourceModified']),equals(length(body('Parse_Result')?['sha256']),64),equals(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(replace(body('Parse_Result')?['sha256'],'0',''),'1',''),'2',''),'3',''),'4',''),'5',''),'6',''),'7',''),'8',''),'9',''),'a',''),'b',''),'c',''),'d',''),'e',''),'f',''),''),lessOrEquals(length(body('Parse_Result')?['metadataJson']),50000),lessOrEquals(length(body('Parse_Result')?['lines']),200))",
                    "actions": {},
                    "else": {
                      "actions": {
                        "Result_Binding_Error": {
                          "runAfter": {},
                          "type": "Compose",
                          "inputs": "@int('ERP PDF STOP: Result does not match the queued source version.')"
                        }
                      }
                    }
                  },
                  "Select_Result_Line_Keys": {
                    "runAfter": {
                      "Check_Result_Binding": [
                        "Succeeded"
                      ]
                    },
                    "type": "Select",
                    "inputs": {
                      "from": "@body('Parse_Result')?['lines']",
                      "select": "@item()?['key']"
                    }
                  },
                  "Check_Unique_Line_Keys": {
                    "runAfter": {
                      "Select_Result_Line_Keys": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@equals(length(body('Select_Result_Line_Keys')),length(union(body('Select_Result_Line_Keys'),body('Select_Result_Line_Keys'))))",
                    "actions": {},
                    "else": {
                      "actions": {
                        "Duplicate_Line_Key": {
                          "runAfter": {},
                          "type": "Compose",
                          "inputs": "@int('ERP PDF STOP: Result contains duplicate line identities.')"
                        }
                      }
                    }
                  },
                  "Find_Review": {
                    "runAfter": {
                      "Check_Unique_Line_Keys": [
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
                        "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Reviews')/items?$select=Id,Title&$filter=Title eq '@{items('Import_Jobs')?['Title']}'&$top=2",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  },
                  "Create_Review_If_Missing": {
                    "runAfter": {
                      "Find_Review": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@empty(body('Find_Review')?['value'])",
                    "actions": {
                      "Create_Review": {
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
                            "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Reviews')/items",
                            "parameters/headers": {
                              "Accept": "application/json;odata=nometadata",
                              "Content-Type": "application/json;odata=nometadata"
                            },
                            "parameters/body": {
                              "Title": "@items('Import_Jobs')?['Title']",
                              "JobKey": "@items('Import_Jobs')?['Title']",
                              "ProjectNumber": "@items('Import_Jobs')?['ProjectNumber']",
                              "SourceName": "@items('Import_Jobs')?['SourceName']",
                              "SourcePath": "@items('Import_Jobs')?['SourcePath']",
                              "SourceModified": "@items('Import_Jobs')?['SourceModified']",
                              "_x0053_ha256": "@body('Parse_Result')?['sha256']",
                              "Route": "@body('Parse_Result')?['route']",
                              "ReviewState": "NEEDS_REVIEW",
                              "EvidenceJson": "@body('Parse_Result')?['metadataJson']"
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
                  "Read_Existing_Lines": {
                    "runAfter": {
                      "Create_Review_If_Missing": [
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
                        "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Review Lines')/items?$select=Title&$filter=JobKey eq '@{items('Import_Jobs')?['Title']}'&$top=201",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata"
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  },
                  "Check_Line_Page": {
                    "runAfter": {
                      "Read_Existing_Lines": [
                        "Succeeded"
                      ]
                    },
                    "type": "If",
                    "expression": "@and(lessOrEquals(length(body('Read_Existing_Lines')?['value']),200),empty(body('Read_Existing_Lines')?['odata.nextLink']),empty(body('Read_Existing_Lines')?['@odata.nextLink']))",
                    "actions": {},
                    "else": {
                      "actions": {
                        "Line_Page_Error": {
                          "runAfter": {},
                          "type": "Compose",
                          "inputs": "@int('ERP PDF STOP: Unexpected review-line pagination; refusing incomplete comparison.')"
                        }
                      }
                    }
                  },
                  "Existing_Line_Keys": {
                    "runAfter": {
                      "Check_Line_Page": [
                        "Succeeded"
                      ]
                    },
                    "type": "Select",
                    "inputs": {
                      "from": "@body('Read_Existing_Lines')?['value']",
                      "select": "@item()?['Title']"
                    }
                  },
                  "Import_Lines": {
                    "runAfter": {
                      "Existing_Line_Keys": [
                        "Succeeded"
                      ]
                    },
                    "type": "Foreach",
                    "foreach": "@body('Parse_Result')?['lines']",
                    "actions": {
                      "Check_Line_Key": {
                        "runAfter": {},
                        "type": "If",
                        "expression": "@startsWith(items('Import_Lines')?['key'],concat(items('Import_Jobs')?['Title'],'|p='))",
                        "actions": {},
                        "else": {
                          "actions": {
                            "Line_Identity_Error": {
                              "runAfter": {},
                              "type": "Compose",
                              "inputs": "@int('ERP PDF STOP: Line identity does not match the queued PDF.')"
                            }
                          }
                        }
                      },
                      "Line_Missing": {
                        "runAfter": {
                          "Check_Line_Key": [
                            "Succeeded"
                          ]
                        },
                        "type": "If",
                        "expression": "@not(contains(body('Existing_Line_Keys'),items('Import_Lines')?['key']))",
                        "actions": {
                          "Create_Review_Line": {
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
                                "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Review Lines')/items",
                                "parameters/headers": {
                                  "Accept": "application/json;odata=nometadata",
                                  "Content-Type": "application/json;odata=nometadata"
                                },
                                "parameters/body": {
                                  "Title": "@items('Import_Lines')?['key']",
                                  "JobKey": "@items('Import_Jobs')?['Title']",
                                  "ProjectNumber": "@items('Import_Jobs')?['ProjectNumber']",
                                  "ReviewState": "NEEDS_REVIEW",
                                  "ItemNumber": "@items('Import_Lines')?['itemNumber']",
                                  "ItemDescription": "@items('Import_Lines')?['description']",
                                  "PartNumber": "@items('Import_Lines')?['partNumber']",
                                  "Qty": "@items('Import_Lines')?['qty']",
                                  "UnitPrice": "@items('Import_Lines')?['unitPrice']",
                                  "LineTotal": "@items('Import_Lines')?['lineTotal']",
                                  "UoM": "@items('Import_Lines')?['uom']",
                                  "EvidenceJson": "@items('Import_Lines')?['evidenceJson']"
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
                  "Mark_Imported": {
                    "runAfter": {
                      "Import_Lines": [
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
                        "parameters/uri": "_api/web/lists/getbytitle('ERP PDF Queue')/items(@{items('Import_Jobs')?['Id']})",
                        "parameters/headers": {
                          "Accept": "application/json;odata=nometadata",
                          "Content-Type": "application/json;odata=nometadata",
                          "IF-MATCH": "*",
                          "X-HTTP-Method": "MERGE"
                        },
                        "parameters/body": {
                          "JobState": "Imported",
                          "ResultMessage": "Review evidence imported. Not financial approval."
                        }
                      },
                      "authentication": "@parameters('$authentication')"
                    }
                  }
                }
              }
            }
          },
          "else": {
            "actions": {
              "Check_Worker_Heartbeat": {
                "runAfter": {},
                "type": "If",
                "expression": "@less(ticks(items('Import_Jobs')?['Modified']),ticks(addHours(utcNow(),-24)))",
                "actions": {
                  "Worker_Overdue": {
                    "runAfter": {},
                    "type": "Compose",
                    "inputs": "@int('ERP PDF STOP: Queued PDF has no result after 24 hours. Check workstation/OneDrive.')"
                  }
                },
                "else": {
                  "actions": {}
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
    "Surface_Worker_Failures": {
      "runAfter": {
        "Import_Jobs": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@not(empty(variables('WorkerFailures')))",
      "actions": {
        "Fail_Worker_Run": {
          "type": "Terminate",
          "runAfter": {},
          "inputs": {
            "runStatus": "Failed",
            "runError": {
              "code": "WORKER_FAILED",
              "message": "@concat('See ERP PDF Queue WorkerFailed jobs: ',join(variables('WorkerFailures'),', '))"
            }
          }
        }
      },
      "else": {
        "actions": {}
      }
    }
  }
}
'@
$readerSource = @'
"""Read-only, small-batch PO extraction pilot. Never publishes ERP records."""

import argparse
from collections import Counter
from contextlib import redirect_stdout
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import html
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

import pymupdf

SCHEMA_VERSION = "PO-PDF-REVIEW-2"
MAX_FILES = 3
MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 10
OCR_DPI = 300
OCR_TIMEOUT = 60
MAX_OCR_PIXELS = 20_000_000
MAX_OCR_OUTPUT_BYTES = 4 * 1024 * 1024
PROJECT_ID = r"(?:\d{6}[A-Z]?|NES-AMS\d{4})"
REQUIRED_COLUMNS = {"ITEM NO.", "ITEM DESCRIPTION", "UOM", "QTY", "UNIT PRICE", "TOTAL"}
TOLERANCE = Decimal("0.01")


def clean(value):
    return " ".join((value or "").split())


def number(value):
    """Accept the observed US number format, but never repair spaced digits."""
    text = clean(value)
    text = re.sub(r"^(?:USD\s*|\$\s*)", "", text)
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?", text):
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def money(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def project_candidates(text):
    candidates = set()
    for line in text.splitlines():
        label = re.search(r"(?:SI\s+)?PROJECT\s+NO(?:\.\s*/\s*NAME)?[.:]?\s*(.*)",
                          line, re.I)
        if label:
            candidates.update(re.findall(
                rf"(?<![A-Z0-9-]){PROJECT_ID}(?![A-Z0-9-])", label[1].upper()))
    return sorted(candidates)


def issue(result, code, message, page=None, row=None):
    entry = {"code": code, "message": message}
    if page is not None:
        entry["page"] = page
    if row is not None:
        entry["tableRow"] = row
    result["issues"].append(entry)


def parse_table(result, rows, page, table_index):
    if not rows:
        return False
    headers = [clean(v).upper() for v in rows[0]]
    if not REQUIRED_COLUMNS.issubset(headers):
        return False
    if len(headers) != len(set(headers)):
        issue(result, "DUPLICATE_TABLE_HEADERS", "Table columns are ambiguous.", page)
        return True
    cols = {name: index for index, name in enumerate(headers)}
    footer = False
    for row_index, row in enumerate(rows[1:], 2):
        if len(row) != len(headers):
            issue(result, "TABLE_ROW_WIDTH", "Row does not match its header.", page, row_index)
            continue
        raw = {name: clean(row[index]) for name, index in cols.items()}
        if not any(raw.values()):
            continue
        if raw["ITEM NO."].startswith("PO NOTE"):
            footer = True
        if footer:
            continue
        item = raw["ITEM NO."]
        if not item and not any(raw[k] for k in ("QTY", "UNIT PRICE", "TOTAL")):
            result["tableNotes"].append({
                "page": page, "table": table_index, "tableRow": row_index, "cells": raw,
            })
            continue
        if not re.fullmatch(r"\d+", item):
            issue(result, "UNRECOGNIZED_ITEM_ROW",
                  "Financial or item row lacks a numeric item number.", page, row_index)
            continue
        values = {name: number(raw[name]) for name in ("QTY", "UNIT PRICE", "TOTAL")}
        line = {
            "evidenceKey": f"{result['sha256']}|p={page}|t={table_index}|r={row_index}",
            "page": page,
            "table": table_index,
            "tableRow": row_index,
            "printedItemNumber": item,
            "description": raw["ITEM DESCRIPTION"],
            "manufacturer": raw.get("MANUFACTURER", ""),
            "modelNumber": raw.get("MODEL NUMBER", ""),
            "vendorPartNumber": raw.get("VENDOR PART NUMBER", ""),
            "uom": raw["UOM"],
            "qty": str(values["QTY"]) if values["QTY"] is not None else None,
            "unitPrice": str(values["UNIT PRICE"]) if values["UNIT PRICE"] is not None else None,
            "lineTotal": str(values["TOTAL"]) if values["TOTAL"] is not None else None,
            "deliveryDateRaw": raw.get("DELIVERY DATE", ""),
            "rawCells": raw,
        }
        result["lines"].append(line)
        if not line["description"]:
            issue(result, "DESCRIPTION_MISSING", "Item description is blank.", page, row_index)
        if any(v is None for v in values.values()):
            issue(result, "INVALID_LINE_NUMBER",
                  "Quantity or price is missing or has an unsupported format.", page, row_index)
        elif any(v < 0 for v in values.values()):
            issue(result, "NEGATIVE_LINE_VALUE",
                  "Negative values need credit/adjustment handling.", page, row_index)
        elif abs((values["QTY"] * values["UNIT PRICE"]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP) - values["TOTAL"]) > TOLERANCE:
            issue(result, "LINE_TOTAL_MISMATCH",
                  "Quantity multiplied by unit price differs from the printed total.", page, row_index)
    return True


def parse_totals(result, rows, page, amount_evidence=None):
    for row_index, row in enumerate(rows):
        if len(row) != 2:
            continue
        label, raw = map(clean, row)
        upper = label.upper()
        if not re.fullmatch(
                r"(?:(?:TOTAL NET GOODS|TOTAL TAX|TAX|PO SUB-TOTAL|LUMPSUM DISCOUNT)"
                r"(?: \([A-Z]{3}\))?|TOTAL \([A-Z]{3}\))",
                upper):
            continue
        value = number(raw)
        evidence = (amount_evidence or {}).get(row_index)
        recovered = evidence is not None and value is None and number(evidence) is not None
        if recovered:
            value = number(evidence)
            issue(result, "TOTAL_RECOVERED_FROM_PDF_WORDS",
                  f"Printed total '{label}' recovered from the same cell's PDF words; raw retained.", page)
        total = {
            "page": page, "label": label, "raw": raw,
            "value": str(value) if value is not None else None,
        }
        if recovered:
            total.update(pdfWordText=evidence, extractionMethod="PDF_WORDS_SAME_CELL")
        result["printedTotals"].append(total)
        if value is None and raw.upper() not in ("", "NA", "N/A"):
            issue(result, "TOTAL_UNPARSED",
                  f"Printed total '{label}' has an unsupported number format.", page)


def validate(result):
    counts = Counter(line["printedItemNumber"] for line in result["lines"])
    for item, count in counts.items():
        if count > 1:
            issue(result, "DUPLICATE_PRINTED_ITEM",
                  f"Printed item {item} occurs {count} times; retain separate evidence rows.")
    if not result["lines"]:
        issue(result, "NO_LINES_EXTRACTED", "No supported PO line items were extracted.")
        return
    totals = [x for x in result["printedTotals"] if x["label"].upper().startswith("TOTAL NET GOODS")]
    if len(totals) != 1 or totals[0]["value"] is None:
        issue(result, "NET_TOTAL_UNVERIFIED", "A single readable net-goods total is required.")
        return
    if any(line["lineTotal"] is None for line in result["lines"]):
        issue(result, "INCOMPLETE_LINE_SUM", "Cannot reconcile incomplete line totals.")
        return
    net = Decimal(totals[0]["value"])
    line_sum = sum((Decimal(x["lineTotal"]) for x in result["lines"]), Decimal(0))
    result["lineSum"] = money(line_sum)
    if abs(line_sum - net) > TOLERANCE:
        issue(result, "NET_TOTAL_MISMATCH", "Extracted line sum differs from printed net goods.")
    taxes = [x for x in result["printedTotals"]
             if re.fullmatch(r"(?:TOTAL TAX|TAX)(?: \([A-Z]{3}\))?", x["label"].upper())]
    discounts = [x for x in result["printedTotals"] if x["label"].upper() == "LUMPSUM DISCOUNT"]
    subtotals = [x for x in result["printedTotals"]
                if (x["label"].upper().startswith("PO SUB-TOTAL") or
                    re.fullmatch(r"TOTAL \([A-Z]{3}\)", x["label"].upper()))]
    # Blank tax/discount fields are not evidence of zero.
    if (len(taxes) == 1 and taxes[0]["value"] is not None and
            len(subtotals) == 1 and subtotals[0]["value"] is not None and not discounts):
        if abs(net + Decimal(taxes[0]["value"]) - Decimal(subtotals[0]["value"])) > TOLERANCE:
            issue(result, "DOCUMENT_TOTAL_MISMATCH", "Net goods plus tax differs from PO subtotal.")
    else:
        issue(result, "DOCUMENT_TOTAL_UNVERIFIED",
              "Tax, discount or subtotal needs review; blank values are not assumed to be zero.")


def find_tesseract(explicit=None):
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Tesseract executable not found: {path}")
        return str(path.resolve())
    found = shutil.which("tesseract")
    if found:
        return found
    for variable, suffix in (("LOCALAPPDATA", "Programs/Tesseract-OCR/tesseract.exe"),
                             ("ProgramFiles", "Tesseract-OCR/tesseract.exe")):
        root = os.environ.get(variable)
        if root:
            path = Path(root) / suffix
            if path.is_file():
                return str(path)
    raise FileNotFoundError("Tesseract not found on PATH or in standard Windows install locations.")


def parse_ocr_tsv(path):
    words = []
    groups = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"level", "page_num", "block_num", "par_num", "line_num", "left", "top",
                    "width", "height", "conf", "text"}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("OCR TSV is missing required columns.")
        for row in reader:
            if None in row or any(row.get(key) is None for key in required):
                raise ValueError("OCR TSV contains an incomplete or oversized row.")
            if row["level"] != "5":
                continue
            text = (row["text"] or "").strip()
            if not text:
                continue
            confidence = float(row["conf"])
            bbox = [int(row[key]) for key in ("left", "top", "width", "height")]
            if not math.isfinite(confidence) or not 0 <= confidence <= 100 or min(bbox) < 0:
                raise ValueError("OCR TSV contains invalid word geometry or confidence.")
            group = tuple(int(row[key]) for key in ("page_num", "block_num", "par_num", "line_num"))
            words.append({"text": text, "confidence": confidence, "bboxPixels": bbox})
            groups.setdefault(group, []).append(text)
    return "\n".join(" ".join(line) for line in groups.values()), words


def ocr_page(page, result, executable):
    evidence = {"page": page.number + 1, "method": "TESSERACT", "language": "eng",
                "dpi": OCR_DPI, "status": "FAILED", "text": "", "words": []}
    result["ocrPages"].append(evidence)
    width = math.ceil(page.rect.width * OCR_DPI / 72)
    height = math.ceil(page.rect.height * OCR_DPI / 72)
    if width <= 0 or height <= 0 or width * height > MAX_OCR_PIXELS:
        issue(result, "OCR_PIXEL_LIMIT", "Page exceeds the OCR render-pixel budget.", page.number + 1)
        return None
    try:
        engine = find_tesseract(executable)
        with tempfile.TemporaryDirectory(prefix="nessco-po-ocr-") as tmp:
            image = Path(tmp) / "page.png"
            output = Path(tmp) / "recognized"
            log = Path(tmp) / "engine.log"
            pixmap = page.get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csGRAY, alpha=False)
            evidence["imageSizePixels"] = [pixmap.width, pixmap.height]
            pixmap.save(image)
            del pixmap
            env = dict(os.environ, OMP_THREAD_LIMIT="1")
            with log.open("wb") as diagnostics:
                process = subprocess.run(
                    [engine, str(image), str(output), "-l", "eng", "--psm", "3", "tsv"],
                    stdout=diagnostics, stderr=diagnostics, timeout=OCR_TIMEOUT,
                    check=False, env=env,
                )
            if process.returncode:
                with log.open("rb") as diagnostics:
                    detail = diagnostics.read(1500).decode("utf-8", errors="replace").strip()
                issue(result, "OCR_ENGINE_FAILED",
                      f"Tesseract exited {process.returncode}: {detail}", page.number + 1)
                return None
            tsv = output.with_suffix(".tsv")
            if not tsv.is_file():
                issue(result, "OCR_OUTPUT_MISSING", "Tesseract produced no TSV evidence.", page.number + 1)
                return None
            if tsv.stat().st_size > MAX_OCR_OUTPUT_BYTES:
                issue(result, "OCR_OUTPUT_LIMIT", "OCR evidence exceeds the output limit.", page.number + 1)
                return None
            text, words = parse_ocr_tsv(tsv)
    except subprocess.TimeoutExpired:
        issue(result, "OCR_TIMEOUT", f"OCR exceeded {OCR_TIMEOUT} seconds.", page.number + 1)
        return None
    except FileNotFoundError as error:
        issue(result, "OCR_ENGINE_OR_FILE_MISSING", str(error), page.number + 1)
        return None
    except (OSError, RuntimeError, ValueError, csv.Error) as error:
        issue(result, "OCR_PROCESSING_FAILED", str(error), page.number + 1)
        return None
    evidence.update(text=text, words=words)
    if not words:
        evidence["status"] = "EMPTY"
        issue(result, "OCR_NO_TEXT", "OCR found no readable words; page requires review.", page.number + 1)
        return None
    evidence["status"] = "EXTRACTED_FOR_REVIEW"
    evidence["meanWordConfidence"] = round(sum(w["confidence"] for w in words) / len(words), 2)
    if any(w["confidence"] < 80 for w in words):
        issue(result, "OCR_LOW_CONFIDENCE", "One or more OCR words score below 80/100.", page.number + 1)
    issue(result, "OCR_TABLE_REVIEW_REQUIRED",
          "OCR text is evidence only; scanned line-item tables are not reconstructed or approved.",
          page.number + 1)
    return text


def has_large_image(page):
    area = page.rect.get_area()
    return area > 0 and any(pymupdf.Rect(image["bbox"]).get_area() / area >= 0.5
                            for image in page.get_image_info())


def review_pdf(path, expected_project, *, ocr=False, tesseract=None):
    path = Path(path)
    result = {
        "schemaVersion": SCHEMA_VERSION,
        "sourcePath": str(path.resolve()),
        "sha256": None,
        "expectedProject": expected_project,
        "projectCandidates": [],
        "poCandidates": [],
        "currencyCandidates": [],
        "headerEvidence": [],
        "ocrPages": [],
        "reviewState": "NEEDS_REVIEW",
        "route": "MANUAL_REVIEW",
        "publishable": False,
        "lines": [],
        "tableNotes": [],
        "printedTotals": [],
        "issues": [],
    }
    if path.suffix.lower() != ".pdf":
        issue(result, "NOT_PDF", "Input must be a PDF file.")
        return result
    if path.stat().st_size > MAX_BYTES:
        issue(result, "FILE_SIZE_LIMIT", f"File exceeds {MAX_BYTES} bytes; split before review.")
        return result
    with path.open("rb") as handle:
        content = handle.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        issue(result, "FILE_SIZE_LIMIT", "File grew past the size limit during reading.")
        return result
    result["sha256"] = hashlib.sha256(content).hexdigest()
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError) as error:
        issue(result, "PDF_OPEN_FAILED", str(error))
        return result
    with document:
        result["pageCount"] = len(document)
        if document.needs_pass:
            issue(result, "PDF_ENCRYPTED", "Password-protected PDF needs an approved unlock process.")
            return result
        if len(document) > MAX_PAGES:
            issue(result, "PAGE_LIMIT", f"Document exceeds {MAX_PAGES} pages; not partially parsed.")
            return result
        texts = []
        ocr_needed = False
        ocr_incomplete = False
        for page in document:
            text = page.get_text(sort=True)
            low_text = len(re.sub(r"\s", "", text)) < 40
            tables = []
            if not low_text:
                with redirect_stdout(sys.stderr):
                    tables = page.find_tables().tables
            for table_index, table in enumerate(tables, 1):
                rows = table.extract()
                if not parse_table(result, rows, page.number + 1, table_index):
                    amount_evidence = {}
                    if table.col_count == 2:
                        for index, table_row in enumerate(table.rows):
                            cell = table_row.cells[1]
                            if cell is not None:
                                words = sorted(page.get_text("words", clip=cell),
                                               key=lambda word: (word[1], word[0]))
                                # Only intact numeric words qualify; do not join split digits.
                                if len(words) == 2 and words[0][4] == "$":
                                    amount_evidence[index] = "$ " + words[1][4]
                                elif len(words) == 1:
                                    amount_evidence[index] = words[0][4]
                    parse_totals(result, rows, page.number + 1, amount_evidence)
            # A full-page scan may have a watermark/header but no body text layer.
            if low_text or has_large_image(page):
                ocr_needed = True
                if ocr:
                    recognized = ocr_page(page, result, tesseract)
                    if recognized is None:
                        ocr_incomplete = True
                    else:
                        text = recognized if low_text else text + "\n" + recognized
                else:
                    ocr_incomplete = True
                    issue(result, "PAGE_NEEDS_OCR",
                          "Page lacks sufficient text or contains a large image; OCR is disabled.",
                          page.number + 1)
            texts.append(text)
        text = "\n".join(texts)
        for page_number, page_text in enumerate(texts, 1):
            for line in page_text.splitlines():
                if re.search(r"(?:^|\s)(?:TO:|P\.O\. DATE|SI PROJECT NO|PROJECT NO:|"
                             r"SI Project No\. / Name:|PAYMENT TERMS)", line, re.I):
                    result["headerEvidence"].append({"page": page_number, "text": clean(line)})
        issue(result, "HEADER_REVIEW_REQUIRED",
              "Supplier, dates, terms and revisions remain raw evidence, not verified master data.")
        if not re.search(r"\bPURCHASE\s+ORDER\b", text, re.I):
            issue(result, "NOT_CONFIRMED_PO", "Document does not contain a purchase-order heading.")
        result["poCandidates"] = sorted(set(re.findall(r"\b\d{9}\b", text)))
        if len(result["poCandidates"]) != 1:
            issue(result, "PO_ID_AMBIGUOUS", "A single nine-digit PO candidate could not be confirmed.")
        filename_ids = set(re.findall(r"(?i)\bPO[- ]?(\d{9})\b", path.stem))
        if filename_ids and filename_ids != set(result["poCandidates"]):
            issue(result, "FILENAME_PO_CONFLICT", "Filename and document PO candidates disagree.")
        result["projectCandidates"] = project_candidates(text)
        if result["projectCandidates"] != [expected_project]:
            issue(result, "PROJECT_UNVERIFIED",
                  "Document project candidates do not uniquely match the supplied project.")
        result["currencyCandidates"] = sorted(set(re.findall(r"\b(?:USD|GBP|EUR)\b", text)))
        if len(result["currencyCandidates"]) != 1:
            issue(result, "CURRENCY_UNVERIFIED", "Currency code is absent or ambiguous; '$' is insufficient.")
        validate(result)
        if ocr_needed:
            result["route"] = "OCR_REQUIRED" if ocr_incomplete else "OCR_EXTRACTED_FOR_REVIEW"
        elif result["lines"]:
            result["route"] = "EXTRACTED_FOR_REVIEW"
    return result


def review_staging(staging, project):
    """One manual batch of ERP-owned copies; no cloud APIs or production writes."""
    staging = Path(staging).resolve(strict=True)
    if staging.name != "Houston Operations ERP - ERP Staging":
        raise ValueError("Select the confirmed Houston Operations ERP - ERP Staging library root.")
    processing = staging / "Processing"
    if processing.is_symlink() or processing.resolve(strict=True).parent != staging:
        raise ValueError("Processing must be a direct, non-linked folder inside ERP Staging.")
    files = sorted((p for p in processing.iterdir() if p.suffix.lower() == ".pdf"),
                   key=lambda p: p.name.lower())
    if not files:
        raise ValueError("No PDF files found directly inside ERP Staging/Processing.")
    if len(files) > MAX_FILES:
        raise ValueError(f"Found {len(files)} PDFs; this pilot accepts at most {MAX_FILES} per run.")
    if any(p.is_symlink() or not p.is_file() or p.resolve().parent != processing.resolve()
           for p in files):
        raise ValueError("Processing inputs must be regular, non-linked PDF files.")
    results = []
    for source in files:
        before = source.stat()
        if before.st_size > MAX_BYTES:
            raise ValueError(f"{source.name}: exceeds the {MAX_BYTES}-byte input limit.")
        with source.open("rb") as handle:
            content = handle.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError(f"{source.name}: grew past the input limit.")
        after = source.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"{source.name}: changed during reading; wait for sync and retry.")
        if re.search(r"\b(?:quotation|quote|rfq)\b", source.stem.replace("_", " "), re.I):
            result = {
                "schemaVersion": SCHEMA_VERSION, "sourcePath": str(source),
                "sha256": hashlib.sha256(content).hexdigest(), "expectedProject": project,
                "reviewState": "NEEDS_REVIEW", "publishable": False,
                "route": "SUPPORTING_DOCUMENT_REVIEW", "lines": [], "issues": [{
                    "code": "QUOTATION_FILENAME_HINT",
                    "message": "Filename suggests quotation/RFQ; not processed as an issued PO.",
                }],
            }
        else:
            with tempfile.TemporaryDirectory(prefix="nessco-po-snapshot-") as tmp:
                snapshot = Path(tmp) / source.name
                snapshot.write_bytes(content)
                result = review_pdf(snapshot, project, ocr=True)
                result["sourcePath"] = str(source)
        results.append(result)

    output_root = staging / "PO Review Results"
    if output_root.is_symlink():
        raise ValueError("PO Review Results must not be a linked directory.")
    output_root.mkdir(exist_ok=True)
    if output_root.resolve().parent != staging:
        raise ValueError("Output directory must remain inside ERP Staging.")
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12]
    destination = output_root / batch_id
    destination.mkdir()
    report = {
        "schemaVersion": SCHEMA_VERSION, "batchId": batch_id,
        "createdUtc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Manual bridge pilot. Not an ERP import or financial approval.",
        "documents": results,
    }
    rows = []
    for result in results:
        values = (Path(result["sourcePath"]).name, result["route"], str(len(result["lines"])),
                  "; ".join(i["code"] for i in result["issues"]))
        rows.append("<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in values) + "</tr>")
    summary = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        "<title>ERP PO Review - manual pilot</title>"
        "<body><h1>PO review - manual bridge pilot</h1>"
        "<p>All documents need review. Nothing is approved or imported into ERP lists.</p>"
        "<p>Scanned text is evidence only; scanned table reconstruction is not implemented.</p>"
        "<table border=\"1\"><tr><th>File</th><th>Route</th><th>Native line candidates</th>"
        "<th>Findings</th></tr>" + "".join(rows) +
        "</table><p>Detailed evidence is in review.json in this folder.</p></body></html>"
    )
    # Publish each complete file under its final extension only after copying.
    with tempfile.TemporaryDirectory(prefix="nessco-po-report-") as tmp:
        for name, text in (("review.json", json.dumps(report, indent=2) + "\n"),
                           ("summary.html", summary)):
            local = Path(tmp) / name
            local.write_text(text, encoding="utf-8")
            pending = destination / (name + ".pending")
            shutil.copyfile(local, pending)
            pending.rename(destination / name)
    print(f"Review output: {destination}")
    print(f"Documents: {len(results)}; native line candidates: "
          f"{sum(len(r['lines']) for r in results)}. All NEEDS_REVIEW.")
    print("Local reports saved. Verify OneDrive upload separately; no ERP list records were created.")
    return 0 if all(r["route"] in ("EXTRACTED_FOR_REVIEW", "OCR_EXTRACTED_FOR_REVIEW",
                                 "SUPPORTING_DOCUMENT_REVIEW") for r in results) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="Expected project ID, independently verified.")
    parser.add_argument("--output", type=Path, help="New JSON report; never overwritten.")
    parser.add_argument("--staging", type=Path, help="Run one manual batch in the verified ERP staging library.")
    parser.add_argument("--ocr", action="store_true", help="Enable local English Tesseract fallback.")
    parser.add_argument("--tesseract", type=Path, help="Explicit path to the Tesseract executable.")
    parser.add_argument("pdfs", nargs="*", type=Path)
    args = parser.parse_args(argv)
    if args.tesseract and not args.ocr:
        parser.error("--tesseract requires --ocr.")
    if not re.fullmatch(PROJECT_ID, args.project):
        parser.error("Unsupported project ID format.")
    if args.staging:
        if args.pdfs or args.output or args.ocr or args.tesseract:
            parser.error("--staging cannot be combined with individual-file/OCR arguments.")
        try:
            return review_staging(args.staging, args.project)
        except (OSError, ValueError) as error:
            parser.exit(2, f"Staging review failed: {error}\n")
    if not args.output or not args.pdfs:
        parser.error("Supply --output and at least one PDF, or use --staging.")
    if len(args.pdfs) > MAX_FILES:
        parser.error(f"Review at most {MAX_FILES} PDFs per batch.")
    if len({p.resolve() for p in args.pdfs}) != len(args.pdfs):
        parser.error("Duplicate input paths are not allowed.")
    samples = Path(__file__).resolve().parent / "samples"
    output = args.output.resolve()
    if samples not in output.parents or output.suffix.lower() != ".json":
        parser.error("Store the private JSON report inside the gitignored samples directory.")
    if output.exists():
        parser.error("Output exists; choose a new report path.")
    try:
        results = [review_pdf(p, args.project, ocr=args.ocr, tesseract=args.tesseract)
                   for p in args.pdfs]
        report = {"schemaVersion": SCHEMA_VERSION, "documents": results}
        with output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
    except OSError as error:
        parser.exit(2, f"PO review failed: {error}\n")
    summary = {
        "documents": len(results),
        "lines": sum(len(r["lines"]) for r in results),
        "routes": dict(Counter(r["route"] for r in results)),
        "issues": dict(Counter(i["code"] for r in results for i in r["issues"])),
    }
    print(json.dumps(summary))
    return 0 if all(r["route"] in ("EXTRACTED_FOR_REVIEW", "OCR_EXTRACTED_FOR_REVIEW")
                    for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
'@
$workerSource = @'
"""Bounded scheduled consumer of ERP-owned PDF jobs. No cloud credentials or APIs."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

import review_po_pdfs as reader

PROTOCOL = "ERP-PO-AUTOMATION-1"
CONTENT_PROTOCOL = "ERP-DOCUMENT-CONTENT-1"
MAX_RESULT_BYTES = 1024 * 1024
MAX_NOTE_CHARS = 50000
MAX_LINES = 200
SYNC_WAIT_SECONDS = 60
SYNC_POLL_INTERVAL = 5
JOB_ID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}-[0-9]{18}"


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def atomic_json(path, value):
    pending = path.with_suffix(path.suffix + ".pending")
    if (path.is_symlink() or pending.is_symlink() or
            pending.resolve().parent != path.parent.resolve()):
        raise ValueError("Linked report/state files are not allowed.")
    data = encode(value).encode("ascii")
    if len(data) > MAX_RESULT_BYTES:
        raise ValueError("Result exceeds the 1 MB automation limit.")
    with pending.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    pending.replace(path)


def contained(path, root):
    if path.is_symlink() or path.resolve().parent != root.resolve():
        raise ValueError(f"Linked/outside path is not allowed: {path.name}")
    return path


@contextmanager
def exclusive_lock(path):
    """OS lock is released even if the task crashes; no stale lock directory."""
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def read_manifest(job):
    path = contained(job / "manifest.json", job)
    if path.stat().st_size > 16384:
        raise ValueError("Job manifest exceeds 16 KB.")
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or any(not isinstance(manifest.get(key), str) for key in (
            "schemaVersion", "jobId", "projectNumber", "sourceName", "sourcePath",
            "sourceModified", "sourceLibraryRoot")):
        raise ValueError("Manifest requires string-valued identity, project, and source fields.")
    if manifest.get("schemaVersion") not in (PROTOCOL, CONTENT_PROTOCOL) or manifest.get("jobId") != job.name:
        raise ValueError("Manifest protocol or job identity does not match the job folder.")
    if not re.fullmatch(JOB_ID, job.name):
        raise ValueError("Invalid job identity.")
    uuid.UUID(job.name[:36])
    project = manifest.get("projectNumber", "")
    if not re.fullmatch(r"(?:\d{6}[A-Z]*|NES-AMS\d{4})", project):
        raise ValueError("Manifest project number is invalid.")
    name = manifest.get("sourceName", "")
    content_job = manifest["schemaVersion"] == CONTENT_PROTOCOL
    supported_content = (
        manifest.get("documentFamily") == "PURCHASE_REQUISITION" and name.lower().endswith(".xlsx") or
        manifest.get("documentFamily") == "INVOICE" and name.lower().endswith(".pdf"))
    if ((not supported_content if content_job else not re.fullmatch(r"PO[0-9 _-].*\.pdf", name, re.I)) or
            any(c in name for c in '\\/:*?"<>|') or name in (".", "..")):
        raise ValueError("Manifest source filename is not a supported PO PDF name.")
    source_path = manifest.get("sourcePath", "")
    library_root = manifest.get("sourceLibraryRoot", "")
    if (not re.fullmatch(r"/sites/SystemsIntegrationProjects/(?:\d{6}(?: Projects)?|900000 Projects Dubai)",
                         library_root, re.I) or
            not source_path.startswith(library_root + "/") or
            source_path[len(library_root) + 1:].split("/")[0].split(" ")[0].upper() != project.upper() or
            source_path.rsplit("/", 1)[-1] != name):
        raise ValueError("Manifest source path does not match the allowed library/project/file.")
    size = manifest.get("sourceBytes")
    if type(size) is not int or not 0 < size <= reader.MAX_BYTES:
        raise ValueError("Manifest size must be a positive integer within the PDF size limit.")
    modified = manifest.get("sourceModified", "")
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Manifest modification time needs a timezone.")
    # SharePoint ticks are 100 ns intervals since 0001-01-01.
    delta = stamp.astimezone(timezone.utc) - datetime(1, 1, 1, tzinfo=timezone.utc)
    ticks = ((delta.days * 86400 + delta.seconds) * 10_000_000 +
             delta.microseconds * 10)
    fraction = re.search(r"\.(\d+)", modified)
    if fraction:
        if len(fraction[1]) > 7:
            raise ValueError("Modification time exceeds SharePoint's 100 ns precision.")
        ticks += int(fraction[1][6]) if len(fraction[1]) == 7 else 0
    if str(ticks) != job.name[37:]:
        raise ValueError("Job identity does not match its source modification time.")
    return manifest


def note(value):
    text = encode(value)
    if len(text) > MAX_NOTE_CHARS:
        raise ValueError("Evidence exceeds the 50,000-character SharePoint note limit.")
    return text


def read_synced_input(source, expected_bytes):
    deadline = time.monotonic() + SYNC_WAIT_SECONDS
    while True:
        try:
            before = source.stat()
            if before.st_size != expected_bytes:
                raise ValueError("Input is not fully synced: byte count differs from the manifest.")
            with source.open("rb") as handle:
                content = handle.read(reader.MAX_BYTES + 1)
            after = source.stat()
            if (len(content) != expected_bytes or
                    (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)):
                raise ValueError("Input changed during reading; wait for OneDrive.")
            return content
        except (OSError, ValueError):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            time.sleep(min(SYNC_POLL_INTERVAL, remaining))


def process_job(job):
    manifest = read_manifest(job)
    content_job = manifest["schemaVersion"] == CONTENT_PROTOCOL
    source = contained(job / ("input.bin" if content_job else "input.pdf"), job)
    content = read_synced_input(source, manifest["sourceBytes"])
    if content_job:
        import document_content
        extracted = document_content.extract(
            content, manifest["sourceName"], manifest["projectNumber"], manifest["documentFamily"])
        if extracted["outcome"] == "READY":
            header = extracted["header"]
            if manifest["documentFamily"] == "PURCHASE_REQUISITION":
                header["requisitionNumber"] = "PR " + header["requisitionNumber"].upper()
                for field in ("description", "supplier1", "supplier2", "requester", "approver"):
                    header.setdefault(field, "")
            else:
                for field in ("netAmount", "taxAmount", "grossAmount"):
                    header[field] = float(header[field])
                header.setdefault("poNumber", "")
        message = extracted["message"]
        if len(message) > 4000:
            extracted["message"] = message[:3900] + " [Truncated summary; full field evidence retained in result.json.]"
        output = {
            **extracted, "schemaVersion": CONTENT_PROTOCOL, "jobId": job.name,
            "projectNumber": manifest["projectNumber"], "sourcePath": manifest["sourcePath"],
            "sourceModified": manifest["sourceModified"], "documentFamily": manifest["documentFamily"],
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        if len(output.get("lines", [])) > MAX_LINES:
            raise ValueError("Document exceeds the bounded 200-line import limit.")
        atomic_json(contained(job / "result.json", job), output)
        return
    with tempfile.TemporaryDirectory(prefix="nessco-po-job-") as tmp:
        snapshot = Path(tmp) / manifest["sourceName"]
        snapshot.write_bytes(content)
        report = reader.review_pdf(snapshot, manifest["projectNumber"], ocr=True)
    report["sourcePath"] = manifest["sourcePath"]
    report["sourceModified"] = manifest["sourceModified"]
    if len(report["lines"]) > MAX_LINES:
        raise ValueError(f"PDF exceeds the {MAX_LINES}-line review limit.")
    lines = []
    for line in report["lines"]:
        key = f"{job.name}|p={line['page']}|t={line['table']}|r={line['tableRow']}"
        payload = {"key": key, "evidenceJson": note(line),
                   "itemNumber": line["printedItemNumber"], "description": line["description"],
                   "partNumber": line["vendorPartNumber"], "qty": line["qty"],
                   "unitPrice": line["unitPrice"], "lineTotal": line["lineTotal"], "uom": line["uom"]}
        if (len(payload["description"]) > MAX_NOTE_CHARS or
                any(value is not None and len(value) > 255 for key, value in payload.items()
                    if key not in ("description", "evidenceJson"))):
            raise ValueError("A line exceeds the SharePoint field size limit.")
        lines.append(payload)
    if len({line["key"] for line in lines}) != len(lines):
        raise ValueError("Duplicate line evidence identities.")
    metadata = {key: value for key, value in report.items() if key not in ("lines", "ocrPages")}
    # Full OCR text/word boxes stay in a separate report, not a SharePoint note field.
    metadata["ocrPageCount"] = len(report["ocrPages"])
    metadata["lineCount"] = len(lines)
    metadata["jobId"] = job.name
    output = {
        "schemaVersion": PROTOCOL, "jobId": job.name, "outcome": "NEEDS_REVIEW",
        "projectNumber": manifest["projectNumber"], "sourcePath": manifest["sourcePath"],
        "sourceModified": manifest["sourceModified"],
        "sha256": hashlib.sha256(content).hexdigest(), "publishable": False,
        "route": report["route"], "metadataJson": note(metadata), "lines": lines,
        "message": "Evidence only. Not approved; no ERP PO Lines or financial totals updated.",
    }
    # Check all sizes before publishing either complete file.
    if len(encode(report)) > MAX_RESULT_BYTES or len(encode(output)) > MAX_RESULT_BYTES:
        raise ValueError("Evidence exceeds the 1 MB result limit.")
    atomic_json(contained(job / "review.json", job), report)
    # Self-contained commit: importer needs only result.json, never a racing second file.
    atomic_json(contained(job / "result.json", job), output)


def run(staging, state):
    staging = Path(staging).resolve(strict=True)
    if staging.name != "Houston Operations ERP - ERP Staging":
        raise ValueError("Select the confirmed ERP Staging library root.")
    automation = contained(staging / "PO Automation", staging)
    jobs = contained(automation / "Jobs", automation)
    if not jobs.is_dir():
        raise FileNotFoundError("PO Automation/Jobs is missing. Run the intake flow setup first.")
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    failures = 0
    handled = 0
    with exclusive_lock(state / "worker.lock"):
        for job in sorted(jobs.iterdir(), key=lambda p: p.name):
            try:
                contained(job, jobs)
                if not job.is_dir() or not re.fullmatch(JOB_ID, job.name):
                    raise ValueError("Unexpected entry in the job queue.")
                result_path = contained(job / "result.json", job)
                if result_path.exists():
                    if result_path.stat().st_size > MAX_RESULT_BYTES:
                        raise ValueError("Existing result exceeds the size limit.")
                    existing = json.loads(result_path.read_text(encoding="utf-8"))
                    if (not isinstance(existing, dict) or existing.get("jobId") != job.name or
                            existing.get("schemaVersion") not in (PROTOCOL, CONTENT_PROTOCOL) or
                            existing.get("outcome") not in ("READY", "UNSUPPORTED", "NEEDS_REVIEW", "WORKER_FAILED")):
                        raise ValueError("Invalid existing result; not overwritten.")
                    continue
                if not contained(job / "manifest.json", job).exists():
                    continue  # Intake publishes the manifest last.
                attempt_path = contained(state / (job.name + ".json"), state)
                if attempt_path.exists():
                    if attempt_path.stat().st_size > MAX_RESULT_BYTES:
                        raise ValueError("Attempt state exceeds the size limit.")
                    attempt_state = json.loads(attempt_path.read_text())
                    attempts = attempt_state.get("attempts") if isinstance(attempt_state, dict) else None
                    if type(attempts) is not int or attempts < 0:
                        raise ValueError("Invalid attempt state; repair this job's state explicitly.")
                else:
                    attempts = 0
            except (OSError, ValueError) as error:
                failures += 1
                print(f"{job.name}: queue/state validation failed: {type(error).__name__}: {error}",
                      file=sys.stderr)
                continue
            if handled == reader.MAX_FILES:
                break
            handled += 1
            try:
                process_job(job)
                print(f"{job.name}: result committed; check cloud processing status.")
            except (OSError, ValueError, RuntimeError) as error:
                failures += 1
                attempts += 1
                message = f"{type(error).__name__}: {error}"
                atomic_json(attempt_path, {"attempts": attempts, "lastError": message,
                                          "lastAttemptUtc": datetime.now(timezone.utc).isoformat()})
                print(f"{job.name}: attempt {attempts} failed: {message}", file=sys.stderr)
                if attempts >= 3:
                    atomic_json(result_path, {
                        "schemaVersion": PROTOCOL, "jobId": job.name,
                        "outcome": "WORKER_FAILED", "message": message[:4000],
                    })
    print(f"Jobs attempted: {handled}; failed attempts: {failures}. Verify cloud flow run history.")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    return run(args.staging, args.state)


if __name__ == "__main__":
    sys.exit(main())
'@
$contentSource = @'
"""Conservative, local-only PR XLSX and native-text invoice PDF extraction.

``extract(bytes, source_name, project, family)`` returns JSON-compatible data.
READY means every substantive PR row, or every required invoice total/date,
passed validation. Review results retain raw PR cells and field-level invoice
evidence, never complete PDF text (which can contain payment instructions).
Only the two sample-verified PR tables and issued Nessco/QPS layouts are
supported. No OCR, formula evaluation, shifted-column repair, or cloud access.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import PurePosixPath
import posixpath
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 20 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_MEMBER = 8 * 1024 * 1024
MAX_MEMBERS = 512
MAX_CELLS = 100_000
MAX_ROWS = 10_000
MAX_COLUMNS = 64
MAX_SHEETS = 16
MAX_TEXT = 16_384
MAX_PAGES = 20
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NOTES = "PLEASE INCLUDE ADDITIONAL NOTES / DELIVERY TIME REQUIREMENTS"
LAYOUT8 = ("ITEM", "QTY", "UOM", "SYSTEM", "SUB-CODE", "PART NUMBER",
           "ITEM DESCRIPTION", NOTES)
LAYOUT9 = ("ITEM", "QUANTITY", "UOM", "SYSTEM", "MANUFACTURER",
           "MODEL NUMBER", "VENDOR PART NUMBER", "ITEM DESCRIPTION", NOTES)
LINE_FIELDS = ("qty", "uom", "system", "manufacturer", "model",
               "vendorPartNumber", "description", "notes")
PROJECT = r"\d{6}(?:[A-Za-z]+)?"


def _norm(value):
    return " ".join(value.upper().split()).rstrip(":").strip()


def _result(outcome, message, header=None, lines=None, evidence=None):
    return {"outcome": outcome, "message": message, "header": header or {},
            "lines": lines or [], "evidence": evidence or {}}


def _decimal(value):
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value.strip()):
        raise ValueError("Not a plain numeric value")
    number = Decimal(value)
    if not number.is_finite() or abs(number) > Decimal("1e15"):
        raise ValueError("Number exceeds bounds")
    return number


def _iso_date(value):
    value = re.sub(r"\bSept\b", "Sep", value.strip(), flags=re.I)
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%B-%Y", "%d %b %Y",
                "%d %B %Y", "%B %d, %Y", "%b %d, %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _xml(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("DTD/entity XML is not supported")
    return ET.fromstring(data)


def _column(ref):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", ref)
    if not match:
        raise ValueError("Invalid cell reference")
    col = 0
    for char in match[1]:
        col = col * 26 + ord(char) - 64
    row = int(match[2])
    if col > MAX_COLUMNS or row > MAX_ROWS:
        raise ValueError("Cell bounds exceeded")
    return row, col


def _workbook(content):
    """Read bounded OOXML; never extract files or follow external links."""
    with ZipFile(BytesIO(content)) as archive:
        members = archive.infolist()
        names = [m.filename for m in members]
        if (len(members) > MAX_MEMBERS or len(names) != len(set(names)) or
                sum(m.file_size for m in members) > MAX_EXPANDED or
                any(m.file_size > MAX_MEMBER or m.flag_bits & 1 for m in members)):
            raise ValueError("ZIP duplicate, encrypted member, or expanded size bound")
        if any(n.startswith("/") or "\\" in n or ".." in n.split("/") for n in names):
            raise ValueError("Unsafe ZIP member path")

        def read(name):
            with archive.open(name) as handle:
                data = handle.read(MAX_MEMBER + 1)
            if len(data) > MAX_MEMBER:
                raise ValueError("Expanded member size bound")
            return _xml(data)

        book = read("xl/workbook.xml")
        epoch1904 = book.find("s:workbookPr", NS)
        epoch1904 = (epoch1904 is not None and
                     epoch1904.get("date1904") in ("1", "true"))
        rels = {}
        for rel in read("xl/_rels/workbook.xml.rels"):
            if not rel.get("Type", "").endswith("/worksheet"):
                continue
            if rel.get("Id") in rels:
                raise ValueError("Duplicate workbook relationship")
            target = rel.get("Target", "")
            if rel.get("TargetMode") == "External":
                continue
            path = posixpath.normpath(posixpath.join("xl", target))
            if target.startswith("/xl/"):
                path = target.lstrip("/")
            if not path.startswith("xl/") or ".." in target.split("/"):
                raise ValueError("Unsafe worksheet relationship")
            rels[rel.get("Id")] = path
        strings = []
        if "xl/sharedStrings.xml" in names:
            for si in read("xl/sharedStrings.xml"):
                text = "".join(t.text or "" for t in si.findall(".//s:t", NS))
                if len(strings) >= MAX_CELLS or len(text) > MAX_TEXT:
                    raise ValueError("Shared string bounds exceeded")
                strings.append(text)
        sheets = book.findall("s:sheets/s:sheet", NS)
        if len(sheets) > MAX_SHEETS:
            raise ValueError("Sheet bounds exceeded")
        output, count, seen_paths = [], 0, set()
        for sheet in sheets:
            path = rels.get(sheet.get(f"{{{REL_NS}}}id"))
            if not path or not path.startswith("xl/worksheets/") or path in seen_paths:
                raise ValueError("Missing, duplicate or unsupported worksheet relationship")
            seen_paths.add(path)
            root = read(path)
            rows, formulas, seen_rows = {}, set(), set()
            for row in root.findall("s:sheetData/s:row", NS):
                number = int(row.get("r", "0"))
                if not 1 <= number <= MAX_ROWS or number in seen_rows:
                    raise ValueError("Duplicate or out-of-bounds row")
                seen_rows.add(number)
                cells = {}
                for cell in row.findall("s:c", NS):
                    count += 1
                    r, col = _column(cell.get("r", ""))
                    if count > MAX_CELLS or r != number or col in cells:
                        raise ValueError("Duplicate cell or cell bounds exceeded")
                    value = cell.find("s:v", NS)
                    text = value.text or "" if value is not None else ""
                    kind = cell.get("t")
                    if kind == "s":
                        if not text.isdigit() or int(text) >= len(strings):
                            raise ValueError("Invalid shared string index")
                        text = strings[int(text)]
                    elif kind == "inlineStr":
                        text = "".join(t.text or "" for t in cell.findall("s:is//s:t", NS))
                    elif kind in ("e", "b"):
                        formulas.add((r, col))
                    elif kind not in (None, "n", "str", "d"):
                        raise ValueError("Unsupported cell type")
                    if len(text) > MAX_TEXT:
                        raise ValueError("Cell text bounds exceeded")
                    if cell.find("s:f", NS) is not None:
                        formulas.add((r, col))
                    cells[col] = text
                rows[number] = cells
            output.append((sheet.get("name", ""), rows, formulas))
        return output, epoch1904


def _pr(content, source_name, project):
    sheets, epoch1904 = _workbook(content)
    issues, candidates = [], []
    for name, rows, formulas in sheets:
        for row_number, cells in rows.items():
            if _norm(cells.get(1, "")) == "ITEM" and any(
                    _norm(v) in ("QTY", "QUANTITY") for v in cells.values()):
                candidates.append((name, rows, formulas, row_number, cells))
    if len(candidates) != 1:
        return _result("NEEDS_REVIEW", "Expected one unambiguous PR table",
                       evidence={"tableCount": len(candidates)})
    name, rows, formulas, start, labels = candidates[0]
    last_label = max((c for c, v in labels.items() if v.strip()), default=0)
    normalized = tuple(_norm(labels.get(i, "")) for i in range(1, last_label + 1))
    # NOTES is also accepted as the explicit short label, not a positional guess.
    normalized = tuple(NOTES if v == "NOTES" else v for v in normalized)
    if normalized not in (LAYOUT8, LAYOUT9):
        return _result("UNSUPPORTED", "Unverified PR column labels",
                       evidence={"sheet": name, "labels": list(normalized)})
    width = len(normalized)
    header = {}
    matches = re.findall(r"(?<![A-Za-z0-9])PR[\s_-]*(" + PROJECT +
                         r"\s*-\s*\d+)(?!\d)", source_name, re.I)
    if len(matches) == 1:
        header["requisitionNumber"] = re.sub(r"\s+", "", matches[0])
        tail = source_name[re.search(r"(?<![A-Za-z0-9])PR[\s_-]*" + re.escape(matches[0]),
                                    source_name, re.I).end():]
        if re.match(r"\s*(?:&|and|/|\+)\s*(?:PR\s*)?\d+", tail, re.I):
            issues.append("Ambiguous multi-PR filename")
    else:
        issues.append("Missing or ambiguous requisition number in filename")
    fields = {
        "SI PROJECT NO. AND NAME": "project",
        "PR DESCRIPTION": "description",
        "RECOMMENDED SUPPLIER 1": "supplier1",
        "RECOMMENDED SUPPLIER 2": "supplier2",
        "PURCHASE REQUESTER": "requester",
        "PROJECT BUDGET APPROVER": "approver",
        "REQUIRED DELIVERY DATE": "requestedDeliveryDate",
    }
    raw_header = {}
    for r, cells in sorted(rows.items()):
        if r >= start:
            break
        for col, label in sorted(cells.items()):
            key = fields.get(_norm(label))
            if not key:
                continue
            # The next nonempty cell must be a value, not the adjacent header.
            right = [(c, v) for c, v in sorted(cells.items()) if c > col and v.strip()]
            c, value = right[0] if right else (col, "")
            if _norm(value) in fields:
                value = ""
            if key in raw_header:
                issues.append(f"Duplicate header label: {key}")
            raw_header[key] = value
            if (r, c) in formulas:
                issues.append(f"Formula/error header: {key}")
            if key == "project":
                continue
            if key == "requestedDeliveryDate":
                parsed = _iso_date(value)
                if not parsed and re.fullmatch(r"\d+(?:\.0+)?", value):
                    serial = int(Decimal(value))
                    if 1 <= serial <= 100000 and (epoch1904 or serial != 60):
                        base = date(1904, 1, 1) if epoch1904 else date(1899, 12, 31)
                        parsed = (base + timedelta(days=serial - (
                            1 if not epoch1904 and serial > 60 else 0))).isoformat()
                if parsed:
                    header[key] = parsed
                elif value.strip():
                    issues.append("Invalid requested delivery date")
            else:
                header[key] = value
    project_values = re.findall(r"(?<![A-Za-z0-9])" + PROJECT +
                                r"(?![A-Za-z0-9])", raw_header.get("project", ""))
    if (not re.fullmatch(PROJECT, project, re.I) or len(project_values) != 1 or
            project_values[0].upper() != project.upper()):
        issues.append("Workbook project missing, ambiguous or mismatched (suffix significant)")
    if matches and matches[0].split("-")[0].strip().upper() != project.upper():
        issues.append("Filename project does not match expected project")
    lines, seen_items, stopped = [], set(), False
    mapping = ({2: "qty", 3: "uom", 4: "system", 6: "vendorPartNumber",
                7: "description", 8: "notes"} if width == 8 else
               dict(zip(range(2, 10), LINE_FIELDS)))
    for r, cells in sorted(rows.items()):
        if r <= start:
            continue
        values = [v for v in cells.values() if v.strip()]
        marker = [v for v in values if re.fullmatch(
            r"\**\s*(?:INSERT ADDITIONAL ROWS ABOVE THIS LINE|ADDITIONAL (?:ROWS|ITEMS))\s*\**",
            _norm(v))]
        if marker:
            stopped = True
            if len(values) != 1:
                issues.append(f"Substantive cells beside stop marker at row {r}")
            break
        if not values and not any(rr == r for rr, _ in formulas):
            continue
        line = {"itemNumber": cells.get(1, ""), "sourceRow": r,
                **{key: "" for key in LINE_FIELDS},
                "rawFields": {str(c): v for c, v in sorted(cells.items()) if v}}
        for col, key in mapping.items():
            line[key] = cells.get(col, "")
        # Sub-Code is not a manufacturer or a model; preserve it without guessing.
        if width == 8:
            line["subCode"] = cells.get(5, "")
        row_issues = []
        try:
            qty = _decimal(line["qty"])
            if qty <= 0:
                raise ValueError("Quantity must be positive")
            numeric = int(qty) if qty == qty.to_integral_value() else float(qty)
            if numeric <= 0:
                raise ValueError("Quantity cannot be represented as a positive JSON number")
            line["qty"] = numeric
        except (ValueError, InvalidOperation):
            row_issues.append("invalid positive quantity")
        item = line["itemNumber"].strip()
        if not re.fullmatch(r"\d+", item) or int(item) < 1 or int(item) in seen_items:
            row_issues.append("invalid or duplicate item number")
        else:
            seen_items.add(int(item))
            if item != str(int(item)):
                row_issues.append("noncanonical item number requires identity review")
            line["itemNumber"] = item
        if not line["description"].strip() or not line["uom"].strip():
            row_issues.append("missing description or UoM; no column shifting attempted")
        if any(len(str(line[key])) > 255 for key in
               ("itemNumber", "uom", "system", "manufacturer", "model", "vendorPartNumber")):
            row_issues.append("destination text field exceeds 255 characters")
        if any(c > width and v.strip() for c, v in cells.items()):
            row_issues.append("unexpected cells beyond verified columns")
        if any(rr == r for rr, _ in formulas):
            row_issues.append("formula or error cell")
        if row_issues:
            line["issues"] = row_issues
            issues.append(f"Ambiguous/invalid substantive row {r}")
        lines.append(line)
    if not stopped:
        issues.append("Missing explicit insert/additional stop marker")
    if not lines:
        issues.append("No substantive PR lines")
    if len(lines) > 200:
        issues.append("Document exceeds the 200-line import limit")
    if any(len(value) > 255 for key, value in header.items() if key != "requestedDeliveryDate"):
        issues.append("Destination header field exceeds 255 characters")
    return _result("NEEDS_REVIEW" if issues else "READY",
                   "; ".join(issues) if issues else "Verified PR table and all substantive rows",
                   header, lines, {"sheet": name, "rawHeader": raw_header})


def _pdf_rows(page):
    words = page.get_text("words")
    if len(words) > 50_000:
        raise ValueError("PDF word bounds exceeded")
    rows = []
    for word in sorted(words, key=lambda w: (w[1], w[0])):
        if not rows or abs(rows[-1][0] - word[1]) > 3:
            rows.append((word[1], [word]))
        else:
            rows[-1][1].append(word)
    return [(y, sorted(words, key=lambda w: w[0])) for y, words in rows]


def _anchors(rows, label, below=False):
    """Values spatially tied to exact labels, never global amount/currency scans."""
    tokens = label.upper().split()
    found = []
    for index, (y, words) in enumerate(rows):
        texts = [w[4].upper() for w in words]
        for offset in range(len(texts) - len(tokens) + 1):
            if texts[offset:offset + len(tokens)] != tokens:
                continue
            last = offset + len(tokens)
            if label == "Date" and offset and texts[offset - 1] == "DUE":
                continue
            if label == "Invoice Number" and last < len(words) and texts[last] == "ON":
                continue
            if below == "either" and last < len(words):
                value = " ".join(w[4] for w in words[last:])
            elif below:
                left = words[offset][0] - 30
                right = words[last][0] - 4 if last < len(words) else words[-1][2] + 115
                if index + 1 < len(rows) and rows[index + 1][0] - y < 35:
                    value = " ".join(w[4] for w in rows[index + 1][1]
                                     if left <= w[0] < right)
                else:
                    value = ""
            else:
                right = float("inf")
                if label == "PO NO." and index:
                    # PO data sits under OTHER INFO, before PAYMENT TERMS.
                    right = next((w[0] for w in rows[index - 1][1]
                                  if w[4] == "PAYMENT"), right)
                value = " ".join(w[4] for w in words[last:] if w[0] < right)
                if label in ("SUB-TOTAL", "TOTAL VAT", "INVOICE TOTAL"):
                    nearby = [w for yy, ww in rows if 0 < abs(yy - y) <= 6
                              for w in ww if w[0] > words[last - 1][2] + 3]
                    if nearby:
                        value = " ".join([value] + [w[4] for w in nearby]).strip()
            if value:
                found.append(value.strip())
    return found


MONEY = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}"


def _invoice(content, source_name, project):
    import pymupdf

    with pymupdf.open(stream=content, filetype="pdf") as document:
        if document.needs_pass or len(document) > MAX_PAGES:
            raise ValueError("Encrypted PDF or page bounds exceeded")
        pages = [_pdf_rows(page) for page in document]
    text_rows = [" ".join(w[4] for w in words) for rows in pages for _, words in rows]
    # Classification uses only text; evidence returned below is strictly allowlisted.
    text = "\n".join(text_rows)
    if re.search(r"\b(?:draft|pro[\s-]?forma|transaction advice|remittance advice)\b",
                 source_name, re.I) or re.search(
                     r"(?im)^(?:DRAFT|PRO[\s-]?FORMA INVOICE|TRANSACTION ADVICE)\b", text):
        return _result("UNSUPPORTED", "Draft or payment/support document, not an issued invoice")
    nessco = ("Nessco" in text and
              any(_anchors(rows, "Invoice #", True) for rows in pages))
    qps = ("QPS Evaluation Services Inc." in text and "Deposit Invoice" in text)
    if not nessco and not qps:
        return _result("UNSUPPORTED", "Unverified issued invoice layout (native text required)")
    header, evidence, issues = {}, {}, []

    def values(label, below=False):
        return [v for rows in pages for v in _anchors(rows, label, below)]

    def assign(key, candidates, parser=lambda v: v):
        parsed = []
        safe = []
        for raw in candidates:
            if re.search(r"\b(?:IBAN|SWIFT|BIC|BANK|ACCOUNT|ROUTING|SORT CODE)\b|"
                         r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,}\b", raw, re.I):
                issues.append(f"Unsafe/non-field content near {key}")
                continue
            safe.append(raw)
            value = parser(raw)
            if value is not None:
                parsed.append(value)
            else:
                issues.append(f"Invalid {key}")
        # Keep only label-associated evidence; no full-page or banking text.
        evidence[key] = safe
        unique = set(parsed)
        if len(unique) == 1:
            header[key] = parsed[0]
        elif len(unique) > 1:
            issues.append(f"Conflicting {key}")

    assign("invoiceNumber", values("Invoice #" if nessco else "Invoice Number", "either"),
           lambda v: v if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9/-]{2,40}", v) else None)
    assign("invoiceDate", values("Date", "either"), _iso_date)
    assign("dueDate", values("DUE DATE", True), _iso_date)
    header["invoiceDirection"] = "CUSTOMER" if nessco else "SUPPLIER"
    if nessco:
        assign("partyReference", values("Bill To", True))
        po = values("PO NO.")
        assign("poNumber", po, lambda v: v if re.fullmatch(r"[A-Za-z0-9 /_.-]{3,80}", v) else None)
        currencies = []
        for key, label in (("netAmount", "SUB-TOTAL"), ("taxAmount", "TOTAL VAT"),
                           ("grossAmount", "INVOICE TOTAL")):
            candidates = values(label)
            amounts = []
            safe_evidence = []
            for raw in candidates:
                # Tax labels include a parenthesized rate; it is not an amount.
                raw = re.sub(r"^\([^)]*\)\s*", "", raw)
                declared = re.match(r"^-\s*(USD|GBP|EUR|CAD)\s+", raw)
                if declared:
                    currencies.append(declared[1])
                    raw = raw[declared.end():]
                match = re.fullmatch(r"(?:(USD|GBP|EUR|CAD)\s+)?(" +
                                     MONEY + r")(?:\s+(USD|GBP|EUR|CAD))?", raw)
                if match:
                    amount = match[2].replace(",", "")
                    try:
                        _decimal(amount)
                    except (ValueError, InvalidOperation):
                        issues.append(f"Out-of-bounds {key}")
                        continue
                    amounts.append(amount)
                    currencies.extend(c for c in (match[1], match[3]) if c)
                    safe_evidence.append(raw)
                else:
                    issues.append(f"Unreliable {key}")
            assign(key, amounts)
            evidence[key] = safe_evidence
        assign("currency", currencies)
        projects = values("PROJECT NUMBER", True)
        if projects and (set(projects) != {project}):
            issues.append("Invoice project mismatch")
        expected = re.fullmatch(r"Invoice\s+(\d+)\.pdf", source_name, re.I)
        if expected and header.get("invoiceNumber") != expected[1]:
            issues.append("Invoice filename/printed number mismatch")
    else:
        header["partyReference"] = "QPS Evaluation Services Inc."
        # The sample explicitly prints USD Amount and TOTAL, but leaves HST
        # blank. Neither net nor zero tax can be inferred from its deposit line.
        if any(re.search(r"\bUSD Amount\b", row, re.I) for row in text_rows):
            header["currency"] = "USD"
            evidence["currency"] = ["USD Amount"]
        totals = values("TOTAL:")
        assign("grossAmount", totals, lambda v: v.replace(",", "") if re.fullmatch(MONEY, v) else None)
    required = ("invoiceNumber", "invoiceDate", "dueDate", "currency",
                "netAmount", "taxAmount", "grossAmount", "partyReference")
    missing = [key for key in required if key not in header]
    if missing:
        issues.append("Missing explicit reliable fields: " + ", ".join(missing))
    if any(isinstance(value, str) and len(value) > 255 for value in header.values()):
        issues.append("Destination invoice field exceeds 255 characters")
    if ("invoiceDate" in header and "dueDate" in header and
            header["dueDate"] < header["invoiceDate"]):
        issues.append("Due date precedes invoice date")
    if all(key in header for key in ("netAmount", "taxAmount", "grossAmount")):
        net, tax, gross = (Decimal(header[key]) for key in
                           ("netAmount", "taxAmount", "grossAmount"))
        if net < 0 or tax < 0 or gross <= 0 or net + tax != gross:
            issues.append("Invoice totals fail arithmetic validation")
    return _result("NEEDS_REVIEW" if issues else "READY",
                   "; ".join(dict.fromkeys(issues)) if issues else
                   "Verified native-text issued invoice and explicit reconciled totals",
                   header, evidence=evidence)


def extract(content: bytes, source_name: str, project: str, family: str) -> dict:
    """Extract supported local documents without performing I/O or guessing.

    Monetary amounts are decimal strings; PR quantities are positive JSON
    numbers when valid. Invalid raw quantities remain strings on review rows.
    ``family`` accepts PR/requisition/purchase requisition or invoice.
    Caller must gate publication on outcome, not on the presence of lines.
    """
    if not isinstance(content, bytes) or not 0 < len(content) <= MAX_BYTES:
        return _result("NEEDS_REVIEW", "Empty, non-bytes or oversized input")
    if not all(isinstance(v, str) for v in (source_name, project, family)):
        return _result("NEEDS_REVIEW", "Source name, project and family must be strings")
    name = PurePosixPath(source_name.replace("\\", "/")).name
    kind = re.sub(r"[\s_-]", "", family).lower()
    try:
        if kind in ("pr", "requisition", "purchaserequisition") and name.lower().endswith(".xlsx"):
            return _pr(content, name, project)
        if kind == "invoice" and name.lower().endswith(".pdf"):
            return _invoice(content, name, project)
        return _result("UNSUPPORTED", "Unsupported document family or extension")
    except (BadZipFile, ET.ParseError, KeyError, ValueError, InvalidOperation,
            OverflowError, RuntimeError, OSError, NotImplementedError):
        return _result("NEEDS_REVIEW", "Malformed document, unsafe package or extraction bounds exceeded")
'@
$mergerSource = @'
import copy, json, re, sys, zipfile
def prefix_module(definition):
    definition = copy.deepcopy(definition)
    names = set()
    variables = set()

    def collect(actions):
        for name, action in actions.items():
            names.add(name)
            if action["type"] == "InitializeVariable":
                variables.update(v["name"] for v in action["inputs"]["variables"])
            collect(action.get("actions", {}))
            collect(action.get("else", {}).get("actions", {}))

    collect(definition["actions"])

    def rewrite(value):
        if isinstance(value, str):
            def replace(match):
                fn, name = match.groups()
                known = variables if fn == "variables" else names
                return f"{fn}('PDF_{name}')" if name in known else match[0]
            return re.sub(r"\b(body|outputs|items|actions|result|variables)\('([^']+)'\)", replace, value)
        if isinstance(value, list):
            return [rewrite(v) for v in value]
        if isinstance(value, dict):
            out = {key: rewrite(v) for key, v in value.items()}
            if value.get("type") in (
                    "InitializeVariable", "SetVariable", "IncrementVariable", "AppendToArrayVariable"):
                specs = out["inputs"].get("variables", [out["inputs"]])
                for spec in specs:
                    spec["name"] = "PDF_" + spec["name"]
            if "runAfter" in value:
                out["runAfter"] = {"PDF_" + key: statuses for key, statuses in value["runAfter"].items()}
            for key in ("actions",):
                if key in value:
                    out[key] = {"PDF_" + name: rewrite(action) for name, action in value[key].items()}
            if "else" in value:
                out["else"]["actions"] = {
                    "PDF_" + name: rewrite(action) for name, action in value["else"]["actions"].items()}
            return out
        return value

    return rewrite(definition)

def merge_definition(original, module):
    definition = copy.deepcopy(original)
    root = definition["actions"]
    if "PDF_Merge_Contract" in root:
        contract = root["PDF_Merge_Contract"]["inputs"]
        if contract.get("version") != 1:
            raise ValueError("Unrecognized existing PDF merge contract.")
        current_triggers = list(definition["triggers"].values())
        if (len(current_triggers) != 1 or
                current_triggers[0].get("recurrence") != {"frequency": "Hour", "interval": 1} or
                current_triggers[0].get("runtimeConfiguration", {}).get("concurrency", {}).get("runs") != 1):
            raise ValueError("Merged trigger was customized; review that change before rebuilding.")
        initializers = {name: action for name, action in root.items()
                        if name in contract["originalInitializers"]}
        original_actions = root["PDF_Tracker_Due"]["actions"]["PDF_Tracker_Import"]["actions"]
        expected_root = set(prefix_module(module)["actions"]) | set(initializers) | {
            "PDF_Merge_Contract", "PDF_Read_Tracker_Day", "PDF_Tracker_Business_Date", "PDF_Tracker_Due",
        }
        if set(root) != expected_root:
            raise ValueError("Merged export has additional root actions; review them before rebuilding.")
        definition["actions"] = {**initializers, **copy.deepcopy(original_actions)}
        for name, dependencies in contract["originalRunAfter"].items():
            if name not in definition["actions"]:
                raise ValueError("Original procurement action is missing from the merged export.")
            if dependencies is None:
                definition["actions"][name].pop("runAfter", None)
            else:
                definition["actions"][name]["runAfter"] = dependencies
        definition["triggers"] = contract["originalTriggers"]
        root = definition["actions"]
    if any(name.startswith("PDF_") for name in root):
        raise ValueError("Existing procurement flow uses reserved PDF_ action names.")
    triggers = definition["triggers"]
    if len(triggers) != 1:
        raise ValueError("Procurement must have exactly one daily Recurrence trigger.")
    trigger = next(iter(triggers.values()))
    recurrence = trigger.get("recurrence", {})
    hours = recurrence.get("schedule", {}).get("hours", [])
    minutes = recurrence.get("schedule", {}).get("minutes", [])
    if (trigger.get("type") != "Recurrence" or recurrence.get("frequency") != "Day" or
            recurrence.get("interval") != 1 or len(hours) != 1 or minutes != [0] or
            recurrence.get("timeZone") != "Central Standard Time"):
        raise ValueError("Expected the verified daily, whole-hour Central procurement schedule; "
                         "a different schedule requires an explicit merge.")
    hour = int(hours[0])
    if not 0 <= hour < 24:
        raise ValueError("Invalid procurement schedule hour.")
    initializers = {name: copy.deepcopy(action) for name, action in root.items()
                    if action["type"] == "InitializeVariable"}
    tracker = {name: copy.deepcopy(action) for name, action in root.items() if name not in initializers}
    for action in tracker.values():
        if "runAfter" in action:
            action["runAfter"] = {key: statuses for key, statuses in action["runAfter"].items()
                                  if key not in initializers}
    module_actions = prefix_module(module)["actions"]
    original_vars = {v["name"] for action in initializers.values() for v in action["inputs"]["variables"]}
    if any(name.startswith("PDF_") for name in original_vars):
        raise ValueError("Existing procurement flow uses reserved PDF_ variable names.")
    contract = {
        "version": 1, "originalTriggers": copy.deepcopy(triggers),
        "originalInitializers": list(initializers),
        "originalRunAfter": {name: action.get("runAfter") for name, action in root.items()},
    }
    today = "outputs('PDF_Tracker_Business_Date')"
    completed = {
        "runAfter": {name: ["Succeeded", "Skipped"] for name in tracker},
        "type": "If",
        "expression": "@empty(body('PDF_Read_Tracker_Day')?['value'])",
        "actions": {"PDF_Create_Tracker_Day": post(CONTROL, {
            "Title": "_TrackerSchedule", "SourceModified": "@" + today})},
        "else": {"actions": {"PDF_Update_Tracker_Day": merge(CONTROL,
            "@{first(body('PDF_Read_Tracker_Day')?['value'])?['Id']}",
            {"SourceModified": "@" + today})}},
    }
    definition["actions"] = {
        **initializers, **module_actions,
        "PDF_Merge_Contract": compose(contract),
        "PDF_Read_Tracker_Day": get(CONTROL, "?$filter=Title eq '_TrackerSchedule'&$top=2",
                                  after=("PDF_Check_Schema_Errors",)),
        "PDF_Tracker_Business_Date": compose(
            "@formatDateTime(convertFromUtc(utcNow(),'Central Standard Time'),'yyyy-MM-dd')",
            after=("PDF_Read_Tracker_Day",)),
        "PDF_Tracker_Due": condition(
            f"@and(greaterOrEquals(int(formatDateTime(convertFromUtc(utcNow(),"
            f"'Central Standard Time'),'HH')),{hour}),"
            f"not(equals(first(body('PDF_Read_Tracker_Day')?['value'])?['SourceModified'],{today})))",
            {
                "PDF_Tracker_Import": {"type": "Scope", "runAfter": {}, "actions": tracker},
                "PDF_Stamp_Tracker_Day": dict(completed, runAfter={"PDF_Tracker_Import": ["Succeeded"]}),
            }, after=("PDF_Tracker_Business_Date", *initializers)),
    }
    definition["actions"]["PDF_Scan_Cutoff"]["runAfter"]["PDF_Tracker_Due"] = ["Succeeded"]
    definition["triggers"] = {
        next(iter(triggers)): {
            "type": "Recurrence", "recurrence": {"frequency": "Hour", "interval": 1},
            "runtimeConfiguration": {"concurrency": {"runs": 1}},
        },
    }
    return definition

def build_merged_package(starter, output, module):
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the source export.")
    with zipfile.ZipFile(starter) as archive:
        definitions = [name for name in archive.namelist() if name.endswith("/definition.json")]
        if len(definitions) != 1:
            raise ValueError("Export must contain exactly one procurement flow.")
        name = definitions[0]
        flow = json.loads(archive.read(name).decode("utf-8-sig"))
        props = flow["properties"]
        if props.get("displayName") != "ERP Procurement Import":
            raise ValueError("Select the current exported ERP Procurement Import, not another ERP flow.")
        if not {"shared_sharepointonline", "shared_excelonlinebusiness"} <= set(props["connectionReferences"]):
            raise ValueError("Procurement export must retain its SharePoint and Excel connections.")
        props["definition"] = merge_definition(props["definition"], module)
        for reference in props["connectionReferences"].values():
            reference["source"] = "Embedded"
        props["flowFailureAlertSubscribed"] = True
        manifest = json.loads(archive.read("manifest.json"))
        identity = name.split("/")[-2]
        manifest["resources"][identity]["suggestedCreationType"] = "Update"
        manifest["details"]["displayName"] = "ERP Procurement Import - PDF automation"
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
            for entry in archive.infolist():
                content = archive.read(entry.filename)
                if entry.filename == name:
                    content = json.dumps(flow, indent=2).encode()
                elif entry.filename == "manifest.json":
                    content = json.dumps(manifest, indent=2).encode()
                target.writestr(entry, content)
    return flow

def uri(title, suffix=""):
    return f"_api/web/lists/getbytitle('{title}')/items{suffix}"

def get(title, suffix="", after=()):
    return sp_http(ERP_SITE, "GET", uri(title, suffix), after=after)

def post(title, body, after=()):
    return sp_http(ERP_SITE, "POST", uri(title), body=body, after=after)

def merge(title, identity, body, after=()):
    return sp_http(ERP_SITE, "POST", uri(title, f"({identity})"),
                   body=body, headers=MERGE_HEADERS, after=after)

def compose(value, after=()):
    return {"runAfter": run_after(*after), "type": "Compose", "inputs": value}

def condition(expression, actions, else_actions=None, after=()):
    action = {"runAfter": run_after(*after), "type": "If", "expression": expression,
              "actions": actions}
    action["else"] = {"actions": else_actions or {}}
    return action

def sp_http(site, method, uri, after=(), body=None, headers=None):
    parameters = {
        "dataset": site,
        "parameters/method": method,
        "parameters/uri": uri,
        "parameters/headers": headers or JSON_HEADERS,
    }
    if body is not None:
        parameters["parameters/body"] = body
    return {
        "runAfter": run_after(*after),
        "type": "OpenApiConnection",
        "inputs": {
            "host": {"apiId": SP_API, "connectionName": "shared_sharepointonline",
                     "operationId": "HttpRequest"},
            "parameters": parameters,
            "authentication": AUTH,
        },
    }

def run_after(*names): return {name: ['Succeeded'] for name in names}
ERP_SITE='https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP'
CONTROL='ERP PDF Control'
SP_API='/providers/Microsoft.PowerApps/apis/shared_sharepointonline'
AUTH="@parameters('$authentication')"
JSON_HEADERS={'Accept': 'application/json;odata=nometadata', 'Content-Type': 'application/json;odata=nometadata'}
MERGE_HEADERS={'Accept': 'application/json;odata=nometadata', 'Content-Type': 'application/json;odata=nometadata', 'IF-MATCH': '*', 'X-HTTP-Method': 'MERGE'}
from pathlib import Path
build_merged_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text()))
'@

if ([string]::IsNullOrWhiteSpace($StarterPackage)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the latest exported ERP Procurement Import ZIP"
    $dialog.Filter = "Power Automate package (*.zip)|*.zip"
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "No starter package selected. Installation cancelled."
    }
    $StarterPackage = $dialog.FileName
}
$StarterPackage = (Resolve-Path -LiteralPath $StarterPackage).Path
if (-not (Test-Path -LiteralPath $OutputDirectory -PathType Container)) {
    throw "Output directory must already exist: $OutputDirectory"
}
$OutputDirectory = (Resolve-Path -LiteralPath $OutputDirectory).Path
$taskName = "Nessco ERP PDF Worker"
$taskDescription = "Managed by Nessco ERP PDF Automation installer"

if (-not $BuildOnly) {
    if ($env:OS -ne "Windows_NT") { throw "Task installation requires Windows. Use -BuildOnly elsewhere." }
    $installRoot = Join-Path $env:LOCALAPPDATA "NesscoERP\po-automation"
    if ([string]::IsNullOrWhiteSpace($PythonPath)) {
        $PythonPath = Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
    }
    if (-not (Test-Path -LiteralPath $StagingPath -PathType Container)) {
        throw "The confirmed ERP Staging sync folder was not found."
    }
    $StagingPath = (Resolve-Path -LiteralPath $StagingPath).Path
    if ((Split-Path -Leaf $StagingPath) -ne "Houston Operations ERP - ERP Staging") {
        throw "StagingPath must be the confirmed ERP Staging library root."
    }
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "The installed ERP Python environment was not found: $PythonPath"
    }
    & $PythonPath -c "import pymupdf; print('PyMuPDF ready')"
    if ($LASTEXITCODE -ne 0) { throw "The ERP Python environment cannot import PyMuPDF." }
    $tesseract = Join-Path $env:LOCALAPPDATA "Programs\Tesseract-OCR\tesseract.exe"
    if (-not (Test-Path -LiteralPath $tesseract -PathType Leaf)) {
        throw "The verified local Tesseract installation was not found."
    }
    $languages = & $tesseract --list-langs 2>&1
    if ($LASTEXITCODE -ne 0 -or -not ($languages -contains "eng")) {
        throw "Tesseract English language data is unavailable."
    }
    $oldTask = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($oldTask -and $oldTask.Description -ne $taskDescription) {
        throw "A different scheduled task already uses $taskName; it will not be replaced."
    }
    if ($oldTask -and $oldTask.State -eq "Running") {
        throw "The existing PDF worker is running. Wait for it to finish before upgrading."
    }
}
elseif ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $PythonPath = (Get-Command python3 -ErrorAction Stop).Source
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($StarterPackage)
try {
    $entries = @($archive.Entries | Where-Object { $_.FullName.EndsWith("/definition.json") })
    if ($entries.Count -ne 1) { throw "Starter must contain exactly one flow definition." }
    $definitionName = $entries[0].FullName
    $originalId = $definitionName.Split("/")[-2]
    function Read-ZipJson([string]$Name) {
        $entry = $archive.GetEntry($Name)
        if (-not $entry) { throw "Starter is missing $Name" }
        $stream = New-Object System.IO.StreamReader($entry.Open())
        try { return ($stream.ReadToEnd() | ConvertFrom-Json) } finally { $stream.Dispose() }
    }
    $starter = Read-ZipJson $definitionName
    $manifest = Read-ZipJson "manifest.json"
    $apiMap = Read-ZipJson ($definitionName.Replace("definition.json", "apisMap.json"))
    $connectionMap = Read-ZipJson ($definitionName.Replace("definition.json", "connectionsMap.json"))
    $sp = "shared_sharepointonline"
    if (-not $starter.properties.connectionReferences.$sp -or -not $apiMap.$sp -or -not $connectionMap.$sp) {
        throw "Starter must contain a SharePoint connection."
    }
    $manifestTemplate = $manifest | ConvertTo-Json -Depth 100
    $starterTemplate = $starter | ConvertTo-Json -Depth 100
    $mergeOutput = Join-Path $OutputDirectory ("ERP_Procurement_PDF_v" + $version + ".zip")
    if ($mergeOutput -eq $StarterPackage) { throw "Output must not replace the original export." }
    $mergeTemp = Join-Path ([System.IO.Path]::GetTempPath()) ("Nessco-PO-Merge-" + [guid]::NewGuid().ToString("N"))
    $null = New-Item -ItemType Directory -Path $mergeTemp
    $mergerPath = Join-Path $mergeTemp "merge_export.py"
    $modulePath = Join-Path $mergeTemp "pdf_module.json"
    $pendingMerge = $mergeOutput + ".pending"
    try {
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($mergerPath, $mergerSource, $utf8)
        [System.IO.File]::WriteAllText($modulePath, $intakeJson, $utf8)
        & $PythonPath $mergerPath $StarterPackage $pendingMerge $modulePath
        if ($LASTEXITCODE -ne 0) { throw "Procurement merge rejected; existing flow was not changed." }
        Move-Item -LiteralPath $pendingMerge -Destination $mergeOutput -Force
        Write-Host ("Built procurement UPDATE: " + $mergeOutput) -ForegroundColor Green
    }
    finally {
        foreach ($temporary in @($mergerPath, $modulePath, $pendingMerge)) {
            if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -ErrorAction Stop }
        }
        Remove-Item -LiteralPath $mergeTemp -ErrorAction Stop
    }
    foreach ($kind in @("Results")) {
        $flowId = [guid]::NewGuid().ToString()
        $displayName = "ERP PDF " + $kind
        $manifest = $manifestTemplate | ConvertFrom-Json
        $flow = $starterTemplate | ConvertFrom-Json
        $resource = $manifest.resources.PSObject.Properties[$originalId].Value
        if (-not $resource) { throw "Starter flow resource is missing from its manifest." }
        $resource.suggestedCreationType = "New"
        $resource.details.displayName = $displayName
        $resource.dependsOn = @($apiMap.$sp, $connectionMap.$sp)
        $resources = [ordered]@{}
        $resources[$flowId] = $resource
        foreach ($dependency in @($apiMap.$sp, $connectionMap.$sp)) {
            $resources[$dependency] = $manifest.resources.PSObject.Properties[$dependency].Value
            if (-not $resources[$dependency]) { throw "Starter SharePoint resource is missing." }
        }
        $manifest.resources = [pscustomobject]$resources
        $manifest.details.displayName = $displayName
        $manifest.details.description = "PDF automation $version. ERP review evidence only."
        $flow.name = $flowId
        $flow.id = "/providers/Microsoft.Flow/flows/" + $flowId
        $flow.properties.displayName = $displayName
        if ($kind -eq "Intake") { $flow.properties.definition = $intakeJson | ConvertFrom-Json }
        else { $flow.properties.definition = $resultsJson | ConvertFrom-Json }
        $reference = $flow.properties.connectionReferences.$sp
        $reference.source = "Embedded"
        $flow.properties.connectionReferences = [pscustomobject]@{ shared_sharepointonline = $reference }
        $flow.properties.flowFailureAlertSubscribed = $true
        $base = "Microsoft.Flow/flows/" + $flowId + "/"
        $files = [ordered]@{
            "manifest.json" = $manifest
            "Microsoft.Flow/flows/manifest.json" = @{
                packageSchemaVersion = "1.0"; flowAssets = @{ assetPaths = @($flowId) }
            }
        }
        $files[$base + "definition.json"] = $flow
        $files[$base + "apisMap.json"] = @{ shared_sharepointonline = $apiMap.$sp }
        $files[$base + "connectionsMap.json"] = @{ shared_sharepointonline = $connectionMap.$sp }
        $outputPath = Join-Path $OutputDirectory ("ERP_PDF_" + $kind + "_v" + $version + ".zip")
        if ($outputPath -eq $StarterPackage) { throw "Output must not replace the starter." }
        $pendingPath = $outputPath + ".pending"
        $stream = [System.IO.File]::Open($pendingPath, [System.IO.FileMode]::Create)
        $zip = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($file in $files.GetEnumerator()) {
                $entry = $zip.CreateEntry($file.Key)
                $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
                try { $writer.Write(($file.Value | ConvertTo-Json -Depth 100)) } finally { $writer.Dispose() }
            }
        }
        finally { $zip.Dispose(); $stream.Dispose() }
        Move-Item -LiteralPath $pendingPath -Destination $outputPath -Force
        Write-Host ("Built: " + $outputPath) -ForegroundColor Green
    }
}
finally { $archive.Dispose() }

if (-not $BuildOnly) {
    $null = New-Item -ItemType Directory -Path $installRoot -Force
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "review_po_pdfs.py"), $readerSource, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "po_automation_worker.py"), $workerSource, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "document_content.py"), $contentSource, $utf8)
    function Ps-Literal([string]$Value) { return "'" + $Value.Replace("'", "''") + "'" }
    $workerPath = Join-Path $installRoot "po_automation_worker.py"
    $statePath = Join-Path $installRoot "state"
    $logPath = Join-Path $installRoot "worker.log"
    $runner = @(
        '$ErrorActionPreference = "Continue"'
        ('$log = ' + (Ps-Literal $logPath))
        'if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -gt 5MB) { Move-Item -LiteralPath $log -Destination ($log + ".previous") -Force -ErrorAction Stop }'
        ('& ' + (Ps-Literal $PythonPath) + ' ' + (Ps-Literal $workerPath) + ' --staging ' + (Ps-Literal $StagingPath) + ' --state ' + (Ps-Literal $statePath) + ' *>> $log')
        'exit $LASTEXITCODE'
    ) -join "`r`n"
    $runnerPath = Join-Path $installRoot "run-worker.ps1"
    [System.IO.File]::WriteAllText($runnerPath, $runner, (New-Object System.Text.UTF8Encoding($true)))
    $action = New-ScheduledTaskAction -Execute (Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe") -Argument (
        '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $runnerPath + '"')
    $trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Minutes 15)
    $principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    $null = Register-ScheduledTask -TaskName $taskName -Description $taskDescription -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force
    $registered = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
    if ($registered.State -eq "Disabled") { throw "Registered task is disabled." }
    Write-Host "Scheduled workstation worker installed: every 15 minutes, while this user is logged in." -ForegroundColor Green
    Write-Host ("Local diagnostics: " + $logPath)
}
Write-Host ""
Write-Host "Import ERP_Procurement_PDF as UPDATE on your existing ERP Procurement Import."
Write-Host "Keep its existing SharePoint and Excel connections. Retain your original export as backup."
Write-Host "Import ERP_PDF_Results as CREATE AS NEW only for the first installation."
Write-Host "If ERP PDF Results already exists, choose UPDATE on that flow; do not create a duplicate."
Write-Host "Keep its existing SharePoint connection. Already imported this version? No reimport is needed."
Write-Host "Run the updated procurement flow first: it provisions four review/control lists and job folders."
Write-Host "The procurement flow checks PDFs hourly; its tracker branch runs once daily after its original scheduled hour."
Write-Host "Enable ERP PDF Results (hourly). The workstation worker runs every 15 minutes."
Write-Host "Keep this workstation awake, signed in, and OneDrive running."
Write-Host "Check live flow run history and ERP PDF Queue/Reviews before considering deployment accepted."
