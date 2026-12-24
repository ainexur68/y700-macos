#requires -Version 5.1
# Read-only USB PnP timeline + USB CDC serial capture for the S4 zero-write boot.
# Does not write to the device; only reads COM data and writes local logs.
[CmdletBinding()]
param(
    [int]$Seconds = 900,
    [string]$OutDir = '\\wsl.localhost\Ubuntu-24.04\home\k\01-code\y700-macos\artifacts\tb321fu-s4'
)
$ErrorActionPreference = 'Stop'
$timeline = Join-Path $OutDir 'usb-monitor.log'
$cdcLog = Join-Path $OutDir 'cdc.log'
$metaPath = Join-Path $OutDir 'cdc-meta.json'
$sw = [Diagnostics.Stopwatch]::StartNew()
$knownBluetooth = @('COM3', 'COM4')
$knownStale = @('COM10')
$lastUsbSignature = ''
$serial = $null
$stream = $null
$meta = [ordered]@{
    started_at = (Get-Date).ToString('o')
    seconds = $Seconds
    cdc_port = $null
    cdc_vid_pid = $null
    cdc_instance = $null
    cdc_bytes = 0
    stopped_at = $null
}

function Write-Line([string]$msg) {
    $line = ('{0} | {1}' -f (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'), $msg)
    Add-Content -LiteralPath $timeline -Value $line -Encoding ASCII
}

Set-Content -LiteralPath $timeline -Value '# USB PnP timeline (read-only monitor)' -Encoding ASCII
[IO.File]::WriteAllBytes($cdcLog, [byte[]]@())

function Get-UsbSignature {
    $devs = @(Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object {
        $_.InstanceId -match 'VID_(18D1|1209|17EF|05C6)'
    } | Select-Object -ExpandProperty InstanceId -Unique | Sort-Object)
    return ($devs -join '|')
}

function Get-CdcPort {
    $ports = @(Get-PnpDevice -Class Ports -ErrorAction SilentlyContinue)
    foreach ($p in $ports) {
        $name = [string]$p.FriendlyName
        $inst = [string]$p.InstanceId
        $m = [regex]::Match($name, '\(COM(\d+)\)')
        if (-not $m.Success) { continue }
        $com = "COM$($m.Groups[1].Value)"
        if ($knownBluetooth -contains $com -or $knownStale -contains $com) { continue }
        if ($inst -match 'VID_1209|VID_18D1|VID_17EF') {
            return [pscustomobject]@{ Port = $com; InstanceId = $inst; Name = $name }
        }
    }
    return $null
}

try {
    Write-Line "monitor start (seconds=$Seconds)"
    while ($sw.Elapsed.TotalSeconds -lt $Seconds) {
        $sig = Get-UsbSignature
        if ($sig -ne $lastUsbSignature) {
            Write-Line "usb_pnp_change devices=$($sig -replace '\|',' ; ')"
            $lastUsbSignature = $sig
        }
        if ($null -eq $serial) {
            $cand = Get-CdcPort
            if ($null -ne $cand) {
                try {
                    $serial = New-Object System.IO.Ports.SerialPort($cand.Port, 115200, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
                    $serial.Handshake = [System.IO.Ports.Handshake]::None
                    $serial.ReadTimeout = 300
                    $serial.DtrEnable = $true
                    $serial.RtsEnable = $false
                    $serial.Open()
                    $meta.cdc_port = $cand.Port
                    $meta.cdc_vid_pid = ($cand.InstanceId -replace '.*(VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4}).*','$1')
                    $meta.cdc_instance = $cand.InstanceId
                    $stream = New-Object System.IO.FileStream($cdcLog, [IO.FileMode]::Append, [IO.FileAccess]::Write, [IO.FileShare]::Read)
                    Write-Line "cdc_opened port=$($cand.Port) id=$($meta.cdc_vid_pid)"
                } catch {
                    Write-Line "cdc_open_failed port=$($cand.Port) err=$($_.Exception.Message)"
                    if ($null -ne $serial) { $serial.Dispose(); $serial = $null }
                }
            }
        } else {
            try {
                $buf = New-Object byte[] 4096
                $n = $serial.Read($buf, 0, $buf.Length)
                if ($n -gt 0) {
                    $stream.Write($buf, 0, $n)
                    $stream.Flush()
                    $meta.cdc_bytes = [int64]$meta.cdc_bytes + $n
                }
            } catch [System.TimeoutException] {
                # normal
            } catch {
                Write-Line "cdc_read_error err=$($_.Exception.Message)"
                if ($null -ne $stream) { $stream.Dispose(); $stream = $null }
                if ($null -ne $serial) { $serial.Dispose(); $serial = $null }
            }
        }
        Start-Sleep -Milliseconds 250
    }
} finally {
    $meta.stopped_at = (Get-Date).ToString('o')
    if ($null -ne $stream) { $stream.Flush(); $stream.Dispose() }
    if ($null -ne $serial) { $serial.Close(); $serial.Dispose() }
    $meta | ConvertTo-Json | Set-Content -LiteralPath $metaPath -Encoding ASCII
    Write-Line "monitor stop cdc_bytes=$($meta.cdc_bytes)"
}
