param([Parameter(Mandatory=$true)][ValidatePattern('^[D-Zd-z]:$')][string]$Drive)
$ErrorActionPreference='Stop'
# Run only on analysis EC2. Refuse writable, boot or system disks.
$part=Get-Partition -DriveLetter $Drive.Substring(0,1)
$disk=Get-Disk -Number $part.DiskNumber
if ($disk.IsBoot -or $disk.IsSystem -or -not $disk.IsReadOnly) { throw 'Expected read-only non-system snapshot disk' }
$dir=Join-Path $env:TEMP ('oslab-'+[guid]::NewGuid())
New-Item -ItemType Directory $dir | Out-Null
$names=@()
try {
 foreach ($h in @('SYSTEM','SOFTWARE')) {
   $source=Join-Path "$Drive\" "Windows\System32\config\$h"
   Copy-Item -LiteralPath $source -Destination (Join-Path $dir $h)
   $name='OSLab_'+$h+'_'+([guid]::NewGuid().ToString('N'))
   & reg.exe load "HKLM\$name" (Join-Path $dir $h) | Out-Null
   if ($LASTEXITCODE -ne 0) { throw "Hive load failed: $h" }
   $names += $name
 }
 $sys="HKLM:\$($names[0])"
 $soft="HKLM:\$($names[1])"
 $current=Get-ItemPropertyValue "$sys\Select" Current
 $cs="$sys\ControlSet$('{0:D3}' -f [int]$current)"
 function ReadValue($item,$path,$name) {
   try { [pscustomobject]@{item=$item;status='SUCCESS';value=Get-ItemPropertyValue $path $name} }
   catch { [pscustomobject]@{item=$item;status='ERROR';error=$_.Exception.Message} }
 }
 $rows=@(
   ReadValue 'RDP' "$cs\Control\Terminal Server" fDenyTSConnections
   ReadValue 'NLA' "$cs\Control\Terminal Server\WinStations\RDP-Tcp" UserAuthentication
   ReadValue 'NtpServer' "$cs\Services\W32Time\Parameters" NtpServer
   ReadValue 'NtpType' "$cs\Services\W32Time\Parameters" Type
   ReadValue 'W32TimeStart' "$cs\Services\W32Time" Start
   ReadValue 'SampleValue' "$soft\OSComparisonLab" SampleValue
   ReadValue 'OS' "$soft\Microsoft\Windows NT\CurrentVersion" ProductName
   ReadValue 'Build' "$soft\Microsoft\Windows NT\CurrentVersion" CurrentBuild
 )
 [pscustomobject]@{readAt=[DateTime]::UtcNow.ToString('o');controlSet=$current;items=$rows} | ConvertTo-Json -Depth 5 -Compress
} finally {
 [GC]::Collect(); [GC]::WaitForPendingFinalizers()
 foreach ($name in $names) {
   & reg.exe unload "HKLM\$name" | Out-Null
   if ($LASTEXITCODE -ne 0) { Write-Warning "Unload manually: HKLM\$name; temporary files: $dir" }
 }
 Write-Warning "Temporary hive copies: $dir. Verify unloaded, then delete this exact directory manually."
}
