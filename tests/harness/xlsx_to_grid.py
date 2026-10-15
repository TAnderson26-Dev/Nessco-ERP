"""Export the first worksheet that has a PO Tracker header as a getValues()-style grid."""
import datetime as dt
import json
import sys

import openpyxl

EXCEL_EPOCH = dt.datetime(1899, 12, 30)


def to_cell(value):
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        return (value - EXCEL_EPOCH).total_seconds() / 86400
    if isinstance(value, dt.date):
        return (dt.datetime(value.year, value.month, value.day) - EXCEL_EPOCH).days
    if isinstance(value, dt.time):
        return (value.hour * 3600 + value.minute * 60 + value.second) / 86400
    if isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def is_header(row):
    names = {str(v).strip().lower() for v in row if isinstance(v, str)}
    return "status" in names and "po number" in names


def export(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        first = None
        for ws in wb.worksheets:
            rows = [[to_cell(v) for v in row] for row in ws.iter_rows(values_only=True)]
            # trim trailing empty rows/columns like getUsedRange(true)
            while rows and all(v == "" for v in rows[-1]):
                rows.pop()
            width = max((max((i + 1 for i, v in enumerate(r) if v != ""), default=0) for r in rows), default=0)
            rows = [(r + [""] * width)[:width] for r in rows]
            grid = {"sheetName": ws.title, "rowOffset": 0, "values": rows}
            if first is None:
                first = grid
            if any(is_header(r) for r in rows):
                return grid
        return first or {"sheetName": "", "rowOffset": 0, "values": []}
    finally:
        wb.close()


if __name__ == "__main__":
    json.dump(export(sys.argv[1]), sys.stdout)
