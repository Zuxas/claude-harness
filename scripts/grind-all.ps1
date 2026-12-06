# grind-all.ps1 -- Run the grinder on all Modern decks
# Supports --Until for time-based grinding
#
# USAGE:
#   .\grind-all.ps1                        # 10 iterations per deck
#   .\grind-all.ps1 -Until "8:00"          # grind all decks until 8:00 AM
#   .\grind-all.ps1 -Until "23:00"         # grind until 11 PM
#   .\grind-all.ps1 -Model gpt4o           # use GPT-4o

param(
    [int]$MaxIter = 10,
    [int]$Games = 500,
    [string]$Model = "gemma4",
    [string]$Until = "",
    [int]$Duration = 0
)

# Resolve roots (env override or derive from location); see _roots.ps1 (#51).
. "$PSScriptRoot\_roots.ps1"

$env:OPENAI_API_KEY = [Environment]::GetEnvironmentVariable("OPENAI_API_KEY", "User")
$env:GEMINI_API_KEY = [Environment]::GetEnvironmentVariable("GEMINI_API_KEY", "User")

$Script = "$AgentScripts\apl_grinder.py"

$Decks = @(
    @{Name="Boros Energy"; Target=4.5},
    @{Name="Izzet Prowess"; Target=4.5},
    @{Name="Amulet Titan"; Target=5.0},
    @{Name="Dimir Murktide"; Target=6.5},
    @{Name="Eldrazi Ramp"; Target=5.5},
    @{Name="Domain Zoo"; Target=5.0},
    @{Name="Mono Red Aggro"; Target=4.0},
    @{Name="Esper Blink"; Target=6.5},
    @{Name="Jeskai Blink"; Target=6.5}
)

# Compute the absolute stop time ONCE, before the loop.
# Recomputing it per deck and rolling a past time to "tomorrow" is what made
# the overnight grind never stop, and passing the same wall-clock --until to
# every grinder call let the first deck eat the whole window (issue #12).
$stopDT = $null
if ($Duration -gt 0) {
    $stopDT = (Get-Date).AddMinutes($Duration)
    Write-Host "  Duration: $Duration minutes (until $($stopDT.ToString('HH:mm')))"
} elseif ($Until) {
    $parts = $Until -split ":"
    $stopHour = [int]$parts[0]
    $stopMin  = if ($parts.Count -gt 1) { [int]$parts[1] } else { 0 }
    $stopDT = (Get-Date).Date.AddHours($stopHour).AddMinutes($stopMin)
    if ($stopDT -lt (Get-Date)) { $stopDT = $stopDT.AddDays(1) }  # roll forward ONCE
}
$timed = $null -ne $stopDT

$StopDisplay = if ($timed) { "Until $($stopDT.ToString('yyyy-MM-dd HH:mm'))" } else { "$MaxIter iterations/deck" }
$StartTime = Get-Date
Write-Host ""
Write-Host "============================================"
Write-Host "  GRIND ALL MODERN DECKS"
Write-Host "  Decks: $($Decks.Count) | Model: $Model"
Write-Host "  Mode: $StopDisplay"
Write-Host "============================================"

# Loop through decks, cycling back to start if time remains
$round = 0
$totalImproved = 0
$keepGoing = $true

while ($keepGoing) {
    $round++
    Write-Host ""
    Write-Host "=== ROUND $round ==="
    
    for ($di = 0; $di -lt $Decks.Count; $di++) {
        $deck = $Decks[$di]
        # Time check + per-deck budget
        $deckBudget = 0
        if ($timed) {
            $remaining = ($stopDT - (Get-Date)).TotalMinutes
            if ($remaining -le 0) {
                Write-Host "  STOP TIME REACHED"
                $keepGoing = $false
                break
            }
            # Split the remaining window across the decks still to run this round,
            # so one deck can't consume the whole window. Decks that converge early
            # return their unused time to the ones after them.
            $decksLeft = $Decks.Count - $di
            $deckBudget = [math]::Max(1, [math]::Ceiling($remaining / $decksLeft))
            Write-Host "  [$([math]::Round($remaining)) min remaining; this deck <= $deckBudget min]"
        }

        $name = $deck.Name
        $target = $deck.Target
        Write-Host ""
        Write-Host "--- $name (target T$target) ---"

        $argsList = @($name, "--target", $target, "--max-iterations", $MaxIter, "--games", $Games, "--model", $Model)
        if ($timed) { $argsList += @("--duration", $deckBudget) }  # minutes, not wall-clock --until

        # The grinder writes the path of the file THIS run saved (empty if none)
        # to $savedTo, so an earlier same-day artifact is never re-counted.
        $savedTo = [IO.Path]::GetTempFileName()
        python $Script @argsList --saved-to $savedTo
        # The grinder writes UTF-8 (no BOM); PS 5.1 would otherwise read ANSI.
        $grindFile = (Get-Content $savedTo -Raw -Encoding UTF8 -ErrorAction SilentlyContinue)
        Remove-Item $savedTo -ErrorAction SilentlyContinue

        # Report improvements; do NOT copy them over the canonical APL (#73).
        # A grind result is model-written code: once it is the canonical file,
        # every sim entry point (gauntlets, nightly) imports it in process. A
        # human reviews it and promotes it, same as apl_optimizer's _opt_ files.
        if ($grindFile -and $grindFile.Trim()) {
            Write-Host "  IMPROVED (review, then copy over the deck's APL): $($grindFile.Trim())"
            $totalImproved++
        }
    }
    
    # If not time-based, stop after one round
    if (-not $timed) { $keepGoing = $false }
}

$TotalMin = [math]::Round(((Get-Date) - $StartTime).TotalMinutes, 1)
Write-Host ""
Write-Host "============================================"
Write-Host "  GRIND ALL COMPLETE"
Write-Host "  Rounds: $round | Improved: $totalImproved"  
Write-Host "  Total time: $TotalMin minutes"
Write-Host "============================================"
