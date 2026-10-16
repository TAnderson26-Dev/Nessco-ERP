$ErrorActionPreference = "Stop"

# ============================================================
# ERP PROCUREMENT IMPORT - FLOW 3  (v1.3.0)
# ============================================================
# GENERATED FILE - do not edit by hand.
# Source: tools/build_procurement_import_flow.py (run it to regenerate).
#
# SEPARATION RULE: Flow 3 is separate from Flow 1 (live intake) and
# Flow 2 (reconciliation). This script never touches their packages.
#
# What the flow does, per discovered project (daily 06:00 Central):
#   1. indexes direct PO*.pdf and PO*.xlsx file metadata (GET only; no content extraction),
#   2. reads the project's PO Tracker folder and copies the newest tracker into ERP Staging,
#   3. runs the read-only "ERP PO Tracker Import" Office Script on the staging copy,
#   4. upserts ERP PO Documents / ERP PO Lines / ERP Import Exceptions and logs ERP Import Runs.
#   Nothing is ever deleted. Project-site files are never changed.
#
#   The direct PO PDFs and Excel files are inventoried only. Their content is not parsed;
#   ERP PO Lines continue to come from the structured tracker workbook.
#
# How to use:
#   1. Export the "ERP Procurement Import" flow (Export > Package (.zip)).
#   2. Run this script and pick that zip (or set FLOW3_STARTER_PACKAGE).
#   3. Import the generated zip with "Update" on the existing flow.
# ============================================================

$releaseId = "v1.3.0"
$outputName = "ERP_Procurement_Import_v1.3.0.zip"
$erpSiteId = "d1f286d1-90a5-4906-9760-756acc4eb537"

