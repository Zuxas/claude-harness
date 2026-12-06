# register-harness-tasks.ps1
# Registers Windows Task Scheduler entries for harness automation.
# MUST be run as Administrator.
#
# USAGE:
#   .\register-harness-tasks.ps1          # register all tasks
#   .\register-harness-tasks.ps1 -Remove  # remove all harness tasks
#   .\register-harness-tasks.ps1 -Only Zuxas-DataMoat-Backup   # just these
#     (-Only lets the backup come back without re-enabling the nightly, #76)
#
# Last updated: 2026-04-27 -- snapshot + drift PR moved to early morning
# (4:30am / 4:50am) so handoff state is fresh when user starts the day.
# Nightly harness stays at 17:30/18:30 because it depends on the 5pm
# meta-analyzer scraper.

param(
    [switch]$Remove,
    [string[]]$Only
)

# Resolve roots (env override or derive from location); see _roots.ps1 (#51).
. "$PSScriptRoot\_roots.ps1"


$Tasks = @(
    @{
        Name     = "Zuxas-Harness-Nightly"
        Desc     = "5:30 PM daily - detect meta shifts, retune APLs, parse MTGA logs, process inbox"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HarnessRoot\scripts\nightly-harness.ps1`""
        Trigger  = "daily"
        Time     = "17:30"
    },
    @{
        Name     = "Zuxas-Harness-Nightly-Standard"
        Desc     = "6:30 PM daily - nightly harness for Standard format"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HarnessRoot\scripts\nightly-harness.ps1`" -Format standard"
        Trigger  = "daily"
        Time     = "18:30"
    },
    @{
        Name     = "Zuxas-Harness-InboxWatcher"
        Desc     = "On login - watches inbox folder for new files to compile"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Minimized -File `"$HarnessRoot\scripts\watch-inbox.ps1`""
        Trigger  = "logon"
    },
    @{
        # Updated 2026-04-27 -- moved from 23:00 to 04:30. Shift-handoff
        # snapshot pattern from Anthropic effective-harness post. Captures
        # state in the early morning so when user sits down to work, latest-
        # snapshot.md reflects the freshest possible handoff (overnight
        # commits, drift findings, lint state all current).
        Name     = "Zuxas-Harness-SessionSnapshot"
        Desc     = "4:30 AM daily - regenerate latest-snapshot.md with drift findings + lint state"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HarnessRoot\scripts\session-snapshot.ps1`" -RunDriftDetect -RunLint -RouteDriftFindings"
        Trigger  = "daily"
        Time     = "04:30"
    },
    @{
        # Backstop in case the 4:30am slot was missed (PC off / asleep).
        # Snapshot is idempotent enough that running on next login is fine --
        # the timestamped snapshot just captures whenever-it-was. The 12h
        # threshold prevents thrashing on multiple logins per day.
        Name     = "Zuxas-Harness-SessionSnapshot-Login"
        Desc     = "On login - regenerate snapshot if last snapshot is older than 12 hours"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -Command `"& { `$latest = '$HarnessRoot\state\latest-snapshot.md'; if ((Test-Path `$latest) -and ((Get-Date) - (Get-Item `$latest).LastWriteTime).TotalHours -lt 12) { exit 0 }; & '$HarnessRoot\scripts\session-snapshot.ps1' -RunDriftDetect -RunLint -RouteDriftFindings }`""
        Trigger  = "logon"
    },
    @{
        # Updated 2026-04-27 -- moved from 23:30 to 04:50. Tier 3 Gemma drift
        # PR pattern from OpenAI Codex harness-engineering blog post. Reads
        # day's harness state (snapshot, git log, drift, imperfections, specs)
        # and produces a structured recommendation report at
        # harness/inbox/drift-pr--YYYY-MM-DD.md. Runs at 04:50, 20 minutes
        # after the 04:30 snapshot completes -- gives Gemma a stable, freshly-
        # written snapshot to consume. ~$0.00 cost (local Gemma 4 12B via
        # Ollama). Typical runtime: 90-150 seconds.
        Name     = "Zuxas-Harness-DriftPR"
        Desc     = "4:50 AM daily - Gemma generates next-session drift PR from today's harness state"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HarnessRoot\scripts\gemma-drift-pr.ps1`""
        Trigger  = "daily"
        Time     = "04:50"
    },
    @{
        # #76: this action was set by hand and ended up as
        # `-File " E:\...\backup-data-moat.ps1\` (leading space, and the
        # trailing backslash escaped the closing quote), so every run failed.
        # Registered from here like the rest so the quoting is the tested form.
        Name     = "Zuxas-DataMoat-Backup"
        Desc     = "Sunday 5:30 AM - zip the DBs, MEMORY.md, gitignored knowledge and Team Resolve to another disk"
        Action   = "powershell.exe"
        Args     = "-ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HarnessRoot\scripts\backup-data-moat.ps1`""
        Trigger  = "weekly"
        Time     = "05:30"
    }
)

if ($Only) {
    $unknown = $Only | Where-Object { $_ -notin $Tasks.Name }
    if ($unknown) { Write-Host "ERROR: unknown task(s): $($unknown -join ', ')" -ForegroundColor Red; exit 1 }
    $Tasks = @($Tasks | Where-Object { $_.Name -in $Only })
}

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "ERROR: Must run as Administrator." -ForegroundColor Red
    Write-Host "Right-click PowerShell -> Run as administrator, then retry." -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Zuxas Harness - Task Registration" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
