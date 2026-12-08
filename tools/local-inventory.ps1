# Kestrel: read-only inventory of this PC's commands and system objects. Changes nothing.
$out = 'E:\dev\kestrel\knowledge\local'
New-Item -ItemType Directory -Force $out | Out-Null
$ErrorActionPreference = 'SilentlyContinue'

# Every PowerShell command with module and syntax
Get-Command -CommandType Cmdlet, Function | ForEach-Object {
    [pscustomobject]@{ name = $_.Name; type = "$($_.CommandType)"; module = $_.ModuleName
        syntax = ((Get-Command $_.Name -Syntax) -join "`n").Trim() }
} | ConvertTo-Json -Depth 3 | Set-Content "$out\ps-commands.json" -Encoding UTF8

# Command-line tools present in System32 (names only; not executed)
Get-ChildItem "$env:windir\System32\*.exe" | Select-Object Name, @{n='desc';e={$_.VersionInfo.FileDescription}} |
    ConvertTo-Json | Set-Content "$out\system32-tools.json" -Encoding UTF8

Get-Service | Select-Object Name, DisplayName, Status, StartType | ConvertTo-Json | Set-Content "$out\services.json" -Encoding UTF8
Get-ScheduledTask | Select-Object TaskPath, TaskName, State | ConvertTo-Json | Set-Content "$out\scheduled-tasks.json" -Encoding UTF8
Get-CimInstance Win32_PnPSignedDriver | Where-Object DeviceName | Select-Object DeviceName, DeviceClass, DriverVersion, DriverDate, Manufacturer |
    ConvertTo-Json | Set-Content "$out\drivers.json" -Encoding UTF8
Get-NetAdapter | Select-Object Name, InterfaceDescription, Status, LinkSpeed, MediaType | ConvertTo-Json | Set-Content "$out\net-adapters.json" -Encoding UTF8
Get-WinEvent -ListLog * | Where-Object RecordCount | Select-Object LogName, RecordCount, IsEnabled | ConvertTo-Json | Set-Content "$out\event-logs.json" -Encoding UTF8
powercfg /list | Set-Content "$out\power-plans.txt" -Encoding UTF8
Get-CimClass -Namespace root/cimv2 | Where-Object CimClassName -like 'Win32_*' | Select-Object -ExpandProperty CimClassName |
    Set-Content "$out\wmi-classes.txt" -Encoding UTF8

Get-ChildItem $out | Select-Object Name, @{n='KB';e={[int]($_.Length/1KB)}} | Format-Table -AutoSize
