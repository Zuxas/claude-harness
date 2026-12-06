# load-context.ps1
# Loads relevant knowledge blocks based on domain keyword
# Usage: powershell -ExecutionPolicy Bypass -File C:\temp\load-context.ps1 -Domain mtg

param(
    [Parameter(Mandatory=$true)]
    [ValidateSet("mtg", "career", "tech", "personal", "all")]
    [string]$Domain
)

# Resolve roots (env override or derive from location); see _roots.ps1 (#51).
. "$PSScriptRoot\_roots.ps1"

$harnessRoot = "$HarnessRoot"
$knowledgeDir = "$harnessRoot\knowledge"

Write-Host "=== HARNESS CONTEXT LOADER ===" -ForegroundColor Cyan
Write-Host "Domain: $Domain" -ForegroundColor Yellow
Write-Host ""

# Always load index first
$indexPath = "$knowledgeDir\_index.md"
if (Test-Path $indexPath) {
    Write-Host "--- _index.md ---" -ForegroundColor Green
    Get-Content $indexPath
    Write-Host ""
}

# Load domain-specific blocks
if ($Domain -eq "all") {
    $dirs = Get-ChildItem -Path $knowledgeDir -Directory
} else {
    $dirs = Get-ChildItem -Path "$knowledgeDir\$Domain" -Directory -ErrorAction SilentlyContinue
    if (-not $dirs) {
        # Single domain folder
        $dirs = @([PSCustomObject]@{FullName = "$knowledgeDir\$Domain"})
    }
}

foreach ($dir in $dirs) {
    $mdFiles = Get-ChildItem -Path $dir.FullName -Filter "*.md" -ErrorAction SilentlyContinue
    foreach ($file in $mdFiles) {
        Write-Host "--- $($file.Name) ---" -ForegroundColor Green
        Get-Content $file.FullName
        Write-Host ""
    }
}

# MEMORY.md is not printed (#77). It is a ~180 KB history log whose top block
# is stale; current state is WORKPLAN.md. Search it for what the task touches.
Write-Host "MEMORY.md / IMPERFECTIONS.md: search them, do not load (see CLAUDE.md step 3)" -ForegroundColor Magenta

Write-Host "=== CONTEXT LOADED ===" -ForegroundColor Cyan
