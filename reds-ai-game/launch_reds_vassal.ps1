# launch_reds_vassal.ps1 - start VASSAL with the Reds! AI module, quoting paths that contain spaces.
$ErrorActionPreference = 'Stop'
$VASSAL = 'C:\Program Files\VASSAL-3.8.4'
$MOD = Join-Path $PSScriptRoot 'module\Reds_v4.31-AI.vmod'
if (-not (Test-Path $MOD)) { Write-Error "Module not found: $MOD"; exit 1 }
$jre = Join-Path $VASSAL 'jre\bin\javaw.exe'
$parts = @(
  '-Xms1024M', '-Xmx1024M',
  "-Duser.home=$env:USERPROFILE",
  "-Duser.dir=$VASSAL",
  '-cp', 'lib\Vengine.jar', 'VASSAL.launch.Player', '--load', '--', $MOD
)
$argline = ($parts | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
Write-Output ("launching: " + $argline)
Start-Process -FilePath $jre -WorkingDirectory $VASSAL -ArgumentList $argline