$scope = if ($Only) { "selected task(s): $($Tasks.Name -join ', ')" } else { "all harness tasks" }
if ($Remove) {
    Write-Host "Removing $scope..." -ForegroundColor Yellow
    $failed = 0
    foreach ($task in $Tasks) {
        try {
            # Only ObjectNotFound means absent; any other lookup error (access
            # denied, scheduler down) is a failure, not a "not found" (#76).
            $found = Get-ScheduledTask -TaskName $task.Name -ErrorAction SilentlyContinue -ErrorVariable lookupErr
            if ($lookupErr -and $lookupErr[0].CategoryInfo.Category -ne "ObjectNotFound") { throw "lookup failed: $($lookupErr[0])" }
            if ($found) {
                Unregister-ScheduledTask -TaskName $task.Name -Confirm:$false -ErrorAction Stop
                Write-Host "  [REMOVED] $($task.Name)" -ForegroundColor Green
            } else {
                Write-Host "  [SKIP] $($task.Name) - not found" -ForegroundColor Yellow
            }
        } catch {
            Write-Host "  [FAIL] $($task.Name): $_" -ForegroundColor Red
            $failed++
        }
    }
    Write-Host ""
    if ($failed) { Write-Host "$failed removal(s) failed." -ForegroundColor Red; exit 1 }
    Write-Host "Removed $scope." -ForegroundColor Green
    exit 0
}

$okCount = 0
foreach ($task in $Tasks) {
    Write-Host "Registering: $($task.Name)..." -ForegroundColor Cyan
    Write-Host "  $($task.Desc)" -ForegroundColor Gray

    try {
        # No pre-delete: -Force replaces in place, so a failed build or register
        # leaves the old task as it was (#76). Every cmdlet is -ErrorAction Stop
        # so a non-terminating error lands in catch instead of reaching [OK].
        $action = New-ScheduledTaskAction -Execute $task.Action -Argument $task.Args -WorkingDirectory $HarnessRoot -ErrorAction Stop

        if ($task.Trigger -eq "daily") {
            $trigger = New-ScheduledTaskTrigger -Daily -At $task.Time -ErrorAction Stop
        } elseif ($task.Trigger -eq "weekly") {
            $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $task.Time -ErrorAction Stop
        } elseif ($task.Trigger -eq "logon") {
            $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME -ErrorAction Stop
        }

        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -WakeToRun -ErrorAction Stop

        Register-ScheduledTask -TaskName $task.Name -Action $action -Trigger $trigger -Settings $settings -Description $task.Desc -Force -ErrorAction Stop | Out-Null

        Write-Host "  [OK] $($task.Name)" -ForegroundColor Green
        $okCount++
    } catch {
        Write-Host "  [FAIL] $($task.Name): $_" -ForegroundColor Red
    }
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Results: $okCount/$($Tasks.Count) tasks registered" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
if ($okCount -ne $Tasks.Count) {
    Write-Host "Some tasks failed. Check errors above." -ForegroundColor Red
    exit 1
}
if ($Only) {
    Write-Host "Registered $scope. Other harness tasks were not touched." -ForegroundColor Green
    exit 0
}
Write-Host "All automation layers LIVE." -ForegroundColor Green
Write-Host ""
Write-Host "SCHEDULE (early-morning handoff)" -ForegroundColor Cyan
Write-Host "  4:30 AM daily  -> Session snapshot + drift detect + lint + drift route" -ForegroundColor White
Write-Host "  4:50 AM daily  -> Gemma drift PR generation (Tier 3)" -ForegroundColor White
Write-Host "  5:30 PM daily  -> Nightly harness (Modern)  [needs 5pm scraper data]" -ForegroundColor White
Write-Host "  6:30 PM daily  -> Nightly harness (Standard) [needs 5pm scraper data]" -ForegroundColor White
Write-Host "  On login       -> Inbox watcher (auto-compile)" -ForegroundColor White
Write-Host "  On login       -> Session snapshot backstop (if last snapshot >12h old)" -ForegroundColor White
Write-Host "  Sun 5:30 AM    -> Data-moat backup to another disk" -ForegroundColor White
Write-Host ""
Write-Host "EXISTING (meta-analyzer):" -ForegroundColor Cyan
Write-Host "  6:00 AM daily  -> Background fill (all formats)" -ForegroundColor White
Write-Host "  5:00 PM daily  -> Daily scraper (Standard)" -ForegroundColor White
Write-Host "  Sun midnight   -> Scryfall refresh" -ForegroundColor White
Write-Host ""
Write-Host "FLOW: scraper 5PM -> nightly 5:30PM -> [overnight] -> snapshot 4:30AM -> Gemma 4:50AM" -ForegroundColor Yellow
Write-Host "      morning session reads latest-snapshot.md AND inbox/drift-pr--<date>.md" -ForegroundColor Yellow
Write-Host ""
Write-Host "NOTE: -WakeToRun is enabled -- if PC is asleep at 4:30/4:50, it will wake to" -ForegroundColor Gray
Write-Host "      run the task. If PC is fully off, the on-login backstop catches up." -ForegroundColor Gray
