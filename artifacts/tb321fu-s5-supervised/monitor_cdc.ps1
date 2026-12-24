#requires -Version 5.1
# Fail-safe, read-only USB PnP + CDC monitor for unattended S4 boots.
# ADB/Fastboot/Android recovery are not treated as independent recovery channels.
[CmdletBinding()]
param(
    [ValidateRange(1, 86400)][int]$Seconds = 900,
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
$pnpSnapshots = 0
$loopErrors = 0
$lastHeartbeat = [DateTime]::UtcNow
$meta = [ordered]@{
    status = 'RUNNING'
    started_at = (Get-Date).ToUniversalTime().ToString('o')
    intended_seconds = $Seconds
    actual_seconds = 0
    cdc_port = $null
    cdc_vid_pid = $null
    cdc_instance_fingerprint = $null
    cdc_bytes = 0
    pnp_snapshots = 0
    loop_errors = 0
    qcom_9008_seen = $false
    qcom_9008_instance_fingerprints = @()
    stopped_at = $null
    exit_code = $null
    coverage_complete = $false
}

function Write-Line([string]$msg) {
    $line = ('{0} | {1}' -f (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'), $msg)
    Add-Content -LiteralPath $timeline -Value $line -Encoding ASCII
}
function Get-Fingerprint([string]$value) {
    $bytes = [Text.Encoding]::UTF8.GetBytes($value)
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($hash.ComputeHash($bytes))).Replace('-', '').ToLowerInvariant() }
    finally { $hash.Dispose() }
}
function Get-UsbDevices {
    # Prefer PnP cmdlets; fall back to CIM if the PnP module is unavailable.
    try {
        return @(Get-PnpDevice -ErrorAction Stop | Where-Object {
            $_.InstanceId -match 'VID_(18D1|1209|17EF|05C6)'
        } | ForEach-Object {
            $instance = [string]$_.InstanceId
            $parent = $null
            try { $parent = [string](Get-PnpDeviceProperty -InstanceId $instance -KeyName 'DEVPKEY_Device_Parent' -ErrorAction Stop).Data } catch { }
            [pscustomobject]@{ InstanceId = $instance; FriendlyName = [string]$_.FriendlyName; ParentInstanceId = $parent }
        })
    } catch {
        return @(Get-CimInstance Win32_PnPEntity -ErrorAction Stop | Where-Object {
            $_.PNPDeviceID -match 'VID_(18D1|1209|17EF|05C6)'
        } | ForEach-Object {
            [pscustomobject]@{ InstanceId = [string]$_.PNPDeviceID; FriendlyName = [string]$_.Name; ParentInstanceId = '' }
        })
    }
}
function Get-CdcPort {
    $ports = @(Get-PnpDevice -Class Ports -ErrorAction Stop)
    foreach ($p in $ports) {
        $name = [string]$p.FriendlyName
        $inst = [string]$p.InstanceId
        $m = [regex]::Match($name, '\(COM(\d+)\)')
        if (-not $m.Success) { continue }
        $com = "COM$($m.Groups[1].Value)"
        if ($knownBluetooth -contains $com -or $knownStale -contains $com) { continue }
        # 05C6:9008 is tracked as a Qualcomm boot-ROM candidate, not assumed CDC.
        if ($inst -match 'VID_(1209|18D1|17EF)') {
            return [pscustomobject]@{ Port = $com; InstanceId = $inst; Name = $name }
        }
    }
    return $null
}

Set-Content -LiteralPath $timeline -Value '# USB PnP timeline (read-only monitor; instance IDs fingerprinted)' -Encoding ASCII
[IO.File]::WriteAllBytes($cdcLog, [byte[]]@())
$exitCode = 0
try {
    Write-Line "monitor_start seconds=$Seconds"
    while ($sw.Elapsed.TotalSeconds -lt $Seconds) {
        try {
            $devices = @(Get-UsbDevices)
            $pnpSnapshots++
            $parts = @()
            foreach ($d in $devices) {
                $id = [string]$d.InstanceId
                $vidpid = if ($id -match '(VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4})') { $Matches[1].ToUpperInvariant() } else { 'UNKNOWN' }
                $fingerprint = Get-Fingerprint $id
                $parentId = [string]$d.ParentInstanceId
                $parentFingerprint = if ($parentId) { Get-Fingerprint $parentId } else { 'none' }
                $parentVidPid = if ($parentId -match '(VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4})') { $Matches[1].ToUpperInvariant() } else { 'UNKNOWN' }
                $parts += "$vidpid#$fingerprint parent=$parentVidPid#$parentFingerprint"
                if ($vidpid -eq 'VID_05C6&PID_9008') {
                    $meta.qcom_9008_seen = $true
                    if ($meta.qcom_9008_instance_fingerprints -notcontains $fingerprint) {
                        $meta.qcom_9008_instance_fingerprints += $fingerprint
                        Write-Line "qcom_9008_candidate_seen instance_fingerprint=$fingerprint parent_vid_pid=$parentVidPid parent_fingerprint=$parentFingerprint classification=UNCONFIRMED_NOT_DEVICE_IDENTITY"
                    }
                }
            }
            $sig = ($parts | Sort-Object) -join '|'
            if ($sig -ne $lastUsbSignature) {
                Write-Line "usb_pnp_change snapshot=$pnpSnapshots devices=$($sig -replace '\\|',' ; ')"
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
                        $meta.cdc_vid_pid = if ($cand.InstanceId -match '(VID_[0-9A-Fa-f]{4}&PID_[0-9A-Fa-f]{4})') { $Matches[1].ToUpperInvariant() } else { 'UNKNOWN' }
                        $meta.cdc_instance_fingerprint = Get-Fingerprint $cand.InstanceId
                        $stream = New-Object System.IO.FileStream($cdcLog, [IO.FileMode]::Append, [IO.FileAccess]::Write, [IO.FileShare]::Read)
                        Write-Line "cdc_opened port=$($cand.Port) vid_pid=$($meta.cdc_vid_pid) instance_fingerprint=$($meta.cdc_instance_fingerprint)"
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
                    # Normal serial timeout; continue sampling.
                } catch {
                    Write-Line "cdc_read_error err=$($_.Exception.Message)"
                    if ($null -ne $stream) { $stream.Dispose(); $stream = $null }
                    if ($null -ne $serial) { $serial.Dispose(); $serial = $null }
                }
            }
        } catch {
            $loopErrors++
            Write-Line "monitor_iteration_error count=$loopErrors err=$($_.Exception.Message)"
        }
        if (([DateTime]::UtcNow - $lastHeartbeat).TotalSeconds -ge 10) {
            Write-Line "monitor_heartbeat elapsed_seconds=$([int]$sw.Elapsed.TotalSeconds) pnp_snapshots=$pnpSnapshots loop_errors=$loopErrors"
            $lastHeartbeat = [DateTime]::UtcNow
        }
        Start-Sleep -Milliseconds 250
    }
    if ($sw.Elapsed.TotalSeconds -lt ($Seconds - 2)) {
        throw "monitor ended before required coverage: elapsed=$($sw.Elapsed.TotalSeconds)"
    }
    if ($pnpSnapshots -lt 2) { throw "insufficient PnP snapshots: $pnpSnapshots" }
    if ($loopErrors -ne 0) { throw "monitor had $loopErrors sampling errors; coverage is not complete" }
    $meta.status = 'COMPLETED'
    $meta.coverage_complete = $true
} catch {
    $exitCode = 1
    $meta.status = 'FAILED'
    Write-Line "monitor_fatal_error err=$($_.Exception.Message)"
} finally {
    $meta.actual_seconds = [Math]::Round($sw.Elapsed.TotalSeconds, 2)
    $meta.pnp_snapshots = $pnpSnapshots
    $meta.loop_errors = $loopErrors
    $meta.stopped_at = (Get-Date).ToUniversalTime().ToString('o')
    $meta.exit_code = $exitCode
    if ($null -ne $stream) { try { $stream.Flush(); $stream.Dispose() } catch { $exitCode = 1; $meta.status = 'FAILED' } }
    if ($null -ne $serial) { try { $serial.Close(); $serial.Dispose() } catch { $exitCode = 1; $meta.status = 'FAILED' } }
    $meta.exit_code = $exitCode
    $meta | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $metaPath -Encoding ASCII
    Write-Line "monitor_stop status=$($meta.status) exit_code=$exitCode elapsed_seconds=$($meta.actual_seconds) pnp_snapshots=$pnpSnapshots loop_errors=$loopErrors"
}
exit $exitCode
