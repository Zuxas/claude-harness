# backup-data-moat.ps1 -- weekly snapshot of everything git does NOT protect.
# Covers: mtg_meta.db + mtg_archive.db (live-safe sqlite backup), raw MTGO
# captures, harness MEMORY.md + IMPERFECTIONS.md, harness/knowledge/
# (mtg/personal/career are gitignored), Team Resolve git bundle.
# Rotation: keep newest 4.
#
# Fails closed: every promised input is required, the archive is built in a
# per-run staging file, checked by check_backup_age.py --verify, and only then
# published under data-moat-<date>.zip. A failed run leaves the previous good
# archive (even one from the same day) and the rotation untouched.
#
# Registered weekly by register-harness-tasks.ps1 (task Zuxas-DataMoat-Backup).
# Do not set the task action by hand: schtasks /TR mangled the quotes twice
# (12 failed runs 2026-07..09, then a leading space + trailing backslash that
# left the task failing from 2026-09-27 until it was disabled, #76).
#
# Staleness is checked by scripts/check_backup_age.py (drift-detect check 10).
#
# ASCII-only on purpose (Windows PowerShell 5.1 reads .ps1 as cp1252).

param(
    # A different physical disk from the data. Override with ZUXAS_BACKUP_DEST.
    [string]$Dest = $(if ($env:ZUXAS_BACKUP_DEST) { $env:ZUXAS_BACKUP_DEST } else { "F:\backups\data-moat" }),
    [string]$DataDir = $(if ($env:ZUXAS_MTG_DATA) { $env:ZUXAS_MTG_DATA } else { "E:\mtg-data" })
)

. "$PSScriptRoot\_roots.ps1"
$ErrorActionPreference = "Stop"
$TeamResolve = Join-Path $ProjectRoot "Team Resolve"

