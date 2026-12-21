#requires -Version 5.1
# Live capture of the TB321FU XNU USB CDC console on the long-side C1 port.
# Read-only with respect to the device: opens a COM port and writes a local log.
[CmdletBinding()]
param(
    [string]$Output,
    [string]$Port,
    [int]$BaudRate = 115200,
    [int]$Seconds = 900,
    [int]$WaitForPortSeconds = 180,
    [switch]$ListOnly,
    [switch]$Echo
)
$ErrorActionPreference = 'Stop'

# Candidate enumeration copied from upstream/UniXNU-tb710fu/docs/USB_CDC_PORT.md
# and the TB710FU CdcXnu.c development constants. These are NOT verified for
# TB321FU: confirm the real VID/PID/serial/interface via Windows PnP first,
# or pass -Port explicitly with -ListOnly.
$ExpectedVid = 0x1209
$ExpectedPid = 0x0001
$CandidateSerial = 'TB710FUCDC001'

function Get-CdcCandidates {
    $found = @()
    $devices = @(Get-PnpDevice -Class Ports -ErrorAction SilentlyContinue)
    if ($devices.Count -eq 0) {
        $devices = @(Get-CimInstance -ClassName Win32_PnPEntity -ErrorAction SilentlyContinue)
    }
    $devices | ForEach-Object {
        $instanceId = [string]$_.InstanceId
        $friendly = [string]$_.FriendlyName
        if ([string]::IsNullOrWhiteSpace($instanceId)) { $instanceId = [string]$_.PNPDeviceID }
        if ([string]::IsNullOrWhiteSpace($friendly)) { $friendly = [string]$_.Name }
        $idMatch = [regex]::Match($instanceId, 'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})')
        $comMatch = [regex]::Match($friendly, '\(COM(\d+)\)')
        if ($idMatch.Success -and $comMatch.Success) {
            $vid = [Convert]::ToInt32($idMatch.Groups[1].Value, 16)
            $usbPid = [Convert]::ToInt32($idMatch.Groups[2].Value, 16)
            $found += [pscustomobject]@{
                Port       = "COM$($comMatch.Groups[1].Value)"
                Vid        = $vid
                UsbPid     = $usbPid
                InstanceId = $instanceId
                Name       = $friendly
                Expected   = ($vid -eq $ExpectedVid -and $usbPid -eq $ExpectedPid)
            }
        }
    }
    return $found
}

$candidates = @(Get-CdcCandidates)
if ($ListOnly) {
    if ($candidates.Count -eq 0) {
        Write-Output 'No USB serial ports with VID/PID were found.'
    } else {
        $candidates | Select-Object Port, Name, InstanceId, Expected | Format-Table -AutoSize
    }
    return
}

$selectedCandidate = $null
if ([string]::IsNullOrWhiteSpace($Port)) {
    $matches = @($candidates | Where-Object { $_.Expected })
    $deadline = (Get-Date).AddSeconds($WaitForPortSeconds)
    while ($matches.Count -eq 0 -and $WaitForPortSeconds -gt 0 -and (Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 1000
        $matches = @((Get-CdcCandidates) | Where-Object { $_.Expected })
    }
    if ($matches.Count -eq 0) {
        throw "No COM port matching the candidate VID_1209&PID_0001 was found. Run with -ListOnly, verify the actual TB321FU PnP identity (VID/PID/serial may differ), then pass -Port explicitly if needed."
    }
    if ($matches.Count -gt 1) {
        throw "Multiple candidate VID_1209&PID_0001 ports detected: $($matches.Port -join ', '). Pass -Port explicitly."
    }
    $selectedCandidate = $matches[0]
    $Port = $selectedCandidate.Port
    Write-Host "Selected candidate CDC port $Port from $($selectedCandidate.InstanceId) (identity not verified on TB321FU)"
} else {
    $selected = @($candidates | Where-Object { $_.Port -eq $Port })
    if ($selected.Count -eq 1) {
        $selectedCandidate = $selected[0]
        if (-not $selected[0].Expected) {
            Write-Warning "$Port reports VID $(('{0:X4}' -f $selected[0].Vid)) PID $(('{0:X4}' -f $selected[0].UsbPid)), not the candidate 1209:0001."
        }
    }
}

if ([string]::IsNullOrWhiteSpace($Output)) {
    $root = Split-Path -Parent $PSScriptRoot
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $Output = Join-Path $root "logs/c1-cdc-$stamp.log"
}
$Output = [IO.Path]::GetFullPath($Output)
$outDir = Split-Path -Parent $Output
if (-not (Test-Path -LiteralPath $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

$serial = New-Object System.IO.Ports.SerialPort($Port, $BaudRate, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$serial.Handshake = [System.IO.Ports.Handshake]::None
$serial.ReadTimeout = 500
$serial.WriteTimeout = 500
$serial.DtrEnable = $true
$serial.RtsEnable = $false

$opened = $false
$openDeadline = (Get-Date).AddSeconds([Math]::Max(1, $WaitForPortSeconds))
while (-not $opened -and (Get-Date) -lt $openDeadline) {
    try {
        $serial.Open()
        $opened = $true
    } catch {
        Start-Sleep -Milliseconds 1000
    }
}
if (-not $opened) {
    throw "Cannot open $Port for live capture."
}

$stream = New-Object System.IO.FileStream($Output, [IO.FileMode]::Create, [IO.FileAccess]::Write, [IO.FileShare]::Read)
$actualVid = if ($null -ne $selectedCandidate) { '{0:X4}' -f $selectedCandidate.Vid } else { $null }
$actualPid = if ($null -ne $selectedCandidate) { '{0:X4}' -f $selectedCandidate.UsbPid } else { $null }
$actualInstance = if ($null -ne $selectedCandidate) { $selectedCandidate.InstanceId } else { $null }
$meta = [ordered]@{
    port                   = $Port
    baud                   = $BaudRate
    data_bits              = 8
    parity                 = 'none'
    stop_bits              = 1
    started_at             = (Get-Date).ToString('o')
    identity_status        = 'candidate_unverified_on_TB321FU'
    expected_id_candidate  = 'VID_1209&PID_0001'
    serial_candidate       = $CandidateSerial
    actual_port_vid        = $actualVid
    actual_port_pid        = $actualPid
    actual_port_instance   = $actualInstance
    output                 = $Output
}
$metaPath = "$Output.meta.json"
$meta | ConvertTo-Json | Set-Content -LiteralPath $metaPath -Encoding ASCII

Write-Host "Capturing $Port at $BaudRate 8N1 -> $Output (Ctrl+C to stop)"
$watch = [Diagnostics.Stopwatch]::StartNew()
$buffer = New-Object byte[] 4096
try {
    while ($Seconds -le 0 -or $watch.Elapsed.TotalSeconds -lt $Seconds) {
        try {
            $count = $serial.Read($buffer, 0, $buffer.Length)
        } catch [System.TimeoutException] {
            continue
        }
        if ($count -gt 0) {
            $stream.Write($buffer, 0, $count)
            $stream.Flush()
            if ($Echo) {
                [Console]::Out.Write([Text.Encoding]::ASCII.GetString($buffer, 0, $count))
            }
        }
    }
} finally {
    $stream.Flush()
    $stream.Dispose()
    $serial.Close()
    $serial.Dispose()
    Write-Host "Capture finished: $Output ($((Get-Item -LiteralPath $Output).Length) bytes)"
}
