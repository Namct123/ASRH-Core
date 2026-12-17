param([string]$Workspace = ".asrh/v2", [string]$Project = "spring")
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    python -m asrh v2 workflow pause --workspace "$Workspace" --project "$Project"
    if ($LASTEXITCODE -ne 0) { throw "ASRH exited with $LASTEXITCODE" }
    Write-Output "Project paused. Press Ctrl+C in the dashboard terminal to stop HTTP."
} finally { Pop-Location }