# Physical disk(s) behind a path. Two partitions of one disk share a DiskIndex;
# a spanned volume has several. A UNC path or mapped network drive is off this
# box, so it counts as its own disk.
function Get-DiskIds([string]$Path) {
    $root = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($Path))
    if ($root.StartsWith("\\")) { return "net:$root" }
    if (([System.IO.DriveInfo]$root).DriveType -eq "Network") { return "net:$root" }
    $dev = $root.Substring(0, 2)
    try {
        $parts = @(Get-CimInstance -OperationTimeoutSec 30 -ErrorAction Stop -Query `
            "ASSOCIATORS OF {Win32_LogicalDisk.DeviceID='$dev'} WHERE AssocClass=Win32_LogicalDiskToPartition")
    } catch { throw "cannot establish the physical disk of $Path ($_) -- refusing to back up blind" }
    $disks = @($parts | ForEach-Object { $_.DiskIndex } | Sort-Object -Unique)
    if ($disks.Count -eq 0) { throw "cannot establish the physical disk of $Path (no partition for $dev) -- refusing to back up blind" }
    return @($disks | ForEach-Object { "disk:$_" })
}

# Same drive letter is answered without asking WMI; otherwise any shared
# physical disk counts as the same disk.
function Test-SameDisk([string]$A, [string]$B) {
    $ra = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($A))
    $rb = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($B))
    if ($ra -ieq $rb) { return $true }
    $idsB = @(Get-DiskIds $B)
    return [bool](@(Get-DiskIds $A) | Where-Object { $_ -in $idsB })
}

# A backup on the disk it protects is not a backup (#76).
$destFull = [System.IO.Path]::GetFullPath($Dest)
foreach ($src in $DataDir, $HarnessRoot, $TeamResolve) {
    if (Test-SameDisk $Dest $src) {
        throw "Dest $Dest is on the same disk as $src -- point -Dest (or ZUXAS_BACKUP_DEST) at another physical disk"
    }
}

# Every promised input, checked before anything is written.
$required = @(
    (Join-Path $DataDir "mtg_meta.db"), (Join-Path $DataDir "mtg_archive.db"),
    (Join-Path $HarnessRoot "MEMORY.md"), (Join-Path $HarnessRoot "IMPERFECTIONS.md"),
    (Join-Path $HarnessRoot "knowledge"), $TeamResolve
)
foreach ($p in $required) {
    if (-not (Test-Path $p)) { throw "missing $p -- refusing to write a backup without it" }
}

$stamp   = Get-Date -Format "yyyy-MM-dd"
$runId   = [guid]::NewGuid().ToString("N")
$work    = Join-Path $env:TEMP "moat-$stamp-$runId"
$zip     = Join-Path $destFull "data-moat-$stamp.zip"
# Does not match data-moat-*.zip, so neither the checker nor rotation sees it.
$partial = Join-Path $destFull ".partial-$runId.zip"

# Native tools: judge by exit code. Under Stop, PS 5.1 turns redirected stderr
# (git progress) into a terminating error, so relax it for the call only.
function Invoke-Native([string]$What, [scriptblock]$Cmd) {
    $ErrorActionPreference = "Continue"
    $out = & $Cmd 2>&1
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE): $($out -join ' ')" }
}

try {
    New-Item -ItemType Directory -Force -Path $destFull, $work | Out-Null

    # 1) sqlite live-safe snapshots via the backup API (never plain-copy a hot DB).
    foreach ($name in "mtg_meta.db", "mtg_archive.db") {
        $src = Join-Path $DataDir $name
        $dst = Join-Path $work $name
        Invoke-Native "sqlite snapshot of $src" {
            python -c "import pathlib,sqlite3,sys; s=sqlite3.connect(pathlib.Path(sys.argv[1]).absolute().as_uri()+'?mode=ro',uri=True); d=sqlite3.connect(sys.argv[2]); s.backup(d); assert d.execute('pragma quick_check').fetchone()[0]=='ok'; d.close(); s.close()" "$src" "$dst"
        }
    }

    # 1b) raw MTGO captures (irreplaceable: mtgo.log is overwritten every session)
    $raw = Join-Path $DataDir "raw"
    # -Force on every copy: without it hidden files are skipped silently.
    $expect = @("--expect", "knowledge=$(Join-Path $HarnessRoot 'knowledge')")
    # Absent raw/ is fine; a raw that exists but is not a directory is not.
    if (Test-Path -LiteralPath $raw) {
        if (-not (Test-Path -LiteralPath $raw -PathType Container)) { throw "$raw exists but is not a directory" }
        Copy-Item $raw (Join-Path $work "mtg-data-raw") -Recurse -Force
        $expect += @("--expect", "mtg-data-raw=$raw")
    }

    # 2) the gitignored knowledge moat + session memory
    Copy-Item (Join-Path $HarnessRoot "MEMORY.md")        $work -Force
    Copy-Item (Join-Path $HarnessRoot "IMPERFECTIONS.md") $work -Force
    Copy-Item (Join-Path $HarnessRoot "knowledge") (Join-Path $work "knowledge") -Recurse -Force

    # 3) Team Resolve history (local-only repo -> bundle = single-file full clone)
    $bundle = Join-Path $work "team-resolve.bundle"
    Invoke-Native "git bundle of $TeamResolve" { git -C "$TeamResolve" bundle create "$bundle" --all }

    # 4) zip to staging, verify, then publish (replaces a same-day archive only now).
    # Not Compress-Archive: it drops hidden files. --expect checks every source
    # file (hidden included) made it into the archive.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory($work, $partial)
    Invoke-Native "verify $partial" { python "$PSScriptRoot\check_backup_age.py" --verify "$partial" @expect }
    # Replace is atomic on one volume; the old same-day archive is never absent.
    if (Test-Path $zip) { [System.IO.File]::Replace($partial, $zip, [NullString]::Value) } else { Move-Item $partial $zip }
} finally {
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $partial -Force -ErrorAction SilentlyContinue
}

# 5) rotate (keep 4) -- only reached after a verified publish
Get-ChildItem $destFull -Filter "data-moat-*.zip" -File | Sort-Object Name -Descending | Select-Object -Skip 4 | Remove-Item
Write-Host "Backup written: $zip ($([math]::Round((Get-Item $zip).Length/1MB,1)) MB). Kept newest 4."
