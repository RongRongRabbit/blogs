$ErrorActionPreference = 'Stop'
function Capture($Name, [scriptblock]$Action) {
  try { [pscustomobject]@{item=$Name; status='SUCCESS'; value=@(& $Action)} }
  catch { [pscustomobject]@{item=$Name; status='ERROR'; error=$_.Exception.Message} }
}
$items = @(
 Capture 'OS' { Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber }
 Capture 'RDP' { Get-ItemPropertyValue 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server' fDenyTSConnections }
 Capture 'NLA' { Get-ItemPropertyValue 'HKLM:\SYSTEM\CurrentControlSet\Control\Terminal Server\WinStations\RDP-Tcp' UserAuthentication }
 Capture 'NTP' { Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\Parameters' | Select-Object NtpServer,Type }
 Capture 'W32TimeStart' { Get-ItemPropertyValue 'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time' Start }
 Capture 'W32TimeRuntime' { Get-Service W32Time | Select-Object Name,Status,StartType }
 Capture 'NTPRuntime' { $r = & w32tm /query /status 2>&1; if ($LASTEXITCODE -ne 0) { throw ($r -join ' ') }; $r }
 Capture 'SampleValue' { Get-ItemPropertyValue 'HKLM:\SOFTWARE\OSComparisonLab' SampleValue }
 Capture 'Ports' { Get-NetTCPConnection -State Listen | Select-Object LocalAddress,LocalPort }
 Capture 'Users' { Get-LocalUser | Select-Object Name,Enabled }
)
[pscustomobject]@{collectedAt=[DateTime]::UtcNow.ToString('o'); items=$items} | ConvertTo-Json -Depth 6 -Compress
