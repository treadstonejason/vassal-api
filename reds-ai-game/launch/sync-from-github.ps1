# sync-from-github.ps1 - bring the "reds ai" folder up to date with the vassal-api repo.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File sync-from-github.ps1
#
# The repo clone lives in .\github\vassal-api. This fetches it, checks out the Reds branch, and
# copies the Reds project (the repo's reds-ai-game folder) into this folder:
#   .\Reds AI.bat, launch_vassal.ps1, Stop Reds AI.bat, HOW TO PLAY.txt, this script   (launch\)
#   .\Reds_v4.31-AI.vmod                                                            (module\)
#   .\python  (the AI program and .\python\general: the C++ general, reds_general.dll, its plans and judge)
#   .\data    (map and counter data)
# Logs and saved games are never touched. Exit code 0 = every file copied and verified byte-identical.
# (This file lives in the repo under reds-ai-game\launch\, so each sync also updates the script itself.)

$ErrorActionPreference = 'Stop'
$R = $PSScriptRoot
$C = Join-Path $R 'github\vassal-api'
$P = Join-Path $C 'reds-ai-game'
$Branch = 'claude/wonderful-curie-1y28g9'          # the branch the Reds work is on (see HANDOVER.md)

if (-not (Test-Path -LiteralPath (Join-Path $C '.git'))) {
    Write-Host "No clone found at $C"
    Write-Host "Create it with: git clone -b $Branch https://github.com/treadstonejason/vassal-api.git `"$C`""
    exit 1
}

# git writes progress to stderr, which PowerShell 5.1 would otherwise treat as a thrown error,
# so every git call runs with Continue and the exit code is checked explicitly.
function Invoke-Git {
    param([string[]]$GitArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & git -C $C @GitArgs 2>&1 | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    return $code
}
function Get-GitText {
    param([string[]]$GitArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & git -C $C @GitArgs 2>&1
    $ErrorActionPreference = $prev
    return (($out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }) -join "`n").Trim()
}

Write-Host "fetching from GitHub ..."
if ((Invoke-Git @('fetch', '--all', '--prune')) -ne 0) {
    Write-Host "git fetch failed - check your network"
    exit 1
}
if ((Invoke-Git @('checkout', $Branch)) -ne 0) {
    Write-Host "could not check out $Branch"
    exit 1
}
if ((Invoke-Git @('pull', '--ff-only')) -ne 0) {
    Write-Host "git pull failed - the clone may have local changes (commit or stash them first)"
    exit 1
}
$head = Get-GitText @('log', '-1', '--format=%h %s')
Write-Host "syncing to: $Branch  ($head)"

$pairs = New-Object System.Collections.ArrayList
function Add-Pairs([string]$srcDir, [string]$dstDir, [string[]]$only = @()) {
    if (-not (Test-Path -LiteralPath $srcDir)) { return }
    Get-ChildItem -LiteralPath $srcDir -File -Force | Where-Object {
        $_.Extension -ne '.log' -and $_.Extension -ne '.so' -and ($only.Count -eq 0 -or $only -contains $_.Extension)
    } | ForEach-Object {
        [void]$pairs.Add([pscustomobject]@{ Src = $_.FullName; Dst = (Join-Path $dstDir $_.Name) })
    }
}
function Add-File([string]$rel, [string]$dst) {
    [void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $P $rel); Dst = $dst })
}

Add-Pairs (Join-Path $P 'launch')         $R
Add-Pairs (Join-Path $P 'python')         (Join-Path $R 'python') @('.py')
Add-Pairs (Join-Path $P 'python\general') (Join-Path $R 'python\general')
Add-Pairs (Join-Path $P 'data')           (Join-Path $R 'data')
Add-File 'module\Reds_v4.31-AI.vmod' (Join-Path $R 'Reds_v4.31-AI.vmod')
foreach ($doc in @('README.md', 'SETUP.md', 'HANDOVER.md', 'RULES_SPEC.md')) {
    Add-File $doc (Join-Path $R "docs\$doc")
}

$copied = 0
$waiting = $false
$bad = New-Object System.Collections.ArrayList
foreach ($p in $pairs) {
    if (-not (Test-Path -LiteralPath $p.Src)) { [void]$bad.Add("missing in repo: $($p.Src)"); continue }
    $dir = Split-Path -Parent $p.Dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $a = (Get-FileHash -LiteralPath $p.Src -Algorithm SHA256).Hash
    # an equal file is left alone: the module is locked while VASSAL is open, but seldom changes
    if (-not (Test-Path -LiteralPath $p.Dst) -or (Get-FileHash -LiteralPath $p.Dst -Algorithm SHA256).Hash -ne $a) {
        if ($p.Dst -like '*.dll' -and (Test-Path -LiteralPath $p.Dst)) {
            # a running AI holds on to the old library; it may be renamed, though, and the next start takes the new one
            Remove-Item -LiteralPath "$($p.Dst).old" -Force -ErrorAction SilentlyContinue
            Move-Item -LiteralPath $p.Dst -Destination "$($p.Dst).old" -Force -ErrorAction SilentlyContinue
        }
        try { Copy-Item -LiteralPath $p.Src -Destination $p.Dst -Force }
        catch {
            if ($p.Dst -notlike '*.vmod') { throw }
            # VASSAL is open and holds the module: leave the new one beside it, Reds AI.bat swaps it in at the next start
            $p.Dst = "$($p.Dst).new"
            Copy-Item -LiteralPath $p.Src -Destination $p.Dst -Force
            $waiting = $true
        }
    }
    elseif ($p.Dst -like '*.vmod' -and (Test-Path -LiteralPath "$($p.Dst).new")) {
        Remove-Item -LiteralPath "$($p.Dst).new" -Force       # an older one that is no longer needed
    }
    $b = (Get-FileHash -LiteralPath $p.Dst -Algorithm SHA256).Hash
    if ($a -eq $b) { $copied++ } else { [void]$bad.Add("hash mismatch: $($p.Dst)") }
}

# stale bytecode would otherwise shadow the new sources
Get-ChildItem -LiteralPath $R -Recurse -Directory -Filter '__pycache__' -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notlike "$C*" } |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host ""
Write-Host "verified byte-identical: $copied / $($pairs.Count)"
if ($bad.Count) {
    Write-Host "problems:"
    $bad | ForEach-Object { Write-Host "   $_" }
    exit 1
}
Write-Host "logs and saved games were left untouched."
if ($waiting) { Write-Host "VASSAL is open: the new module is used once you close VASSAL and start Reds AI.bat." }
exit 0
