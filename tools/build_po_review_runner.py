"""Generate the self-contained, one-run Windows staging review launcher."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "powershell" / "ERP PO Review.ps1"

TEMPLATE = r'''param(
    [string]$StagingPath = "C:\Users\TreyAnderson\Nessco Group\Houston Operations ERP - ERP Staging",
    [string]$ProjectNumber = "526008",
    [string]$PythonPath = (Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "ERP Python environment not found: $PythonPath"
}
if (-not (Test-Path -LiteralPath $StagingPath -PathType Container)) {
    throw "ERP Staging folder not found: $StagingPath"
}

$reader = @'
__READER__
'@

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("Nessco-PO-Review-" + [guid]::NewGuid().ToString("N"))
$null = New-Item -ItemType Directory -Path $tempDir
$readerPath = Join-Path $tempDir "review_po_pdfs.py"

try {
    [System.IO.File]::WriteAllText($readerPath, $reader, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "ERP PO Review - manual bridge pilot" -ForegroundColor Cyan
    Write-Host "Reads at most 3 PDFs from Processing. Writes reports only; no ERP list updates."
    Write-Host "Keep OneDrive running. Online-only PDFs may need time to download."
    & $PythonPath $readerPath --staging $StagingPath --project $ProjectNumber
    if ($LASTEXITCODE -ne 0) {
        throw "Review incomplete (exit $LASTEXITCODE). See findings above and any reports created."
    }
    Write-Host "Reports saved locally. Check PO Review Results in SharePoint to confirm upload." -ForegroundColor Green
}
finally {
    if (Test-Path -LiteralPath $readerPath) {
        Remove-Item -LiteralPath $readerPath -ErrorAction Stop
    }
    Remove-Item -LiteralPath $tempDir -ErrorAction Stop
}
'''


def build():
    reader = (ROOT / "review_po_pdfs.py").read_text(encoding="utf-8")
    if any(line.startswith("'@") for line in reader.splitlines()):
        raise ValueError("Reader would terminate its PowerShell here-string.")
    return TEMPLATE.replace("__READER__", reader.rstrip())


if __name__ == "__main__":
    OUTPUT.write_text(build(), encoding="utf-8-sig")
    print(f"Generated {OUTPUT.name}")
