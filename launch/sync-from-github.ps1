# sync-from-github.ps1 - bring the desktop "ava ai" folder up to date with the vassal-api repo.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File sync-from-github.ps1
#
# The repo clone lives in .\github\vassal-api. This fetches it, checks out the one working
# branch, and copies the project files over the two deployed layouts used in this folder:
#   * the desktop version: project root + .\unpacked\bridge\AVA-AI-Bridge
#   * the web version (Docker):  .\web version   (same layout as the repo)
#   * Reds!: the repo's reds-ai-game folder, mirrored into .\Reds
# Runtime files - logs, control_config.json, saved games - are never touched.
# Exit code 0 = every file copied and verified byte-identical.
# (This file lives in the repo under launch\, so each sync also updates the script itself.)

$ErrorActionPreference = 'Stop'
$R = $PSScriptRoot
$C = Join-Path $R 'github\vassal-api'
$B = Join-Path $R 'unpacked\bridge\AVA-AI-Bridge'
$W = Join-Path $R 'web version'
$Branch = 'claude/nifty-clarke-uhhkt8'          # the repo's only branch (see HANDOVER.md)

if (-not (Test-Path -LiteralPath (Join-Path $C '.git'))) {
    Write-Host "No clone found at $C"
    Write-Host "Create it with: gh repo clone treadstonejason/vassal-api `"$C`""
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
    Write-Host "git fetch failed - check your network or run: gh auth status"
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

# never overwrite these: they belong to this machine, not to the repo
$Skip = @('control_config.json')

$pairs = New-Object System.Collections.ArrayList
function Add-Pairs([string]$srcDir, [string]$dstDir) {
    if (-not (Test-Path -LiteralPath $srcDir)) { return }
    Get-ChildItem -LiteralPath $srcDir -File -Force | Where-Object {
        $Skip -notcontains $_.Name -and $_.Extension -ne '.log'
    } | ForEach-Object {
        [void]$pairs.Add([pscustomobject]@{ Src = $_.FullName; Dst = (Join-Path $dstDir $_.Name) })
    }
}
function Add-File([string]$rel, [string]$dst) {
    [void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C $rel); Dst = $dst })
}

# desktop version
Add-Pairs (Join-Path $C 'python')        (Join-Path $B 'python')
Add-Pairs (Join-Path $C 'python\general') (Join-Path $B 'python\general')   # the C++ generals
Add-Pairs (Join-Path $C 'python\general\soviet') (Join-Path $B 'python\general\soviet')
Add-Pairs (Join-Path $C 'bridge')        (Join-Path $B 'bridge')
Add-Pairs (Join-Path $C 'bridge\src')    (Join-Path $B 'bridge\src')
Add-Pairs (Join-Path $C 'bridge\assets') (Join-Path $B 'bridge\assets')
Add-Pairs (Join-Path $C 'data')          (Join-Path $B 'data')
Add-Pairs (Join-Path $C 'map-editor')    (Join-Path $B 'map-editor')
Add-Pairs (Join-Path $C 'launch')        $R
foreach ($doc in @('README.md', 'RULES_IMPLEMENTATION.md', 'RULES_AUDIT.md', 'HANDOVER.md')) {
    Add-File $doc (Join-Path $B $doc)
}
Add-File '.gitignore' (Join-Path $R '.gitignore')
Add-File 'module\AVA-v1_31_3_-AI.vmod' (Join-Path $R 'AVA-v1_31_3_-AI.vmod')

# Reds! - the whole reds-ai-game folder of the repo, mirrored into .\Reds (its own folder)
$RedsSrc = Join-Path $C 'reds-ai-game'
$RedsDst = Join-Path $R 'Reds'
if (Test-Path -LiteralPath $RedsSrc) {
    Get-ChildItem -LiteralPath $RedsSrc -Recurse -File -Force | Where-Object {
        $Skip -notcontains $_.Name -and $_.Extension -ne '.log'
    } | ForEach-Object {
        $rel = $_.FullName.Substring($RedsSrc.Length).TrimStart('\')
        [void]$pairs.Add([pscustomobject]@{ Src = $_.FullName; Dst = (Join-Path $RedsDst $rel) })
    }
}

# web version (only if that folder is in use here)
if (Test-Path -LiteralPath $W) {
    Add-Pairs (Join-Path $C 'python') (Join-Path $W 'python')
    Add-Pairs (Join-Path $C 'python\general') (Join-Path $W 'python\general')
    Add-Pairs (Join-Path $C 'python\general\soviet') (Join-Path $W 'python\general\soviet')
    Add-Pairs (Join-Path $C 'data')   (Join-Path $W 'data')
    Add-Pairs (Join-Path $C 'web')    (Join-Path $W 'web')
    Add-File 'module\AVA-v1_31_3_-AI.vmod' (Join-Path $W 'module\AVA-v1_31_3_-AI.vmod')
    Add-File '.dockerignore' (Join-Path $W '.dockerignore')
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
            # a running game holds on to the old library; it may be renamed, though, and the next start takes the new one
            Remove-Item -LiteralPath "$($p.Dst).old" -Force -ErrorAction SilentlyContinue
            Move-Item -LiteralPath $p.Dst -Destination "$($p.Dst).old" -Force -ErrorAction SilentlyContinue
        }
        try { Copy-Item -LiteralPath $p.Src -Destination $p.Dst -Force }
        catch {
            if ($p.Dst -notlike '*.vmod') { throw }
            # VASSAL is open and holds the module: leave the new one beside it, AVA AI.bat swaps it in at the next start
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
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host ""
Write-Host "verified byte-identical: $copied / $($pairs.Count)"
if ($bad.Count) {
    Write-Host "problems:"
    $bad | ForEach-Object { Write-Host "   $_" }
    exit 1
}
Write-Host "logs, control_config.json and saved games were left untouched."
if ($waiting) { Write-Host "VASSAL is open: the new module is used once you close VASSAL and start AVA AI.bat." }
exit 0
