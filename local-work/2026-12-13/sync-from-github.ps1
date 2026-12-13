# sync-from-github.ps1 - bring this desktop folder up to date with the vassal-api repo.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File sync-from-github.ps1
#
# It fetches the repo clone in .\github\vassal-api, then copies the project files over the
# deployed layout used here (project root + .\unpacked\bridge\AVA-AI-Bridge). Runtime files
# (logs, control_config.json) and everything gitignored are left alone.
# Exit code 0 = every file copied and verified byte-identical.

$ErrorActionPreference = 'Stop'
$R = $PSScriptRoot
$C = Join-Path $R 'github\vassal-api'
$B = Join-Path $R 'unpacked\bridge\AVA-AI-Bridge'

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
$branch = (Get-GitText @('rev-parse', '--abbrev-ref', 'origin/HEAD')) -replace '^origin/', ''
if (-not $branch -or $branch -eq 'origin/HEAD') { $branch = 'claude/nifty-clarke-uhhkt8' }
if ((Invoke-Git @('checkout', $branch)) -ne 0) {
    Write-Host "could not check out $branch"
    exit 1
}
if ((Invoke-Git @('pull', '--ff-only')) -ne 0) {
    Write-Host "git pull failed - the clone may have local changes"
    exit 1
}
$head = Get-GitText @('log', '-1', '--format=%h %s')
Write-Host "syncing to: $branch  ($head)"

$pairs = New-Object System.Collections.ArrayList
function Add-Pairs([string]$srcDir, [string]$dstDir) {
    if (-not (Test-Path -LiteralPath $srcDir)) { return }
    Get-ChildItem -LiteralPath $srcDir -File -Force | ForEach-Object {
        [void]$pairs.Add([pscustomobject]@{ Src = $_.FullName; Dst = (Join-Path $dstDir $_.Name) })
    }
}
Add-Pairs (Join-Path $C 'python')     (Join-Path $B 'python')
Add-Pairs (Join-Path $C 'bridge')     (Join-Path $B 'bridge')
Add-Pairs (Join-Path $C 'bridge\src') (Join-Path $B 'bridge\src')
Add-Pairs (Join-Path $C 'data')       (Join-Path $B 'data')
Add-Pairs (Join-Path $C 'map-editor') (Join-Path $B 'map-editor')
Add-Pairs (Join-Path $C 'launch')     $R
Add-Pairs (Join-Path $C 'tools')      (Join-Path $R 'unpacked')
[void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C 'README.md');               Dst = (Join-Path $B 'README.md') })
[void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C 'RULES_IMPLEMENTATION.md'); Dst = (Join-Path $B 'RULES_IMPLEMENTATION.md') })
[void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C 'PAGE_AUDIT.md');           Dst = (Join-Path $R 'PAGE_AUDIT.md') })
[void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C '.gitignore');              Dst = (Join-Path $R '.gitignore') })
[void]$pairs.Add([pscustomobject]@{ Src = (Join-Path $C 'module\AVA-v1_31_3_-AI.vmod'); Dst = (Join-Path $R 'AVA-v1_31_3_-AI.vmod') })

$copied = 0
$bad = New-Object System.Collections.ArrayList
foreach ($p in $pairs) {
    if (-not (Test-Path -LiteralPath $p.Src)) { [void]$bad.Add("missing in repo: $($p.Src)"); continue }
    $dir = Split-Path -Parent $p.Dst
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    Copy-Item -LiteralPath $p.Src -Destination $p.Dst -Force
    $a = (Get-FileHash -LiteralPath $p.Src -Algorithm SHA256).Hash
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
Write-Host "logs and control_config.json were left untouched (live runtime files)."
exit 0
