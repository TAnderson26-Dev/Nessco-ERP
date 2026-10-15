// Minimal subset of the Office Scripts ExcelScript API used by the read-only importers.
declare namespace ExcelScript {
  interface Range {
    getValues(): (string | number | boolean)[][];
    getRowIndex(): number;
    getColumnIndex(): number;
    getAddress(): string;
  }
  interface Worksheet {
    getName(): string;
    getUsedRange(valuesOnly?: boolean): Range;
  }
  interface Workbook {
    getWorksheets(): Worksheet[];
  }
}
