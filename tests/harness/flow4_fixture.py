"""Deterministic ERP list fixture shaped like the first live Flow 4 run (Kaskida 625003)."""
import random

VENDORS = [
    "Baker Hughes", "Parker Hannifin", "Swagelok Houston", "Emerson Automation", "Grainger",
    "Fastenal", "MRC Global", "NOV Process", "Smith & Sons <Houston>", "Hydratight",
    "Cameron", "Edgen Murray", "Sandvik", "Flowserve", "Atlas Copco", "Wilson Supply",
    "Lone Star Valve", "Gulf Coast Fabrication", "Applied Industrial", "Motion Industries",
    "Texas Pipe & Supply", "Bray Controls", "Rotork", "ABB",
]
STATUSES = (["RECEIVED"] * 52 + ["OPEN"] * 30 + ["PARTIALLY_RECEIVED"] * 8 + ["BACKORDERED"] * 3
            + ["NOT_ORDERED"] * 5 + ["CANCELLED"] * 2 + ["CHARGE", "CLOSED"])


def sample_lists(seed=625003):
    rng = random.Random(seed)
    projects = [{"Id": 1, "Title": "Kaskida", "ProjectNumber": "625003"}]
    # Like live data: two sub-projects with requisitions only, eight with no records at all.
    projects += [{"Id": 2, "Title": "Kaskida", "ProjectNumber": "625003-100"},
                 {"Id": 3, "Title": "Kaskida", "ProjectNumber": "625003-097"}]
    projects += [{"Id": i + 4, "Title": f"Fixture project {i + 1}", "ProjectNumber": f"6250{10 + i}"}
                 for i in range(8)]
    po = []
    for i in range(654):
        status = rng.choice(STATUSES)
        ordered = rng.choice([1, 2, 4, 10, 25, 100, 2.5])
        received = None if rng.random() < 0.45 else (
            ordered if status == "RECEIVED" else rng.choice([0, 1]))
        due = None
        if rng.random() < 0.18:
            # Flow 3 writes calendar dates as noon UTC.
            due = f"2026-{rng.choice([9, 10, 11, 12]):02d}-{rng.randint(1, 28):02d}T12:00:00Z"
        vendor = VENDORS[min(int(rng.expovariate(0.22)), len(VENDORS) - 1)]
        currency = None if i % 97 == 5 else "USD"
        po.append({
            "Id": i + 1, "Title": f"PO-{4500 + i // 6} line {i % 6 + 1}", "ProjectNumber": "625003",
            "PoNumber": "" if status == "NOT_ORDERED" else f"PO-{4500 + i // 6}",
            "IsActive": True, "Importable": True, "LineStatus": status,
            "PoStatus": "CANCELLED" if status == "CANCELLED" else "OPEN",
            "PurchaseCurrency": currency, "Supplier": vendor,
            "LineTotal": round(rng.uniform(50, 25000) if rng.random() > 0.03 else rng.uniform(-500, -10), 2),
            "RowHash": f"h{i}", "QtyOrdered": ordered, "QtyReceived": received,
            "LineType": "MATERIAL" if i % 23 else "CHARGE", "PartNumber": f"P-{10000 + i}",
            "ItemDescription": ("Gate valve, 2in, 1500# RTJ, A105 body, trim 8, with NACE MR0175 "
                                "certification and full traceability documentation package")
            if i % 5 == 0 else f"Stud bolt kit {i}",
            "UoM": rng.choice(["EA", "FT", "SET", "EA-Each", None]), "DueDate": due,
            "SourceFile": "Kaskida PO Tracker.xlsx", "LastWrittenAt": "2026-10-16T14:00:00Z",
        })
    exceptions = []
    for i in range(360):
        if i < 300:
            sev, code, msg = "INFO", "RECEIVED_QTY_NOT_RECORDED", "Received quantity is blank."
        elif i < 358:
            sev, code, msg = "WARNING", "DUE_DATE_MISSING", "Open line has no due date."
        else:
            sev, code, msg = "ERROR", "LINE_TOTAL_INVALID", "Line total could not be parsed."
        exceptions.append({"Id": i + 1, "Title": f"EX-{i + 1}", "ProjectNumber": "625003",
                           "Severity": sev, "ExceptionCode": code, "Message": msg, "IsOpen": True})
    runs = [{"Id": i + 1, "ProjectNumber": "625003", "Importer": "PO Tracker",
             "RunStatus": "SUCCEEDED", "Created": f"2026-10-16T{10 + i}:00:00Z"} for i in range(4)]
    return {
        "ERP Projects": projects,
        "ERP PO Lines": po,
        "ERP Requisitions": [{"Id": i + 1, "Title": f"REQ-62500{i + 1}", "ProjectId": [1, 1, 2, 2, 3][i]}
                             for i in range(5)],
        "ERP Material Demand Lines": [{"Id": i + 1, "Title": f"Demand {i + 1}",
                                       "Modified": "2026-10-15T12:00:00Z"} for i in range(5)],
        "ERP Import Exceptions": exceptions,
        "ERP Import Runs": runs,
    }
