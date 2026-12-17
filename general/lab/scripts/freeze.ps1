param([string]$what,[string]$name)
Add-Type -Name N -Namespace W -MemberDefinition '[DllImport("ntdll.dll")] public static extern int NtSuspendProcess(IntPtr h); [DllImport("ntdll.dll")] public static extern int NtResumeProcess(IntPtr h);'
Get-Process $name -ErrorAction SilentlyContinue | ForEach-Object { if($what -eq 'stop'){ [void][W.N]::NtSuspendProcess($_.Handle) } else { [void][W.N]::NtResumeProcess($_.Handle) }; "$what $($_.Id)" }