$definitionTemplate = @'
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
        "frequency": "Day",
        "interval": 1,
        "timeZone": "Central Standard Time",
        "schedule": {
          "hours": [
            "6"
          ],
          "minutes": [
            0
          ]
        }
      }
    }
  },
  "actions": {
    "Initialize_Failed_Projects": {
      "runAfter": {},
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "FailedProjects",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_Stop_Reason": {
      "runAfter": {
        "Initialize_Failed_Projects": [
          "Succeeded"
        ]
      },
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "StopReason",
            "type": "string",
            "value": ""
          }
        ]
      }
    },
    "Initialize_Project_Config": {
      "runAfter": {
        "Initialize_Stop_Reason": [
          "Succeeded"
        ]
      },
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "Project_Config",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_Missing_Tracker_Projects": {
      "runAfter": {
        "Initialize_Project_Config": [
          "Succeeded"
        ]
      },
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "MissingTrackerProjects",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_All_Projects": {
      "runAfter": {
        "Initialize_Missing_Tracker_Projects": [
          "Succeeded"
        ]
      },
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "AllProjects",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "Initialize_Failed_Document_Projects": {
      "runAfter": {
        "Initialize_All_Projects": [
          "Succeeded"
        ]
      },
      "type": "InitializeVariable",
      "inputs": {
        "variables": [
          {
            "name": "FailedDocumentProjects",
            "type": "array",
            "value": []
          }
        ]
      }
    },
    "List_Project_Folders": {
      "runAfter": {
        "Initialize_Failed_Document_Projects": [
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
          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('/sites/SystemsIntegrationProjects/600000 Projects')/Folders?$select=Name,ServerRelativeUrl&$top=5000",
          "parameters/headers": {
            "Accept": "application/json;odata=nometadata",
            "Content-Type": "application/json;odata=nometadata"
          }
        },
        "authentication": "@parameters('$authentication')"
      }
    },
    "Filter_Project_Folders": {
      "runAfter": {
        "List_Project_Folders": [
          "Succeeded"
        ]
      },
      "type": "Query",
      "inputs": {
        "from": "@body('List_Project_Folders')?['value']",
        "where": "@and(greaterOrEquals(length(item()?['Name']),6), isInt(take(item()?['Name'],6)))"
      }
    },
    "Check_Project_Folder_Page_Size": {
      "runAfter": {
        "Filter_Project_Folders": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@greaterOrEquals(length(body('List_Project_Folders')?['value']), 5000)",
      "actions": {
        "Set_Stop_Project_Folder_Page_Size_Reason": {
          "runAfter": {},
          "type": "SetVariable",
          "inputs": {
            "name": "StopReason",
            "value": "@{concat('FLOW3_STOP: ', '600000 Projects has 5000+ immediate folders; paging is required.')}"
          }
        },
        "Stop_Project_Folder_Page_Size": {
          "runAfter": {
            "Set_Stop_Project_Folder_Page_Size_Reason": [
              "Succeeded"
            ]
          },
          "type": "Compose",
          "inputs": "@int(variables('StopReason'))"
        }
      },
      "else": {
        "actions": {}
      }
    },
    "Check_Project_Folders_Found": {
      "runAfter": {
        "Check_Project_Folder_Page_Size": [
          "Succeeded"
        ]
      },
      "type": "If",
      "expression": "@empty(body('Filter_Project_Folders'))",
      "actions": {
        "Set_Stop_No_Project_Folders_Reason": {
          "runAfter": {},
          "type": "SetVariable",
          "inputs": {
            "name": "StopReason",
            "value": "@{concat('FLOW3_STOP: ', 'no six-digit project folders were discovered in 600000 Projects.')}"
          }
        },
        "Stop_No_Project_Folders": {
          "runAfter": {
            "Set_Stop_No_Project_Folders_Reason": [
              "Succeeded"
            ]
          },
          "type": "Compose",
          "inputs": "@int(variables('StopReason'))"
        }
      },
      "else": {
        "actions": {}
      }
    },
    "Discover_Project_Trackers": {
      "runAfter": {
        "Check_Project_Folders_Found": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@body('Filter_Project_Folders')",
      "actions": {
        "Record_Discovered_Project_Folder": {
          "runAfter": {},
          "type": "AppendToArrayVariable",
          "inputs": {
            "name": "AllProjects",
            "value": {
              "projectNumber": "@substring(items('Discover_Project_Trackers')?['Name'],0,6)",
              "projectFolder": "@items('Discover_Project_Trackers')?['ServerRelativeUrl']"
            }
          }
        },
        "List_Project_Subfolders": {
          "runAfter": {
            "Record_Discovered_Project_Folder": [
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
              "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{replace(items('Discover_Project_Trackers')?['ServerRelativeUrl'],'''','''''')}')/Folders?$select=Name,ServerRelativeUrl&$top=5000",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Check_Project_Subfolder_Page_Size": {
          "runAfter": {
            "List_Project_Subfolders": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@greaterOrEquals(length(body('List_Project_Subfolders')?['value']), 5000)",
          "actions": {
            "Set_Stop_Project_Subfolder_Page_Size_Reason": {
              "runAfter": {},
              "type": "SetVariable",
              "inputs": {
                "name": "StopReason",
                "value": "@{concat('FLOW3_STOP: ', 'project folder has 5000+ immediate subfolders; paging is required.')}"
              }
            },
            "Stop_Project_Subfolder_Page_Size": {
              "runAfter": {
                "Set_Stop_Project_Subfolder_Page_Size_Reason": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": "@int(variables('StopReason'))"
            }
          },
          "else": {
            "actions": {}
          }
        },
        "Filter_Procurement_Folders": {
          "runAfter": {
            "Check_Project_Subfolder_Page_Size": [
              "Succeeded"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@body('List_Project_Subfolders')?['value']",
            "where": "@equals(toLower(item()?['Name']), 'procurement')"
          }
        },
        "Check_Procurement_Folder": {
          "runAfter": {
            "Filter_Procurement_Folders": [
              "Succeeded"
            ]
          },
          "type": "If",
          "expression": "@empty(body('Filter_Procurement_Folders'))",
          "actions": {
            "Record_Missing_Procurement_Tracker": {
              "runAfter": {},
              "type": "AppendToArrayVariable",
              "inputs": {
                "name": "MissingTrackerProjects",
                "value": {
                  "projectNumber": "@substring(items('Discover_Project_Trackers')?['Name'],0,6)",
                  "projectFolder": "@items('Discover_Project_Trackers')?['ServerRelativeUrl']"
                }
              }
            }
          },
          "else": {
            "actions": {
              "List_Procurement_Subfolders": {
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
                    "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{replace(first(body('Filter_Procurement_Folders'))?['ServerRelativeUrl'],'''','''''')}')/Folders?$select=Name,ServerRelativeUrl&$top=5000",
                    "parameters/headers": {
                      "Accept": "application/json;odata=nometadata",
                      "Content-Type": "application/json;odata=nometadata"
                    }
                  },
                  "authentication": "@parameters('$authentication')"
                }
              },
              "Check_Procurement_Subfolder_Page_Size": {
                "runAfter": {
                  "List_Procurement_Subfolders": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@greaterOrEquals(length(body('List_Procurement_Subfolders')?['value']), 5000)",
                "actions": {
                  "Set_Stop_Procurement_Subfolder_Page_Size_Reason": {
                    "runAfter": {},
                    "type": "SetVariable",
                    "inputs": {
                      "name": "StopReason",
                      "value": "@{concat('FLOW3_STOP: ', 'Procurement folder has 5000+ immediate subfolders; paging is required.')}"
                    }
                  },
                  "Stop_Procurement_Subfolder_Page_Size": {
                    "runAfter": {
                      "Set_Stop_Procurement_Subfolder_Page_Size_Reason": [
                        "Succeeded"
                      ]
                    },
                    "type": "Compose",
                    "inputs": "@int(variables('StopReason'))"
                  }
                },
                "else": {
                  "actions": {}
                }
              },
              "Filter_PO_Tracker_Folders": {
                "runAfter": {
                  "Check_Procurement_Subfolder_Page_Size": [
                    "Succeeded"
                  ]
                },
                "type": "Query",
                "inputs": {
                  "from": "@body('List_Procurement_Subfolders')?['value']",
                  "where": "@equals(toLower(item()?['Name']), 'po tracker')"
                }
              },
              "Check_PO_Tracker_Folder": {
                "runAfter": {
                  "Filter_PO_Tracker_Folders": [
                    "Succeeded"
                  ]
                },
                "type": "If",
                "expression": "@empty(body('Filter_PO_Tracker_Folders'))",
                "actions": {
                  "Record_Missing_PO_Tracker_Folder": {
                    "runAfter": {},
                    "type": "AppendToArrayVariable",
                    "inputs": {
                      "name": "MissingTrackerProjects",
                      "value": {
                        "projectNumber": "@substring(items('Discover_Project_Trackers')?['Name'],0,6)",
                        "projectFolder": "@items('Discover_Project_Trackers')?['ServerRelativeUrl']"
                      }
                    }
                  }
                },
                "else": {
                  "actions": {
                    "List_Discovered_Tracker_Files": {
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
                          "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{replace(first(body('Filter_PO_Tracker_Folders'))?['ServerRelativeUrl'],'''','''''')}')/Files?$select=Name,ServerRelativeUrl,TimeLastModified&$top=5000",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata"
                          }
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    },
                    "Filter_Discovered_Tracker_Files": {
                      "runAfter": {
                        "List_Discovered_Tracker_Files": [
                          "Succeeded"
                        ]
                      },
                      "type": "Query",
                      "inputs": {
                        "from": "@body('List_Discovered_Tracker_Files')?['value']",
                        "where": "@and(startsWith(toLower(item()?['Name']),'po tracker'), endsWith(toLower(item()?['Name']),'.xlsx'))"
                      }
                    },
                    "Check_Discovered_Tracker_Files_Page_Size": {
                      "runAfter": {
                        "List_Discovered_Tracker_Files": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@greaterOrEquals(length(body('List_Discovered_Tracker_Files')?['value']), 5000)",
                      "actions": {
                        "Set_Stop_Discovered_Tracker_Files_Page_Size_Reason": {
                          "runAfter": {},
                          "type": "SetVariable",
                          "inputs": {
                            "name": "StopReason",
                            "value": "@{concat('FLOW3_STOP: ', 'PO Tracker folder has 5000+ files; paging is required.')}"
                          }
                        },
                        "Stop_Discovered_Tracker_Files_Page_Size": {
                          "runAfter": {
                            "Set_Stop_Discovered_Tracker_Files_Page_Size_Reason": [
                              "Succeeded"
                            ]
                          },
                          "type": "Compose",
                          "inputs": "@int(variables('StopReason'))"
                        }
                      },
                      "else": {
                        "actions": {}
                      }
                    },
                    "Check_Discovered_Tracker_Files": {
                      "runAfter": {
                        "Check_Discovered_Tracker_Files_Page_Size": [
                          "Succeeded"
                        ]
                      },
                      "type": "If",
                      "expression": "@empty(body('Filter_Discovered_Tracker_Files'))",
                      "actions": {
                        "Record_Missing_PO_Tracker_File": {
                          "runAfter": {},
                          "type": "AppendToArrayVariable",
                          "inputs": {
                            "name": "MissingTrackerProjects",
                            "value": {
                              "projectNumber": "@substring(items('Discover_Project_Trackers')?['Name'],0,6)",
                              "projectFolder": "@first(body('Filter_PO_Tracker_Folders'))?['ServerRelativeUrl']"
                            }
                          }
                        }
                      },
                      "else": {
                        "actions": {
                          "Record_Discovered_Project": {
                            "runAfter": {},
                            "type": "AppendToArrayVariable",
                            "inputs": {
                              "name": "Project_Config",
                              "value": {
                                "projectNumber": "@substring(items('Discover_Project_Trackers')?['Name'],0,6)",
                                "trackerFolder": "@first(body('Filter_PO_Tracker_Folders'))?['ServerRelativeUrl']"
                              }
                            }
                          }
                        }
                      }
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
    "List_Schema": {
      "runAfter": {
        "Discover_Project_Trackers": [
          "Succeeded"
        ]
      },
      "type": "Compose",
      "inputs": [
        {
          "title": "ERP PO Lines",
          "description": "PO lines imported from project PO Trackers by ERP Procurement Import. Title = line key. Rows are never deleted; vanished lines are Active = No.",
          "fields": [
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"Project Number\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PoNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoNumber\" StaticName=\"PoNumber\" DisplayName=\"PO Number\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PoDate",
              "kind": "date",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"PoDate\" StaticName=\"PoDate\" DisplayName=\"PO Date\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PoStatus",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PoStatus\" StaticName=\"PoStatus\" DisplayName=\"PO Status\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineStatus",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LineStatus\" StaticName=\"LineStatus\" DisplayName=\"Line Status\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineType",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LineType\" StaticName=\"LineType\" DisplayName=\"Line Type\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Supplier",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Supplier\" StaticName=\"Supplier\" DisplayName=\"Supplier\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "RaisedBy",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RaisedBy\" StaticName=\"RaisedBy\" DisplayName=\"Raised By\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PurchaseCurrency",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PurchaseCurrency\" StaticName=\"PurchaseCurrency\" DisplayName=\"Currency\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SystemName",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SystemName\" StaticName=\"SystemName\" DisplayName=\"System\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PartNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"PartNumber\" StaticName=\"PartNumber\" DisplayName=\"Part Number\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ItemDescription",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ItemDescription\" StaticName=\"ItemDescription\" DisplayName=\"Item Description\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "UoM",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"UoM\" StaticName=\"UoM\" DisplayName=\"UoM\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "QtyOrdered",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"QtyOrdered\" StaticName=\"QtyOrdered\" DisplayName=\"Qty Ordered\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "QtyReceived",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"QtyReceived\" StaticName=\"QtyReceived\" DisplayName=\"Qty Received\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "QtyBackordered",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"QtyBackordered\" StaticName=\"QtyBackordered\" DisplayName=\"Qty Backordered\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "UnitPrice",
              "kind": "number4",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"4\" Name=\"UnitPrice\" StaticName=\"UnitPrice\" DisplayName=\"Unit Price\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineTotal",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LineTotal\" StaticName=\"LineTotal\" DisplayName=\"Line Total\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "DueDate",
              "kind": "date",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"DueDate\" StaticName=\"DueDate\" DisplayName=\"Due Date\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "DueDateText",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"DueDateText\" StaticName=\"DueDateText\" DisplayName=\"Due Date (as written)\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ReceivedDate",
              "kind": "date",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateOnly\" Name=\"ReceivedDate\" StaticName=\"ReceivedDate\" DisplayName=\"Received Date\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ReceivedDateText",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ReceivedDateText\" StaticName=\"ReceivedDateText\" DisplayName=\"Received Date (as written)\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "GrNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"GrNumber\" StaticName=\"GrNumber\" DisplayName=\"GR No.\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineComments",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"LineComments\" StaticName=\"LineComments\" DisplayName=\"Comments\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "StoresShelf",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"StoresShelf\" StaticName=\"StoresShelf\" DisplayName=\"Stores Shelf\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "HsCode",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"HsCode\" StaticName=\"HsCode\" DisplayName=\"HS\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Eccn",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Eccn\" StaticName=\"Eccn\" DisplayName=\"ECCN\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "CountryOfOrigin",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"CountryOfOrigin\" StaticName=\"CountryOfOrigin\" DisplayName=\"COO\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "BlockTitle",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"BlockTitle\" StaticName=\"BlockTitle\" DisplayName=\"Tracker Section\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceFile",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceFile\" StaticName=\"SourceFile\" DisplayName=\"Source File\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceRow",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"SourceRow\" StaticName=\"SourceRow\" DisplayName=\"Source Row\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ExceptionCodes",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"ExceptionCodes\" StaticName=\"ExceptionCodes\" DisplayName=\"Exception Codes\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Importable",
              "kind": "bool",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Boolean\" Name=\"Importable\" StaticName=\"Importable\" DisplayName=\"Importable\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "IsActive",
              "kind": "bool",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"Active\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "RowHash",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RowHash\" StaticName=\"RowHash\" DisplayName=\"Row Hash\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenRun",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"Last Written Run\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenAt",
              "kind": "datetime",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastWrittenAt\" StaticName=\"LastWrittenAt\" DisplayName=\"Last Written At\" />",
                  "Options": 24
                }
              }
            }
          ]
        },
        {
          "title": "ERP Procurement Documents",
          "description": "Metadata-only index of PO, invoice, and RFQ PDF/Excel files found recursively under project folders. Title = project number plus SharePoint file UniqueId. Source files are read-only; document contents are not extracted.",
          "fields": [
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"Project Number\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "DocumentType",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"DocumentType\" StaticName=\"DocumentType\" DisplayName=\"Document Type\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ClassificationStatus",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ClassificationStatus\" StaticName=\"ClassificationStatus\" DisplayName=\"Classification Status\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceUniqueId",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceUniqueId\" StaticName=\"SourceUniqueId\" DisplayName=\"Source Unique ID\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceName",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceName\" StaticName=\"SourceName\" DisplayName=\"Source File\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourcePath",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"SourcePath\" StaticName=\"SourcePath\" DisplayName=\"Source Path\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "FileType",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"FileType\" StaticName=\"FileType\" DisplayName=\"File Type\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceModified",
              "kind": "datetime",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"SourceModified\" StaticName=\"SourceModified\" DisplayName=\"Source Modified\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "IsActive",
              "kind": "bool",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsActive\" StaticName=\"IsActive\" DisplayName=\"Active\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenRun",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"Last Written Run\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenAt",
              "kind": "datetime",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastWrittenAt\" StaticName=\"LastWrittenAt\" DisplayName=\"Last Written At\" />",
                  "Options": 24
                }
              }
            }
          ]
        },
        {
          "title": "ERP Import Exceptions",
          "description": "Data-quality findings from ERP importers. Title = exception key. Findings no longer present are closed (Open = No), never deleted.",
          "fields": [
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"Project Number\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Severity",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Severity\" StaticName=\"Severity\" DisplayName=\"Severity\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ExceptionCode",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ExceptionCode\" StaticName=\"ExceptionCode\" DisplayName=\"Code\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Message",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Message\" StaticName=\"Message\" DisplayName=\"Message\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineKey",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LineKey\" StaticName=\"LineKey\" DisplayName=\"Line Key\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceFile",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceFile\" StaticName=\"SourceFile\" DisplayName=\"Source File\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceRow",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"SourceRow\" StaticName=\"SourceRow\" DisplayName=\"Source Row\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "IsOpen",
              "kind": "bool",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Boolean\" Name=\"IsOpen\" StaticName=\"IsOpen\" DisplayName=\"Open\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ImportState",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ImportState\" StaticName=\"ImportState\" DisplayName=\"Import State\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenRun",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"LastWrittenRun\" StaticName=\"LastWrittenRun\" DisplayName=\"Last Written Run\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LastWrittenAt",
              "kind": "datetime",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"DateTime\" Format=\"DateTime\" Name=\"LastWrittenAt\" StaticName=\"LastWrittenAt\" DisplayName=\"Last Written At\" />",
                  "Options": 24
                }
              }
            }
          ]
        },
        {
          "title": "ERP Import Runs",
          "description": "One row per project per ERP importer run.",
          "fields": [
            {
              "name": "ProjectNumber",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"ProjectNumber\" StaticName=\"ProjectNumber\" DisplayName=\"Project Number\" Indexed=\"TRUE\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Importer",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"Importer\" StaticName=\"Importer\" DisplayName=\"Importer\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "RunStatus",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"RunStatus\" StaticName=\"RunStatus\" DisplayName=\"Status\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "SourceFile",
              "kind": "text",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Text\" MaxLength=\"255\" Name=\"SourceFile\" StaticName=\"SourceFile\" DisplayName=\"Source File\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LineCount",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LineCount\" StaticName=\"LineCount\" DisplayName=\"Lines\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ImportableLineCount",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"ImportableLineCount\" StaticName=\"ImportableLineCount\" DisplayName=\"Importable Lines\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "PoCount",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"PoCount\" StaticName=\"PoCount\" DisplayName=\"POs\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "CommittedTotal",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"CommittedTotal\" StaticName=\"CommittedTotal\" DisplayName=\"Committed Total\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ErrorCount",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"ErrorCount\" StaticName=\"ErrorCount\" DisplayName=\"Errors\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "WarningCount",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"WarningCount\" StaticName=\"WarningCount\" DisplayName=\"Warnings\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LinesCreated",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LinesCreated\" StaticName=\"LinesCreated\" DisplayName=\"Lines Created\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LinesUpdated",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LinesUpdated\" StaticName=\"LinesUpdated\" DisplayName=\"Lines Updated\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "LinesDeactivated",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"LinesDeactivated\" StaticName=\"LinesDeactivated\" DisplayName=\"Lines Deactivated\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ExceptionsCreated",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"ExceptionsCreated\" StaticName=\"ExceptionsCreated\" DisplayName=\"Exceptions Created\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ExceptionsUpdated",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"ExceptionsUpdated\" StaticName=\"ExceptionsUpdated\" DisplayName=\"Exceptions Updated\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "ExceptionsClosed",
              "kind": "number",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Number\" Decimals=\"2\" Name=\"ExceptionsClosed\" StaticName=\"ExceptionsClosed\" DisplayName=\"Exceptions Closed\" />",
                  "Options": 24
                }
              }
            },
            {
              "name": "Details",
              "kind": "note",
              "body": {
                "parameters": {
                  "SchemaXml": "<Field Type=\"Note\" NumLines=\"4\" RichText=\"FALSE\" UnlimitedLengthInDocumentLibrary=\"FALSE\" Name=\"Details\" StaticName=\"Details\" DisplayName=\"Details\" />",
                  "Options": 24
                }
              }
            }
          ]
        }
      ]
    },
    "Ensure_Lists": {
      "runAfter": {
        "List_Schema": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@outputs('List_Schema')",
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
                  "parameters/body": "@{string(setProperty(setProperty(json('{\"BaseTemplate\":100}'), 'Title', items('Ensure_Lists')?['title']), 'Description', items('Ensure_Lists')?['description']))}"
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          },
          "else": {
            "actions": {}
          }
        },
        "Get_List_Fields": {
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
              "parameters/uri": "_api/web/lists/getbytitle('@{items('Ensure_Lists')?['title']}')/fields?$select=InternalName",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              }
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Select_Existing_Field_Names": {
          "runAfter": {
            "Get_List_Fields": [
              "Succeeded"
            ]
          },
          "type": "Select",
          "inputs": {
            "from": "@body('Get_List_Fields')?['value']",
            "select": "@item()?['InternalName']"
          }
        },
        "Filter_Missing_Fields": {
          "runAfter": {
            "Select_Existing_Field_Names": [
              "Succeeded"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@items('Ensure_Lists')?['fields']",
            "where": "@not(contains(body('Select_Existing_Field_Names'), item()?['name']))"
          }
        },
        "Create_Missing_Fields": {
          "runAfter": {
            "Filter_Missing_Fields": [
              "Succeeded"
            ]
          },
          "type": "Foreach",
          "foreach": "@body('Filter_Missing_Fields')",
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
                  "parameters/body": "@{string(items('Create_Missing_Fields')?['body'])}"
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
    },
    "Log_Missing_Tracker_Projects": {
      "runAfter": {
        "Index_Direct_PO_Documents": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@variables('MissingTrackerProjects')",
      "actions": {
        "Build_Skipped_Tracker_Run_Log": {
          "runAfter": {},
          "type": "Compose",
          "inputs": {
            "Title": "@concat(items('Log_Missing_Tracker_Projects')?['projectNumber'], ' PO Tracker ', workflow()?['run']?['name'])",
            "ProjectNumber": "@items('Log_Missing_Tracker_Projects')?['projectNumber']",
            "Importer": "PO Tracker",
            "RunStatus": "SKIPPED_NO_TRACKER",
            "Details": "@concat('No PO Tracker*.xlsx found for project folder ', items('Log_Missing_Tracker_Projects')?['projectFolder'], '. Skipped; no PO data was imported.')"
          }
        },
        "Write_Skipped_Tracker_Run_Log": {
          "runAfter": {
            "Build_Skipped_Tracker_Run_Log": [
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP Import Runs')/items",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": "@{string(outputs('Build_Skipped_Tracker_Run_Log'))}"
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
    "Index_Direct_PO_Documents": {
      "runAfter": {
        "Ensure_Lists": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@variables('AllProjects')",
      "actions": {
        "Reset_Stop_Reason_For_Documents": {
          "runAfter": {},
          "type": "SetVariable",
          "inputs": {
            "name": "StopReason",
            "value": "@string('')"
          }
        },
        "Index_Project_PO_Documents": {
          "runAfter": {
            "Reset_Stop_Reason_For_Documents": [
              "Succeeded"
            ]
          },
          "type": "Scope",
          "actions": {
            "List_Project_Procurement_Files": {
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
                  "parameters/uri": "_api/web/lists/getbytitle('600000 Projects')/items?$select=FileLeafRef,FileRef,FileDirRef,UniqueId,Modified,FSObjType&$filter=FSObjType eq 0 and startswith(FileDirRef,'@{replace(items('Index_Direct_PO_Documents')?['projectFolder'],'''','''''')}')&$top=5000",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Filter_Procurement_Documents": {
              "runAfter": {
                "List_Project_Procurement_Files": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('List_Project_Procurement_Files')?['value']",
                "where": "@and(or(endsWith(toLower(item()?['FileLeafRef']),'.pdf'),endsWith(toLower(item()?['FileLeafRef']),'.xls'),endsWith(toLower(item()?['FileLeafRef']),'.xlsx'),endsWith(toLower(item()?['FileLeafRef']),'.xlsm')),or(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/')),or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_')),or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation'))))"
              }
            },
            "Check_Project_File_Page_Size": {
              "runAfter": {
                "Filter_Procurement_Documents": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@greaterOrEquals(length(body('List_Project_Procurement_Files')?['value']), 5000)",
              "actions": {
                "Set_Stop_Project_File_Page_Size_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'project folder tree has 5000+ files; paging is required before indexing procurement documents.')}"
                  }
                },
                "Stop_Project_File_Page_Size": {
                  "runAfter": {
                    "Set_Stop_Project_File_Page_Size_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Filter_Missing_Document_UniqueIds": {
              "runAfter": {
                "Check_Project_File_Page_Size": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Filter_Procurement_Documents')",
                "where": "@empty(item()?['UniqueId'])"
              }
            },
            "Check_Document_UniqueIds": {
              "runAfter": {
                "Filter_Missing_Document_UniqueIds": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@greater(length(body('Filter_Missing_Document_UniqueIds')),0)",
              "actions": {
                "Set_Stop_Missing_Document_UniqueIds_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'one or more PO/invoice/RFQ candidates has no SharePoint UniqueId; nothing was indexed for this project to avoid unstable keys.')}"
                  }
                },
                "Stop_Missing_Document_UniqueIds": {
                  "runAfter": {
                    "Set_Stop_Missing_Document_UniqueIds_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Get_Existing_PO_Documents": {
              "runAfter": {
                "Check_Document_UniqueIds": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Procurement Documents')/items?$select=Id,Title,SourceModified,IsActive&$filter=ProjectNumber eq '@{items('Index_Direct_PO_Documents')?['projectNumber']}'&$top=5000",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Check_PO_Document_Page_Size": {
              "runAfter": {
                "Get_Existing_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@greaterOrEquals(length(body('Get_Existing_PO_Documents')?['value']), 5000)",
              "actions": {
                "Set_Stop_PO_Document_Page_Size_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'ERP PO Documents has 5000+ rows for this project; paging is required.')}"
                  }
                },
                "Stop_PO_Document_Page_Size": {
                  "runAfter": {
                    "Set_Stop_PO_Document_Page_Size_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Build_PO_Document_Payloads": {
              "runAfter": {
                "Check_PO_Document_Page_Size": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Filter_Procurement_Documents')",
                "select": {
                  "Title": "@concat(items('Index_Direct_PO_Documents')?['projectNumber'], '|', string(item()?['UniqueId']))",
                  "ProjectNumber": "@take(coalesce(string(items('Index_Direct_PO_Documents')?['projectNumber']),''),255)",
                  "DocumentType": "@if(and(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/')),not(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')))),'PO',if(and(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_')),not(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')))),'INVOICE',if(and(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')),not(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_')))),'RFQ','REVIEW_REQUIRED')))",
                  "ClassificationStatus": "@if(or(and(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/')),not(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')))),and(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_')),not(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')))),and(or(startsWith(toLower(item()?['FileLeafRef']),'rfq'),startsWith(toLower(item()?['FileLeafRef']),'request for quotation'),contains(toLower(item()?['FileDirRef']),'/rfq'),contains(toLower(item()?['FileDirRef']),'/request for quotation')),not(or(startsWith(toLower(item()?['FileLeafRef']),'po'),contains(toLower(item()?['FileDirRef']),'/po/'),contains(toLower(item()?['FileDirRef']),'/purchase order/'),contains(toLower(item()?['FileDirRef']),'/purchase orders/'))),not(or(startsWith(toLower(item()?['FileLeafRef']),'invoice'),and(startsWith(toLower(item()?['FileLeafRef']),'inv'),not(startsWith(toLower(item()?['FileLeafRef']),'inventory'))),contains(toLower(item()?['FileDirRef']),'/invoice'),contains(toLower(item()?['FileDirRef']),'/inv/'),contains(toLower(item()?['FileDirRef']),'/inv '),contains(toLower(item()?['FileDirRef']),'/inv-'),contains(toLower(item()?['FileDirRef']),'/inv_'))))),'CLASSIFIED_BY_FILENAME_OR_FOLDER','REVIEW_REQUIRED')",
                  "SourceUniqueId": "@take(coalesce(string(item()?['UniqueId']),''),255)",
                  "SourceName": "@take(coalesce(string(item()?['FileLeafRef']),''),255)",
                  "SourcePath": "@item()?['FileRef']",
                  "FileType": "@if(endsWith(toLower(item()?['FileLeafRef']),'.pdf'),'PDF',if(endsWith(toLower(item()?['FileLeafRef']),'.xlsm'),'XLSM',if(endsWith(toLower(item()?['FileLeafRef']),'.xls'),'XLS','XLSX')))",
                  "SourceModified": "@item()?['Modified']",
                  "IsActive": true,
                  "LastWrittenRun": "@workflow()?['run']?['name']",
                  "LastWrittenAt": "@utcNow()"
                }
              }
            },
            "Select_Current_PO_Document_Keys": {
              "runAfter": {
                "Build_PO_Document_Payloads": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Build_PO_Document_Payloads')",
                "select": "@item()?['Title']"
              }
            },
            "Filter_Review_Required_PO_Documents": {
              "runAfter": {
                "Build_PO_Document_Payloads": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_PO_Document_Payloads')",
                "where": "@equals(item()?['ClassificationStatus'],'REVIEW_REQUIRED')"
              }
            },
            "Select_Existing_PO_Documents_Keys": {
              "runAfter": {
                "Select_Current_PO_Document_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_PO_Documents')?['value']",
                "select": "@item()?['Title']"
              }
            },
            "Select_Existing_PO_Documents_States": {
              "runAfter": {
                "Select_Existing_PO_Documents_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_PO_Documents')?['value']",
                "select": "@concat(item()?['Title'],'#',string(item()?['SourceModified']),'#',if(equals(item()?['IsActive'],true),'1','0'))"
              }
            },
            "Filter_New_PO_Documents": {
              "runAfter": {
                "Select_Existing_PO_Documents_States": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_PO_Document_Payloads')",
                "where": "@not(contains(body('Select_Existing_PO_Documents_Keys'), item()?['Title']))"
              }
            },
            "Filter_Changed_PO_Documents": {
              "runAfter": {
                "Filter_New_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_PO_Document_Payloads')",
                "where": "@and(contains(body('Select_Existing_PO_Documents_Keys'), item()?['Title']), not(contains(body('Select_Existing_PO_Documents_States'), concat(item()?['Title'],'#',string(item()?['SourceModified']),'#1'))))"
              }
            },
            "Filter_Vanished_PO_Documents": {
              "runAfter": {
                "Filter_Changed_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Get_Existing_PO_Documents')?['value']",
                "where": "@and(equals(item()?['IsActive'],true), not(contains(body('Select_Existing_PO_Documents_Keys'), item()?['Title'])))"
              }
            },
            "Create_New_PO_Documents": {
              "runAfter": {
                "Filter_Vanished_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_New_PO_Documents')",
              "actions": {
                "Create_PO_Documents_Item": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP Procurement Documents')/items",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@{string(items('Create_New_PO_Documents'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Update_Changed_PO_Documents": {
              "runAfter": {
                "Create_New_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_Changed_PO_Documents')",
              "actions": {
                "Find_PO_Documents_Item_Id": {
                  "runAfter": {},
                  "type": "Query",
                  "inputs": {
                    "from": "@body('Get_Existing_PO_Documents')?['value']",
                    "where": "@equals(item()?['Title'], items('Update_Changed_PO_Documents')?['Title'])"
                  }
                },
                "Update_PO_Documents_Item": {
                  "runAfter": {
                    "Find_PO_Documents_Item_Id": [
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP Procurement Documents')/items(@{first(body('Find_PO_Documents_Item_Id'))?['Id']})",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": "@{string(items('Update_Changed_PO_Documents'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Build_PO_Document_Run_Log": {
              "runAfter": {
                "Update_Changed_PO_Documents": [
                  "Succeeded"
                ],
                "Filter_Review_Required_PO_Documents": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": {
                "Title": "@concat(items('Index_Direct_PO_Documents')?['projectNumber'], ' Procurement Documents ', workflow()?['run']?['name'])",
                "ProjectNumber": "@items('Index_Direct_PO_Documents')?['projectNumber']",
                "Importer": "Procurement Document Inventory",
                "RunStatus": "SUCCEEDED",
                "Details": "@concat('Indexed recursive PO/invoice/RFQ PDF/XLSX metadata only; document content was not extracted. Files found: ', string(length(body('Filter_Procurement_Documents'))), '; created: ', string(length(body('Filter_New_PO_Documents'))), '; updated: ', string(length(body('Filter_Changed_PO_Documents'))), '; classification review required: ', string(length(body('Filter_Review_Required_PO_Documents'))), '.')"
              }
            },
            "Write_PO_Document_Run_Log": {
              "runAfter": {
                "Build_PO_Document_Run_Log": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Import Runs')/items",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": "@{string(outputs('Build_PO_Document_Run_Log'))}"
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          }
        },
        "Filter_Failed_Document_Steps": {
          "runAfter": {
            "Index_Project_PO_Documents": [
              "Failed",
              "TimedOut"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@result('Index_Project_PO_Documents')",
            "where": "@contains(createArray('Failed','TimedOut'), item()?['status'])"
          }
        },
        "Select_Failed_Document_Steps": {
          "runAfter": {
            "Filter_Failed_Document_Steps": [
              "Succeeded"
            ]
          },
          "type": "Select",
          "inputs": {
            "from": "@body('Filter_Failed_Document_Steps')",
            "select": {
              "step": "@item()?['name']",
              "status": "@item()?['status']",
              "error": "@coalesce(item()?['error']?['message'], item()?['code'], '')"
            }
          }
        },
        "Build_Document_Failure_Log": {
          "runAfter": {
            "Select_Failed_Document_Steps": [
              "Succeeded"
            ]
          },
          "type": "Compose",
          "inputs": {
            "Title": "@concat(items('Index_Direct_PO_Documents')?['projectNumber'], ' Procurement Documents ', workflow()?['run']?['name'])",
            "ProjectNumber": "@items('Index_Direct_PO_Documents')?['projectNumber']",
            "Importer": "Procurement Document Inventory",
            "RunStatus": "FAILED",
            "Details": "@concat(if(empty(variables('StopReason')), '', concat(variables('StopReason'), ' | ')), 'failed steps: ', string(body('Select_Failed_Document_Steps')))"
          }
        },
        "Write_Document_Failure_Log": {
          "runAfter": {
            "Build_Document_Failure_Log": [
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP Import Runs')/items",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": "@{string(outputs('Build_Document_Failure_Log'))}"
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Record_Failed_Document_Project": {
          "runAfter": {
            "Write_Document_Failure_Log": [
              "Succeeded",
              "Failed",
              "TimedOut"
            ]
          },
          "type": "AppendToArrayVariable",
          "inputs": {
            "name": "FailedDocumentProjects",
            "value": "@items('Index_Direct_PO_Documents')?['projectNumber']"
          }
        }
      },
      "runtimeConfiguration": {
        "concurrency": {
          "repetitions": 1
        }
      }
    },
    "Import_Projects": {
      "runAfter": {
        "Log_Missing_Tracker_Projects": [
          "Succeeded"
        ]
      },
      "type": "Foreach",
      "foreach": "@variables('Project_Config')",
      "actions": {
        "Reset_Stop_Reason": {
          "runAfter": {},
          "type": "SetVariable",
          "inputs": {
            "name": "StopReason",
            "value": "@string('')"
          }
        },
        "Import_Project": {
          "runAfter": {
            "Reset_Stop_Reason": [
              "Succeeded"
            ]
          },
          "type": "Scope",
          "actions": {
            "List_Tracker_Files": {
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
                  "parameters/uri": "_api/web/GetFolderByServerRelativeUrl('@{replace(items('Import_Projects')?['trackerFolder'],'''','''''')}')/Files?$select=Name,ServerRelativeUrl,TimeLastModified",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Filter_Tracker_Files": {
              "runAfter": {
                "List_Tracker_Files": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('List_Tracker_Files')?['value']",
                "where": "@and(startsWith(toLower(item()?['Name']),'po tracker'), endsWith(toLower(item()?['Name']),'.xlsx'))"
              }
            },
            "Check_Tracker_Found": {
              "runAfter": {
                "Filter_Tracker_Files": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@empty(body('Filter_Tracker_Files'))",
              "actions": {
                "Set_Stop_No_Tracker_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'No PO Tracker*.xlsx in ', items('Import_Projects')?['trackerFolder'])}"
                  }
                },
                "Stop_No_Tracker": {
                  "runAfter": {
                    "Set_Stop_No_Tracker_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Newest_Tracker": {
              "runAfter": {
                "Check_Tracker_Found": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": "@last(sort(body('Filter_Tracker_Files'), 'TimeLastModified'))"
            },
            "Get_Source_Tracker_Metadata": {
              "runAfter": {
                "Newest_Tracker": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "GetFileMetadataByPath"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                  "path": "@substring(outputs('Newest_Tracker')?['ServerRelativeUrl'], 33)"
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Copy_Tracker_To_Staging": {
              "runAfter": {
                "Get_Source_Tracker_Metadata": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "CopyFileAsync"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects",
                  "parameters/sourceFileId": "@body('Get_Source_Tracker_Metadata')?['Id']",
                  "parameters/destinationDataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                  "parameters/destinationFolderPath": "/ERP Staging",
                  "parameters/nameConflictBehavior": 1
                },
                "authentication": "@parameters('$authentication')",
                "retryPolicy": {
                  "type": "exponential",
                  "count": 4,
                  "interval": "PT20S"
                }
              }
            },
            "Get_Staging_Copy_Metadata": {
              "runAfter": {
                "Copy_Tracker_To_Staging": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                  "connectionName": "shared_sharepointonline",
                  "operationId": "GetFileMetadataByPath"
                },
                "parameters": {
                  "dataset": "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP",
                  "path": "@concat('/ERP Staging/', outputs('Newest_Tracker')?['Name'])"
                },
                "authentication": "@parameters('$authentication')",
                "retryPolicy": {
                  "type": "exponential",
                  "count": 4,
                  "interval": "PT15S"
                }
              }
            },
            "Run_PO_Tracker_Script": {
              "runAfter": {
                "Get_Staging_Copy_Metadata": [
                  "Succeeded"
                ]
              },
              "type": "OpenApiConnection",
              "inputs": {
                "host": {
                  "apiId": "/providers/Microsoft.PowerApps/apis/shared_excelonlinebusiness",
                  "connectionName": "shared_excelonlinebusiness",
                  "operationId": "RunScriptProd"
                },
                "parameters": {
                  "source": "__EXCEL_SOURCE__",
                  "drive": "__EXCEL_DRIVE__",
                  "file": "@body('Get_Staging_Copy_Metadata')?['Id']",
                  "scriptId": "__EXCEL_SCRIPT_ID__",
                  "ScriptParameters/projectNumber": "@items('Import_Projects')?['projectNumber']",
                  "ScriptParameters/sourceName": "@outputs('Newest_Tracker')?['Name']"
                },
                "authentication": "@parameters('$authentication')",
                "retryPolicy": {
                  "type": "exponential",
                  "count": 4,
                  "interval": "PT30S"
                }
              }
            },
            "Import_Result": {
              "runAfter": {
                "Run_PO_Tracker_Script": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": "@body('Run_PO_Tracker_Script')?['result']"
            },
            "Validate_Import": {
              "runAfter": {
                "Import_Result": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@and(equals(outputs('Import_Result')?['schemaVersion'],'PO-TRACKER-IMPORT-2'), greater(coalesce(outputs('Import_Result')?['summary']?['lineCount'],0),0), equals(outputs('Import_Result')?['projectNumber'], items('Import_Projects')?['projectNumber']))",
              "actions": {},
              "else": {
                "actions": {
                  "Set_Stop_Import_Rejected_Reason": {
                    "runAfter": {},
                    "type": "SetVariable",
                    "inputs": {
                      "name": "StopReason",
                      "value": "@{concat('FLOW3_STOP: ', 'Import rejected (expected schema PO-TRACKER-IMPORT-2; update the Office Script if older). schema=', string(outputs('Import_Result')?['schemaVersion']), ' lines=', string(outputs('Import_Result')?['summary']?['lineCount']), ' sheets=', string(outputs('Import_Result')?['sheetsScanned']), ' errors=', string(outputs('Import_Result')?['exceptions']))}"
                    }
                  },
                  "Stop_Import_Rejected": {
                    "runAfter": {
                      "Set_Stop_Import_Rejected_Reason": [
                        "Succeeded"
                      ]
                    },
                    "type": "Compose",
                    "inputs": "@int(variables('StopReason'))"
                  }
                }
              }
            },
            "Get_Existing_Lines": {
              "runAfter": {
                "Validate_Import": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP PO Lines')/items?$select=Id,Title,RowHash,IsActive&$filter=ProjectNumber eq '@{items('Import_Projects')?['projectNumber']}'&$top=5000",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Check_Line_Page_Size": {
              "runAfter": {
                "Get_Existing_Lines": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@greaterOrEquals(length(body('Get_Existing_Lines')?['value']), 5000)",
              "actions": {
                "Set_Stop_Too_Many_Lines_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'ERP PO Lines has 5000+ rows for this project; paging must be added before importing.')}"
                  }
                },
                "Stop_Too_Many_Lines": {
                  "runAfter": {
                    "Set_Stop_Too_Many_Lines_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Build_Line_Payloads": {
              "runAfter": {
                "Check_Line_Page_Size": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@outputs('Import_Result')?['lines']",
                "select": {
                  "Title": "@item()?['lineKey']",
                  "ProjectNumber": "@take(coalesce(string(item()?['projectNumber']),''),255)",
                  "PoNumber": "@take(coalesce(string(item()?['poNumber']),''),255)",
                  "PoDate": "@if(empty(item()?['poDate']),null,concat(item()?['poDate'],'T12:00:00Z'))",
                  "PoStatus": "@take(coalesce(string(item()?['poStatus']),''),255)",
                  "LineStatus": "@take(coalesce(string(item()?['lineStatus']),''),255)",
                  "LineType": "@take(coalesce(string(item()?['lineType']),''),255)",
                  "Supplier": "@take(coalesce(string(item()?['supplier']),''),255)",
                  "RaisedBy": "@take(coalesce(string(item()?['raisedBy']),''),255)",
                  "PurchaseCurrency": "@take(coalesce(string(item()?['currency']),''),255)",
                  "SystemName": "@take(coalesce(string(item()?['system']),''),255)",
                  "PartNumber": "@take(coalesce(string(item()?['partNumber']),''),255)",
                  "ItemDescription": "@item()?['description']",
                  "UoM": "@take(coalesce(string(item()?['uom']),''),255)",
                  "QtyOrdered": "@item()?['qtyOrdered']",
                  "QtyReceived": "@item()?['qtyReceived']",
                  "QtyBackordered": "@item()?['qtyBackordered']",
                  "UnitPrice": "@item()?['unitPrice']",
                  "LineTotal": "@item()?['lineTotal']",
                  "DueDate": "@if(empty(item()?['dueDate']),null,concat(item()?['dueDate'],'T12:00:00Z'))",
                  "DueDateText": "@item()?['dueDateRaw']",
                  "ReceivedDate": "@if(empty(item()?['receivedDate']),null,concat(item()?['receivedDate'],'T12:00:00Z'))",
                  "ReceivedDateText": "@item()?['receivedDateRaw']",
                  "GrNumber": "@take(coalesce(string(item()?['grNumber']),''),255)",
                  "LineComments": "@item()?['comments']",
                  "StoresShelf": "@take(coalesce(string(item()?['storesShelf']),''),255)",
                  "HsCode": "@take(coalesce(string(item()?['hsCode']),''),255)",
                  "Eccn": "@take(coalesce(string(item()?['eccn']),''),255)",
                  "CountryOfOrigin": "@take(coalesce(string(item()?['countryOfOrigin']),''),255)",
                  "BlockTitle": "@item()?['blockTitle']",
                  "SourceFile": "@take(coalesce(string(outputs('Import_Result')?['sourceName']),''),255)",
                  "SourceRow": "@item()?['sourceRow']",
                  "ExceptionCodes": "@item()?['exceptionCodes']",
                  "Importable": "@item()?['importable']",
                  "IsActive": true,
                  "RowHash": "@item()?['rowHash']",
                  "LastWrittenRun": "@workflow()?['run']?['name']",
                  "LastWrittenAt": "@utcNow()"
                }
              }
            },
            "Select_Current_Line_Keys": {
              "runAfter": {
                "Build_Line_Payloads": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@outputs('Import_Result')?['lines']",
                "select": "@item()?['lineKey']"
              }
            },
            "Select_Existing_Lines_Keys": {
              "runAfter": {
                "Select_Current_Line_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_Lines')?['value']",
                "select": "@item()?['Title']"
              }
            },
            "Select_Existing_Lines_States": {
              "runAfter": {
                "Select_Existing_Lines_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_Lines')?['value']",
                "select": "@concat(item()?['Title'],'#',string(item()?['RowHash']),'#',if(equals(item()?['IsActive'],true),'1','0'))"
              }
            },
            "Filter_New_Lines": {
              "runAfter": {
                "Select_Existing_Lines_States": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_Line_Payloads')",
                "where": "@not(contains(body('Select_Existing_Lines_Keys'), item()?['Title']))"
              }
            },
            "Filter_Changed_Lines": {
              "runAfter": {
                "Filter_New_Lines": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_Line_Payloads')",
                "where": "@and(contains(body('Select_Existing_Lines_Keys'), item()?['Title']), not(contains(body('Select_Existing_Lines_States'), concat(item()?['Title'],'#',string(item()?['RowHash']),'#1'))))"
              }
            },
            "Filter_Vanished_Lines": {
              "runAfter": {
                "Filter_Changed_Lines": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Get_Existing_Lines')?['value']",
                "where": "@and(equals(item()?['IsActive'],true), not(contains(body('Select_Current_Line_Keys'), item()?['Title'])))"
              }
            },
            "Create_New_Lines": {
              "runAfter": {
                "Filter_Vanished_Lines": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_New_Lines')",
              "actions": {
                "Create_Lines_Item": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP PO Lines')/items",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@{string(items('Create_New_Lines'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Update_Changed_Lines": {
              "runAfter": {
                "Create_New_Lines": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_Changed_Lines')",
              "actions": {
                "Find_Lines_Item_Id": {
                  "runAfter": {},
                  "type": "Query",
                  "inputs": {
                    "from": "@body('Get_Existing_Lines')?['value']",
                    "where": "@equals(item()?['Title'], items('Update_Changed_Lines')?['Title'])"
                  }
                },
                "Update_Lines_Item": {
                  "runAfter": {
                    "Find_Lines_Item_Id": [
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP PO Lines')/items(@{first(body('Find_Lines_Item_Id'))?['Id']})",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": "@{string(items('Update_Changed_Lines'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Deactivation_Allowed": {
              "runAfter": {
                "Update_Changed_Lines": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": "@lessOrEquals(length(body('Filter_Vanished_Lines')), max(25, div(length(body('Get_Existing_Lines')?['value']), 4)))"
            },
            "Deactivate_If_Safe": {
              "runAfter": {
                "Deactivation_Allowed": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@equals(outputs('Deactivation_Allowed'), true)",
              "actions": {
                "Deactivate_Vanished_Lines": {
                  "runAfter": {},
                  "type": "Foreach",
                  "foreach": "@body('Filter_Vanished_Lines')",
                  "actions": {
                    "Deactivate_Vanished_Lines_Item": {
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
                          "parameters/uri": "_api/web/lists/getbytitle('ERP PO Lines')/items(@{items('Deactivate_Vanished_Lines')?['Id']})",
                          "parameters/headers": {
                            "Accept": "application/json;odata=nometadata",
                            "Content-Type": "application/json;odata=nometadata",
                            "IF-MATCH": "*",
                            "X-HTTP-Method": "MERGE"
                          },
                          "parameters/body": "@{string(setProperty(setProperty(json('{\"IsActive\":false}'), 'LastWrittenRun', workflow()?['run']?['name']), 'LastWrittenAt', utcNow()))}"
                        },
                        "authentication": "@parameters('$authentication')"
                      }
                    }
                  },
                  "runtimeConfiguration": {
                    "concurrency": {
                      "repetitions": 10
                    }
                  }
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Get_Existing_Exceptions": {
              "runAfter": {
                "Deactivate_If_Safe": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Import Exceptions')/items?$select=Id,Title,ImportState,IsOpen&$filter=ProjectNumber eq '@{items('Import_Projects')?['projectNumber']}'&$top=5000",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  }
                },
                "authentication": "@parameters('$authentication')"
              }
            },
            "Check_Exception_Page_Size": {
              "runAfter": {
                "Get_Existing_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "If",
              "expression": "@greaterOrEquals(length(body('Get_Existing_Exceptions')?['value']), 5000)",
              "actions": {
                "Set_Stop_Too_Many_Exceptions_Reason": {
                  "runAfter": {},
                  "type": "SetVariable",
                  "inputs": {
                    "name": "StopReason",
                    "value": "@{concat('FLOW3_STOP: ', 'ERP Import Exceptions has 5000+ rows for this project; paging must be added before importing.')}"
                  }
                },
                "Stop_Too_Many_Exceptions": {
                  "runAfter": {
                    "Set_Stop_Too_Many_Exceptions_Reason": [
                      "Succeeded"
                    ]
                  },
                  "type": "Compose",
                  "inputs": "@int(variables('StopReason'))"
                }
              },
              "else": {
                "actions": {}
              }
            },
            "Build_Exception_Payloads": {
              "runAfter": {
                "Check_Exception_Page_Size": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@outputs('Import_Result')?['exceptions']",
                "select": {
                  "Title": "@item()?['exceptionKey']",
                  "ProjectNumber": "@take(coalesce(string(outputs('Import_Result')?['projectNumber']),''),255)",
                  "Severity": "@take(coalesce(string(item()?['severity']),''),255)",
                  "ExceptionCode": "@take(coalesce(string(item()?['code']),''),255)",
                  "Message": "@item()?['message']",
                  "LineKey": "@take(coalesce(string(item()?['lineKey']),''),255)",
                  "SourceFile": "@take(coalesce(string(outputs('Import_Result')?['sourceName']),''),255)",
                  "SourceRow": "@item()?['sourceRow']",
                  "IsOpen": true,
                  "ImportState": "@take(concat(string(item()?['sourceRow']),'|',string(outputs('Import_Result')?['sourceName']),'|',string(item()?['severity']),'|',string(item()?['message'])),255)",
                  "LastWrittenRun": "@workflow()?['run']?['name']",
                  "LastWrittenAt": "@utcNow()"
                }
              }
            },
            "Select_Current_Exception_Keys": {
              "runAfter": {
                "Build_Exception_Payloads": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@outputs('Import_Result')?['exceptions']",
                "select": "@item()?['exceptionKey']"
              }
            },
            "Select_Existing_Exceptions_Keys": {
              "runAfter": {
                "Select_Current_Exception_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_Exceptions')?['value']",
                "select": "@item()?['Title']"
              }
            },
            "Select_Existing_Exceptions_States": {
              "runAfter": {
                "Select_Existing_Exceptions_Keys": [
                  "Succeeded"
                ]
              },
              "type": "Select",
              "inputs": {
                "from": "@body('Get_Existing_Exceptions')?['value']",
                "select": "@concat(item()?['Title'],'#',string(item()?['ImportState']),'#',if(equals(item()?['IsOpen'],true),'1','0'))"
              }
            },
            "Filter_New_Exceptions": {
              "runAfter": {
                "Select_Existing_Exceptions_States": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_Exception_Payloads')",
                "where": "@not(contains(body('Select_Existing_Exceptions_Keys'), item()?['Title']))"
              }
            },
            "Filter_Changed_Exceptions": {
              "runAfter": {
                "Filter_New_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Build_Exception_Payloads')",
                "where": "@and(contains(body('Select_Existing_Exceptions_Keys'), item()?['Title']), not(contains(body('Select_Existing_Exceptions_States'), concat(item()?['Title'],'#',string(item()?['ImportState']),'#1'))))"
              }
            },
            "Filter_Vanished_Exceptions": {
              "runAfter": {
                "Filter_Changed_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Query",
              "inputs": {
                "from": "@body('Get_Existing_Exceptions')?['value']",
                "where": "@and(equals(item()?['IsOpen'],true), not(contains(body('Select_Current_Exception_Keys'), item()?['Title'])))"
              }
            },
            "Create_New_Exceptions": {
              "runAfter": {
                "Filter_Vanished_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_New_Exceptions')",
              "actions": {
                "Create_Exceptions_Item": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP Import Exceptions')/items",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata"
                      },
                      "parameters/body": "@{string(items('Create_New_Exceptions'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Update_Changed_Exceptions": {
              "runAfter": {
                "Create_New_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_Changed_Exceptions')",
              "actions": {
                "Find_Exceptions_Item_Id": {
                  "runAfter": {},
                  "type": "Query",
                  "inputs": {
                    "from": "@body('Get_Existing_Exceptions')?['value']",
                    "where": "@equals(item()?['Title'], items('Update_Changed_Exceptions')?['Title'])"
                  }
                },
                "Update_Exceptions_Item": {
                  "runAfter": {
                    "Find_Exceptions_Item_Id": [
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP Import Exceptions')/items(@{first(body('Find_Exceptions_Item_Id'))?['Id']})",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": "@{string(items('Update_Changed_Exceptions'))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Close_Resolved_Exceptions": {
              "runAfter": {
                "Update_Changed_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Foreach",
              "foreach": "@body('Filter_Vanished_Exceptions')",
              "actions": {
                "Close_Resolved_Exceptions_Item": {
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
                      "parameters/uri": "_api/web/lists/getbytitle('ERP Import Exceptions')/items(@{items('Close_Resolved_Exceptions')?['Id']})",
                      "parameters/headers": {
                        "Accept": "application/json;odata=nometadata",
                        "Content-Type": "application/json;odata=nometadata",
                        "IF-MATCH": "*",
                        "X-HTTP-Method": "MERGE"
                      },
                      "parameters/body": "@{string(setProperty(setProperty(json('{\"IsOpen\":false}'), 'LastWrittenRun', workflow()?['run']?['name']), 'LastWrittenAt', utcNow()))}"
                    },
                    "authentication": "@parameters('$authentication')"
                  }
                }
              },
              "runtimeConfiguration": {
                "concurrency": {
                  "repetitions": 10
                }
              }
            },
            "Build_Run_Log": {
              "runAfter": {
                "Close_Resolved_Exceptions": [
                  "Succeeded"
                ]
              },
              "type": "Compose",
              "inputs": {
                "Title": "@concat(items('Import_Projects')?['projectNumber'], ' PO Tracker ', workflow()?['run']?['name'])",
                "ProjectNumber": "@items('Import_Projects')?['projectNumber']",
                "Importer": "PO Tracker",
                "RunStatus": "@if(equals(outputs('Deactivation_Allowed'), true), 'SUCCEEDED', 'SUCCEEDED_DEACTIVATION_SKIPPED')",
                "SourceFile": "@take(coalesce(string(outputs('Import_Result')?['sourceName']),''),255)",
                "LineCount": "@outputs('Import_Result')?['summary']?['lineCount']",
                "ImportableLineCount": "@outputs('Import_Result')?['summary']?['importableLineCount']",
                "PoCount": "@outputs('Import_Result')?['summary']?['poCount']",
                "CommittedTotal": "@outputs('Import_Result')?['summary']?['committedTotal']",
                "ErrorCount": "@outputs('Import_Result')?['summary']?['errorCount']",
                "WarningCount": "@outputs('Import_Result')?['summary']?['warningCount']",
                "LinesCreated": "@length(body('Filter_New_Lines'))",
                "LinesUpdated": "@length(body('Filter_Changed_Lines'))",
                "LinesDeactivated": "@if(equals(outputs('Deactivation_Allowed'), true), length(body('Filter_Vanished_Lines')), 0)",
                "ExceptionsCreated": "@length(body('Filter_New_Exceptions'))",
                "ExceptionsUpdated": "@length(body('Filter_Changed_Exceptions'))",
                "ExceptionsClosed": "@length(body('Filter_Vanished_Exceptions'))",
                "Details": "@concat('blocks ', string(outputs('Import_Result')?['summary']?['blocksTotalMatched']), '/', string(outputs('Import_Result')?['summary']?['blocksWithTotal']), ' reconciled; unmatched footer total ', string(outputs('Import_Result')?['summary']?['unmatchedFooterTotal']), '; statuses ', string(outputs('Import_Result')?['summary']?['linesByStatus']), '; sheets ', string(outputs('Import_Result')?['sheetsScanned']), '; vanished lines ', string(length(body('Filter_Vanished_Lines'))))"
              }
            },
            "Write_Run_Log": {
              "runAfter": {
                "Build_Run_Log": [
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
                  "parameters/uri": "_api/web/lists/getbytitle('ERP Import Runs')/items",
                  "parameters/headers": {
                    "Accept": "application/json;odata=nometadata",
                    "Content-Type": "application/json;odata=nometadata"
                  },
                  "parameters/body": "@{string(outputs('Build_Run_Log'))}"
                },
                "authentication": "@parameters('$authentication')"
              }
            }
          }
        },
        "Filter_Failed_Steps": {
          "runAfter": {
            "Import_Project": [
              "Failed",
              "TimedOut"
            ]
          },
          "type": "Query",
          "inputs": {
            "from": "@result('Import_Project')",
            "where": "@contains(createArray('Failed','TimedOut'), item()?['status'])"
          }
        },
        "Select_Failed_Steps": {
          "runAfter": {
            "Filter_Failed_Steps": [
              "Succeeded"
            ]
          },
          "type": "Select",
          "inputs": {
            "from": "@body('Filter_Failed_Steps')",
            "select": {
              "step": "@item()?['name']",
              "status": "@item()?['status']",
              "error": "@coalesce(item()?['error']?['message'], item()?['code'], '')"
            }
          }
        },
        "Build_Failure_Log": {
          "runAfter": {
            "Select_Failed_Steps": [
              "Succeeded"
            ]
          },
          "type": "Compose",
          "inputs": {
            "Title": "@concat(items('Import_Projects')?['projectNumber'], ' PO Tracker ', workflow()?['run']?['name'])",
            "ProjectNumber": "@items('Import_Projects')?['projectNumber']",
            "Importer": "PO Tracker",
            "RunStatus": "FAILED",
            "Details": "@concat(if(empty(variables('StopReason')), '', concat(variables('StopReason'), ' | ')), 'failed steps: ', string(body('Select_Failed_Steps')))"
          }
        },
        "Write_Failure_Log": {
          "runAfter": {
            "Build_Failure_Log": [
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
              "parameters/uri": "_api/web/lists/getbytitle('ERP Import Runs')/items",
              "parameters/headers": {
                "Accept": "application/json;odata=nometadata",
                "Content-Type": "application/json;odata=nometadata"
              },
              "parameters/body": "@{string(outputs('Build_Failure_Log'))}"
            },
            "authentication": "@parameters('$authentication')"
          }
        },
        "Record_Failed_Project": {
          "runAfter": {
            "Write_Failure_Log": [
              "Succeeded",
              "Failed",
              "TimedOut"
            ]
          },
          "type": "AppendToArrayVariable",
          "inputs": {
            "name": "FailedProjects",
            "value": "@items('Import_Projects')?['projectNumber']"
          }
        }
      },
      "runtimeConfiguration": {
        "concurrency": {
          "repetitions": 1
        }
      }
    },
    "Check_Failures": {
      "runAfter": {
        "Import_Projects": [
          "Succeeded",
          "Failed",
          "TimedOut"
        ],
        "Index_Direct_PO_Documents": [
          "Succeeded",
          "Failed",
          "TimedOut"
        ]
      },
      "type": "If",
      "expression": "@or(greater(length(variables('FailedProjects')), 0), greater(length(variables('FailedDocumentProjects')), 0))",
      "actions": {
        "Fail_Run": {
          "runAfter": {},
          "type": "Terminate",
          "inputs": {
            "runStatus": "Failed",
            "runError": {
              "code": "PROJECT_PO_INGESTION_FAILED",
              "message": "@{concat('Failed PO Tracker imports: ', join(variables('FailedProjects'), ', '), '; failed PO document index projects: ', join(variables('FailedDocumentProjects'), ', '), '. See the ERP Import Runs list for details.')}"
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

function Resolve-Flow3StarterPackage {
    param([string]$ConfiguredPath)

    $candidate = $ConfiguredPath
    if ([string]::IsNullOrWhiteSpace($candidate)) {
        $candidate = $env:FLOW3_STARTER_PACKAGE
    }
    if (-not [string]::IsNullOrWhiteSpace($candidate)) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            throw "Starter package not found: $candidate"
        }
        return (Resolve-Path -LiteralPath $candidate).Path
    }

    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
    }
    catch {
        throw "Set FLOW3_STARTER_PACKAGE to the exported ERP Procurement Import zip."
    }

    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the exported ERP Procurement Import package (.zip)"
    $dialog.Filter = "ZIP files (*.zip)|*.zip"
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "No starter package selected."
    }
    return $dialog.FileName
}

function ConvertTo-JsonStringLiteral {
    param([string]$Value)
    return (ConvertTo-Json -InputObject $Value -Compress)
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

Write-Host ""
Write-Host ("ERP Procurement Import builder " + $releaseId) -ForegroundColor Cyan

$starterPath = Resolve-Flow3StarterPackage $args[0]
Write-Host ("Starter package: " + $starterPath)

$outputDir = Split-Path -Parent $starterPath
if ($args.Count -gt 1 -and -not [string]::IsNullOrWhiteSpace($args[1])) {
    $outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($args[1])
}
else {
    $outputPath = Join-Path $outputDir $outputName
}
if ($outputPath -eq $starterPath) {
    throw "Output path must differ from the starter package."
}

# ---- read the starter flow
$archive = [System.IO.Compression.ZipFile]::OpenRead($starterPath)
try {
    $entries = @($archive.Entries | Where-Object { $_.FullName -like "*definition.json" -and $_.FullName -notlike "*/apisMap.json" })
    if ($entries.Count -ne 1) {
        throw ("Expected exactly one definition.json in the starter, found " + $entries.Count + ".")
    }
    $definitionEntryName = $entries[0].FullName
    $reader = New-Object System.IO.StreamReader($entries[0].Open())
    try { $starterJson = $reader.ReadToEnd() } finally { $reader.Dispose() }
}
finally {
    $archive.Dispose()
}

$starter = $starterJson | ConvertFrom-Json
if (-not $starter.properties -or -not $starter.properties.definition) {
    throw "Starter definition.json has no properties.definition."
}

# ---- harvest the Excel Run script settings (must point at the ERP site)
# Searches nested scopes too, so an export of an already-built Flow 3 works as a starter.
function Find-RunScriptAction {
    param($Actions)
    if (-not $Actions) { return $null }
    foreach ($property in $Actions.PSObject.Properties) {
        $action = $property.Value
        $inputs = $action.inputs
        if ($inputs -is [System.Management.Automation.PSCustomObject] -and $inputs.host -and $inputs.host.operationId -eq "RunScriptProd") {
            return $action
        }
        $found = Find-RunScriptAction $action.actions
        if ($found) { return $found }
        if ($action.else) {
            $found = Find-RunScriptAction $action.else.actions
            if ($found) { return $found }
        }
    }
    return $null
}
$runScript = Find-RunScriptAction $starter.properties.definition.actions
if (-not $runScript) {
    throw "Starter has no Excel 'Run script' action. Export the ERP Procurement Import flow."
}
$excelSource = [string]$runScript.inputs.parameters.source
$excelDrive = [string]$runScript.inputs.parameters.drive
$excelScriptId = [string]$runScript.inputs.parameters.scriptId
if ($excelSource -notlike ("*" + $erpSiteId + "*")) {
    throw "Starter Run script must use the Houston Operations ERP site (ERP Staging library)."
}
if ([string]::IsNullOrWhiteSpace($excelDrive) -or [string]::IsNullOrWhiteSpace($excelScriptId)) {
    throw "Starter Run script is missing its drive or script."
}
Write-Host ("Excel source: " + $excelSource)
Write-Host ("Script id:    " + $excelScriptId)

foreach ($key in @("shared_sharepointonline", "shared_excelonlinebusiness")) {
    $reference = $starter.properties.connectionReferences.$key
    if (-not $reference) {
        throw "Starter is missing the $key connection."
    }
    $reference.source = "Embedded"
}

# ---- build the new definition
$definitionJson = $definitionTemplate.Replace('"__EXCEL_SOURCE__"', (ConvertTo-JsonStringLiteral $excelSource))
$definitionJson = $definitionJson.Replace('"__EXCEL_DRIVE__"', (ConvertTo-JsonStringLiteral $excelDrive))
$definitionJson = $definitionJson.Replace('"__EXCEL_SCRIPT_ID__"', (ConvertTo-JsonStringLiteral $excelScriptId))
if ($definitionJson.Contains("__EXCEL_")) {
    throw "Internal error: Excel placeholders were not replaced."
}
$definition = $definitionJson | ConvertFrom-Json

if ($starter.properties.definition.metadata) {
    $definition | Add-Member -NotePropertyName metadata -NotePropertyValue $starter.properties.definition.metadata -Force
}
$starter.properties.definition = $definition
$starter.properties.displayName = "ERP Procurement Import"
$description = "Flow 3 " + $releaseId + ": imports project PO Trackers and indexes direct PO document metadata into the Houston Operations ERP lists. Read-only on project sites."
if ($starter.properties.PSObject.Properties.Name -contains "description") {
    $starter.properties.description = $description
}
else {
    $starter.properties | Add-Member -NotePropertyName description -NotePropertyValue $description
}

$flowJson = $starter | ConvertTo-Json -Depth 100

# ---- write the package: copy the starter and swap only definition.json
Copy-Item -LiteralPath $starterPath -Destination $outputPath -Force
(Get-Item -LiteralPath $outputPath).IsReadOnly = $false
$package = [System.IO.Compression.ZipFile]::Open($outputPath, [System.IO.Compression.ZipArchiveMode]::Update)
try {
    $package.GetEntry($definitionEntryName).Delete()
    $entry = $package.CreateEntry($definitionEntryName)
    $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
    try { $writer.Write($flowJson) } finally { $writer.Dispose() }
}
finally {
    $package.Dispose()
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host (" FLOW 3 PACKAGE BUILD COMPLETE  " + $releaseId) -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "Import package:" -ForegroundColor Green
Write-Host ("  " + $outputPath)
Write-Host ""
Write-Host "  Projects   = auto-discovered 600000 Projects folders" -ForegroundColor Yellow
Write-Host "  Schedule   = daily 06:00 Central" -ForegroundColor Yellow
Write-Host "  Script     = PO-TRACKER-IMPORT-2 (re-paste office-scripts/PO-Tracker-Import.ts if older)" -ForegroundColor Yellow
Write-Host "  Writes     = Houston Operations ERP only (ERP Staging + 3 ERP lists)" -ForegroundColor Yellow
Write-Host "  Deletes    = 0" -ForegroundColor Green
Write-Host ""
Write-Host "Import using: Power Automate > Import > Import Package (Legacy)" -ForegroundColor Yellow
Write-Host "  Choose 'Update' on ERP Procurement Import and select the existing connections." -ForegroundColor Yellow
Write-Host "Flow 1 live intake and Flow 2 reconciliation are unaffected by this script." -ForegroundColor Yellow
