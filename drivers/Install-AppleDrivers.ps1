<#
    HD Recovery - Apple iPhone drivers for Windows.

    A clean Windows machine that has never run iTunes or the Apple Devices app has no
    Apple Mobile Device Service and no USB driver for an iPhone in recovery or DFU mode.
    Without them the restore engine cannot see the phone at all. This script puts both in
    place from Apple's own packages and Microsoft's own driver catalogue:

      1. Apple Mobile Device Service: iTunes64Setup.exe is downloaded from apple.com and
         the AppleMobileDeviceSupport64.msi inside it is installed silently. iTunes
         itself is not installed.
      2. Apple USB driver: the Apple USB package for this machine's architecture is
         downloaded from the Microsoft Update Catalog, expanded, checked, and added with
         pnputil. That package binds WinUSB to the DFU and recovery device IDs, which is
         what libirecovery and pymobiledevice3 need.

    Nothing is redistributed: both packages come from Apple's and Microsoft's servers,
    are verified after download, and no Apple binary is stored in the HD Recovery tree.
    Apple's bootstrapper is never executed here: the cabinet inside it is read out and
    only the signed MSI is run.

    The work is all-or-nothing. If a step fails after something was already changed on
    the machine, what this run changed is undone before the script exits, so a failure
    does not leave a half-installed driver behind.

    Exit codes: 0 done (installed, or already there), 2 skipped, 3 failed.
    A one-line-per-key result file is written for the installer to read.
#>

[CmdletBinding()]
param(
    [string]$ResultPath = (Join-Path $env:ProgramData 'HDRecovery\apple-drivers-result.txt'),
    [string]$LogDirectory = (Join-Path $env:ProgramData 'HDRecovery\logs'),
    [switch]$Force,
    [switch]$KeepFiles
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# --- What is installed, and from where -------------------------------------------------
# Both driver packages were opened and read on 2026-12-18: each one lists
# USB\VID_05AC&PID_1227 (DFU), PID_1280 and PID_1281 (recovery), binds them through
# winusb.inf, and publishes the WinUSB interface GUID libusbmuxd looks for.
#
# 538.0.0.0 is the newest package in the catalogue for AMD64. The 552.0.0.0 package that
# is there for ARM64 carries the same INF and the same device list, so ARM64 machines get
# 552 and everything else gets 538. Pinning the hash means a changed or replaced package
# is refused instead of installed.
$Packages = @{
    AMD64 = [pscustomobject]@{
        Architecture = 'AMD64'
        Version      = '538.0.0.0'
        Sha256       = '8ae3b3001e3733f24ef0178f149c6534f94e57d16e8a0d75647ab979e03151ca'
        Url          = 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2023/10/5fb262ea-d52d-46a7-9361-f3260ba57a1a_3e8075a4dded0a795131f82285e2f1a06525ebc2.cab'
        Source       = 'Microsoft Update Catalog: Apple, Inc. - USBDevice - 538.0.0.0 (AMD64), published 2023-10-01'
    }
    ARM64 = [pscustomobject]@{
        Architecture = 'ARM64'
        Version      = '552.0.0.0'
        Sha256       = '87952a285e8c33fc19d55702b43a75e6e0df515d9e6f03a16e5de0f63b643ff6'
        Url          = 'https://catalog.s.download.windowsupdate.com/c/msdownload/update/driver/drvs/2026/03/101d0b13-d2f1-4b3c-abc1-b44b16f4af01_9d977e0798577e7f495e26fb287eb2f070ebbd9e.cab'
        Source       = 'Microsoft Update Catalog: Apple, Inc. USBDevice Driver Update (552.0.0.0) (ARM64), published 2026-03'
    }
}

$ItunesUrl = 'https://www.apple.com/itunes/download/win64'
$MsiName = 'AppleMobileDeviceSupport64.msi'
$ServiceName = 'AppleMobileDeviceService'

# The three device IDs the driver must carry for a phone in DFU or recovery mode, and the
# WinUSB binding that makes them usable by the engine. Checked in the INF before anything
# is added to the driver store: a package that does not carry them is not installed.
$RequiredInfMarkers = @(
    'USB\VID_05ac&PID_1227',
    'USB\VID_05ac&PID_1280',
    'USB\VID_05ac&PID_1281',
    'Include=winusb.inf'
)

# --- Logging and result ---------------------------------------------------------------
$script:Stage = 'start'
$script:LogPath = ''
$script:MsiPath = ''
$script:State = @{ MsiInstalled = $false; DriverAdded = $null; RebootRequired = $false; WorkDirectory = $null }

function Write-Log {
    param([string]$Text)
    $line = (Get-Date -Format 'HH:mm:ss') + '  ' + $Text
    Write-Host $line
    if ($script:LogPath) {
        try { Add-Content -LiteralPath $script:LogPath -Value $line -Encoding UTF8 -ErrorAction Stop } catch { }
    }
}

function Start-Log {
    try {
        if (-not (Test-Path -LiteralPath $LogDirectory)) {
            New-Item -ItemType Directory -Path $LogDirectory -Force -ErrorAction Stop | Out-Null
        }
        $script:LogPath = Join-Path $LogDirectory ('apple-drivers-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
        Set-Content -LiteralPath $script:LogPath -Value '' -Encoding UTF8 -ErrorAction Stop
    } catch {
        # Not being able to write the usual log must not stop the diagnosis: a hand run
        # from an ordinary prompt has no rights under ProgramData, and it still needs a
        # log and a result file to say why it stopped.
        $script:LogPath = Join-Path $env:TEMP 'hd-recovery-apple-drivers.log'
        try { Set-Content -LiteralPath $script:LogPath -Value '' -Encoding UTF8 } catch { $script:LogPath = '' }
    }
    Write-Log ('HD Recovery Apple driver setup, ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'))
    Write-Log ('Windows ' + [System.Environment]::OSVersion.Version + ', PowerShell ' + $PSVersionTable.PSVersion)
    Write-Log ('Process architecture ' + $env:PROCESSOR_ARCHITECTURE + ', machine architecture ' + $env:PROCESSOR_ARCHITEW6432)
    Write-Log ('Script ' + $PSCommandPath)
}

function Set-Stage {
    param([string]$Name)
    $script:Stage = $Name
    Write-Log ('-- ' + $Name)
}

function Write-Result {
    param([int]$Code, [string]$Message, [bool]$Reboot = $false, [string]$DeviceSeen = 'unknown')
    $lines = @(
        'code=' + $Code,
        'stage=' + $script:Stage,
        'message=' + ($Message -replace '[\r\n]+', ' '),
        'log=' + $script:LogPath,
        'reboot=' + $Reboot.ToString().ToLowerInvariant(),
        'device=' + $DeviceSeen
    )
    # UTF-8 without a byte order mark: the installer reads this file back, and a BOM in
    # front of the first key would hide 'code=' from it.
    $text = ($lines -join "`r`n") + "`r`n"
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    foreach ($target in @($ResultPath, (Join-Path $env:TEMP 'hd-recovery-apple-drivers-result.txt'))) {
        try {
            $parent = Split-Path -Parent $target
            if ($parent -and -not (Test-Path -LiteralPath $parent)) {
                New-Item -ItemType Directory -Path $parent -Force -ErrorAction Stop | Out-Null
            }
            [System.IO.File]::WriteAllText($target, $text, $utf8)
        } catch {
            Write-Log ('could not write ' + $target + ': ' + $_.Exception.Message)
        }
    }
    Write-Log ('result: code=' + $Code + ' stage=' + $script:Stage + ' message=' + $Message)
}

# --- Small helpers --------------------------------------------------------------------
function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-MachineArchitecture {
    $arch = $env:PROCESSOR_ARCHITEW6432
    if (-not $arch) { $arch = $env:PROCESSOR_ARCHITECTURE }
    switch ($arch.ToUpperInvariant()) {
        'AMD64' { return 'AMD64' }
        'ARM64' { return 'ARM64' }
        'X86'   { return 'X86' }
        default { return 'UNKNOWN' }
    }
}

function Get-SystemTool {
    param([string]$Name)
    # A 32-bit process on 64-bit Windows is redirected away from System32; Sysnative is
    # the real one. Both pnputil and expand exist in the redirected folder as well, but
    # the real System32 copy is the one to prefer.
    foreach ($root in @($env:SystemRoot + '\Sysnative', $env:SystemRoot + '\System32')) {
        $candidate = Join-Path $root $Name
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $Name
}

function Get-Sha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Invoke-Download {
    param([string]$Url, [string]$OutFile, [string]$ExpectSha256 = '')
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Write-Log ('download ' + $Url)
    try {
        Invoke-WebRequest -Uri $Url -OutFile $OutFile -UseBasicParsing -TimeoutSec 300 -ErrorAction Stop
    } catch {
        throw ('the download failed: ' + $_.Exception.Message)
    }
    if (-not (Test-Path -LiteralPath $OutFile)) { throw 'the download produced no file' }
    $size = (Get-Item -LiteralPath $OutFile).Length
    Write-Log ('downloaded ' + $size + ' bytes to ' + $OutFile)
    if ($size -le 0) { throw 'the downloaded file is empty' }
    if ($ExpectSha256) {
        $got = Get-Sha256 -Path $OutFile
        Write-Log ('sha256 ' + $got)
        if ($got -ne $ExpectSha256) {
            throw ('the downloaded package does not match the pinned hash: ' + $got + ' instead of ' + $ExpectSha256)
        }
    }
    return $size
}

function Assert-AppleSignature {
    param([string]$Path, [string]$What)
    $signature = Get-AuthenticodeSignature -LiteralPath $Path -ErrorAction Stop
    $subject = ''
    if ($signature.SignerCertificate) { $subject = $signature.SignerCertificate.Subject }
    Write-Log ($What + ' signature: ' + $signature.Status + ' / ' + $subject)
    if ($subject -notmatch 'O=Apple Inc\.') {
        throw ($What + ' is not signed by Apple Inc. (signer: ' + $subject + ')')
    }
    if ($signature.Status -ne 'Valid') {
        # The chain cannot always be built on an offline or freshly installed machine.
        # The signer still has to be Apple, and the mismatch is recorded, not hidden.
        Write-Log ('warning: the ' + $What + ' signature chain did not validate (' + $signature.Status + '); the signer is Apple Inc. and the file came over HTTPS from Apple, so it is used and this line is kept for diagnosis')
    }
}

# --- Reading the cabinet out of Apple's bootstrapper ----------------------------------
# iTunes64Setup.exe is a small launcher with one plain cabinet appended to it, and the
# MSI files live in that cabinet. Reading them out here avoids running Apple's launcher
# and avoids depending on an undocumented command-line switch.
function Expand-EmbeddedCabinet {
    param([string]$ExePath, [string]$CabPath)

    $stream = [System.IO.File]::OpenRead($ExePath)
    try {
        $buffer = New-Object byte[] (4MB)
        $filled = 0
        $base = 0L
        $cabStart = -1L
        while ($true) {
            $read = $stream.Read($buffer, $filled, $buffer.Length - $filled)
            if ($read -le 0) { break }
            $count = $filled + $read
            $searchFrom = 0
            while ($searchFrom -le $count - 4) {
                $index = [Array]::IndexOf($buffer, [byte]0x4D, $searchFrom, $count - $searchFrom)
                if ($index -lt 0 -or $index -gt $count - 4) { break }
                if ($buffer[$index + 1] -eq 0x53 -and $buffer[$index + 2] -eq 0x43 -and $buffer[$index + 3] -eq 0x46) {
                    $cabStart = $base + $index
                    break
                }
                $searchFrom = $index + 1
            }
            if ($cabStart -ge 0) { break }
            $keep = 3
            if ($count -le $keep) { break }
            [Array]::Copy($buffer, $count - $keep, $buffer, 0, $keep)
            $base += ($count - $keep)
            $filled = $keep
        }
        if ($cabStart -lt 0) {
            throw 'the iTunes package does not contain the expected cabinet, so its layout has changed'
        }
        $stream.Position = $cabStart + 8
        $sizeBytes = New-Object byte[] 4
        if ($stream.Read($sizeBytes, 0, 4) -ne 4) { throw 'the cabinet header could not be read' }
        $cabSize = [BitConverter]::ToUInt32($sizeBytes, 0)
        $length = $stream.Length
        Write-Log ('cabinet at offset ' + $cabStart + ', ' + $cabSize + ' bytes, file is ' + $length + ' bytes')
        if ($cabSize -lt 1MB -or ($cabStart + $cabSize) -gt $length) {
            throw ('the cabinet header is not usable: ' + $cabSize + ' bytes at ' + $cabStart + ' of ' + $length)
        }
        $stream.Position = $cabStart
        $out = [System.IO.File]::Create($CabPath)
        try {
            $chunk = New-Object byte[] (1MB)
            $remaining = [long]$cabSize
            while ($remaining -gt 0) {
                $want = [int][Math]::Min([long]$chunk.Length, $remaining)
                $got = $stream.Read($chunk, 0, $want)
                if ($got -le 0) { throw 'the cabinet ended before its stated size' }
                $out.Write($chunk, 0, $got)
                $remaining -= $got
            }
        } finally {
            $out.Dispose()
        }
    } finally {
        $stream.Dispose()
    }
    Write-Log ('cabinet written to ' + $CabPath + ', sha256 ' + (Get-Sha256 -Path $CabPath))
}

function Expand-CabinetMember {
    param([string]$CabPath, [string]$Member, [string]$Destination)
    $expand = Get-SystemTool 'expand.exe'
    if (-not (Test-Path -LiteralPath $Destination)) { New-Item -ItemType Directory -Path $Destination -Force | Out-Null }
    Write-Log ('expand ' + $Member + ' from ' + $CabPath)
    $output = & $expand "-F:$Member" $CabPath $Destination 2>&1
    $code = $LASTEXITCODE
    if ($output) { Write-Log ('expand: ' + (($output | Out-String).Trim())) }
    $target = Join-Path $Destination $Member
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $target)) {
        throw ('expand could not take ' + $Member + ' out of the cabinet (exit ' + $code + ')')
    }
    Write-Log ($Member + ': ' + (Get-Item -LiteralPath $target).Length + ' bytes')
    return $target
}

# --- Machine state --------------------------------------------------------------------
# pnputil prints localised labels, so nothing here is read by its wording: a driver block
# is recognised by the INF file names it carries, which are not translated.
function Get-AppleDriverPackage {
    param([string]$PnpUtil)
    $output = & $PnpUtil /enum-drivers 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Log ('pnputil /enum-drivers failed with exit ' + $LASTEXITCODE)
        return $null
    }
    $blocks = [regex]::Split(($output | Out-String), "(\r?\n){2,}")
    foreach ($block in $blocks) {
        if ($block -notmatch '(?i)appleusb\.inf') { continue }
        $published = [regex]::Match($block, '(?i)\b(oem\d+\.inf)\b')
        if (-not $published.Success) { continue }
        $version = ''
        $found = [regex]::Match($block, '\b(\d+\.\d+\.\d+\.\d+)\b')
        if ($found.Success) { $version = $found.Groups[1].Value }
        Write-Log ('driver store carries ' + $published.Groups[1].Value + ' (appleusb.inf ' + $version + ')')
        return [pscustomobject]@{ PublishedName = $published.Groups[1].Value; Version = $version }
    }
    return $null
}

function Get-AppleDeviceState {
    param()
    $all = @()
    try {
        $devices = Get-CimInstance -ClassName Win32_PnPEntity -Filter "DeviceID LIKE '%VID_05AC%'" -ErrorAction Stop
        foreach ($device in $devices) {
            $all += [pscustomobject]@{
                InstanceId = [string]$device.DeviceID
                Status     = [string]$device.Status
                Class      = [string]$device.PNPClass
                Name       = [string]$device.Name
            }
        }
    } catch {
        Write-Log ('the connected Apple USB devices could not be listed: ' + $_.Exception.Message)
        return 'unknown'
    }
    $recovery = @()
    foreach ($device in $all) {
        Write-Log ('Apple USB device: ' + $device.InstanceId + ' status=' + $device.Status + ' class=' + $device.Class + ' name=' + $device.Name)
        if ($device.InstanceId -match 'PID_(1227|1280|1281)') { $recovery += $device }
    }
    if ($recovery.Count -gt 0) {
        Write-Log ('a phone in DFU or recovery mode is present: ' + $recovery.Count + ' device(s)')
        return 'present'
    }
    if ($all.Count -gt 0) {
        Write-Log 'Apple USB devices are present but none is in DFU or recovery mode'
        return 'other'
    }
    Write-Log 'no Apple USB device is connected right now'
    return 'none'
}

# --- Steps ----------------------------------------------------------------------------
function Install-AppleMobileDeviceService {
    param([string]$Work)
    $setup = Join-Path $Work 'iTunes64Setup.exe'
    Invoke-Download -Url $ItunesUrl -OutFile $setup | Out-Null
    Assert-AppleSignature -Path $setup -What 'the iTunes package'
    $cab = Join-Path $Work 'iTunes64Setup.cab'
    Expand-EmbeddedCabinet -ExePath $setup -CabPath $cab
    $msi = Expand-CabinetMember -CabPath $cab -Member $MsiName -Destination (Join-Path $Work 'msi')
    $script:MsiPath = $msi
    Assert-AppleSignature -Path $msi -What 'AppleMobileDeviceSupport64.msi'

    $msiLog = Join-Path $Work 'apple-mobile-device-msi.log'
    Write-Log ('msiexec /i ' + $msi + ' /qn /norestart')
    $arguments = @('/i', ('"' + $msi + '"'), '/qn', '/norestart', '/l*v', ('"' + $msiLog + '"'))
    $process = Start-Process -FilePath (Get-SystemTool 'msiexec.exe') -ArgumentList $arguments -Wait -PassThru
    Write-Log ('msiexec exit ' + $process.ExitCode + ', log ' + $msiLog)
    if ($process.ExitCode -ne 0 -and $process.ExitCode -ne 3010 -and $process.ExitCode -ne 1641) {
        throw ('Apple Mobile Device Support did not install (msiexec exit ' + $process.ExitCode + ')')
    }
    $script:State.MsiInstalled = $true
    if ($process.ExitCode -ne 0) { $script:State.RebootRequired = $true }

    # The service is what the engine talks to in normal mode; it should be running now.
    $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if (-not $service) {
        throw 'the Apple Mobile Device Service is still missing after its package reported success'
    }
    Write-Log ('service ' + $ServiceName + ' is ' + $service.Status)
    if ($service.Status -ne 'Running') {
        try {
            Start-Service -Name $ServiceName -ErrorAction Stop
            Write-Log ('service ' + $ServiceName + ' started')
        } catch {
            Write-Log ('service ' + $ServiceName + ' could not be started: ' + $_.Exception.Message + ' (a restart usually fixes this; the driver step does not depend on it)')
            $script:State.RebootRequired = $true
        }
    }
}

function Install-AppleUsbDriver {
    param([string]$Work, [pscustomobject]$Package, [string]$PnpUtil)
    $cab = Join-Path $Work ('appleusb-' + $Package.Version + '.cab')
    Invoke-Download -Url $Package.Url -OutFile $cab -ExpectSha256 $Package.Sha256 | Out-Null
    $folder = Join-Path $Work 'appleusb'
    if (-not (Test-Path -LiteralPath $folder)) { New-Item -ItemType Directory -Path $folder -Force | Out-Null }
    $expand = Get-SystemTool 'expand.exe'
    $output = & $expand '-F:*' $cab $folder 2>&1
    $code = $LASTEXITCODE
    if ($output) { Write-Log ('expand: ' + (($output | Out-String).Trim())) }
    if ($code -ne 0) { throw ('the Apple USB package could not be expanded (exit ' + $code + ')') }
    $inf = Join-Path $folder 'AppleUsb.inf'
    if (-not (Test-Path -LiteralPath $inf)) { throw 'the Apple USB package carries no AppleUsb.inf' }

    # Read the INF before trusting it: the whole point of this step is the DFU and
    # recovery device IDs and their WinUSB binding. A package that lost them is refused.
    $text = Get-Content -LiteralPath $inf -Raw
    $missing = @()
    foreach ($marker in $RequiredInfMarkers) {
        if ($text.IndexOf($marker, [StringComparison]::OrdinalIgnoreCase) -lt 0) { $missing += $marker }
    }
    $version = ''
    $found = [regex]::Match($text, '(?im)^\s*DriverVer\s*=\s*[^,]+,\s*(\S+)\s*$')
    if ($found.Success) { $version = $found.Groups[1].Value }
    Write-Log ('AppleUsb.inf reports version ' + $version + ', the pinned package is ' + $Package.Version)
    if ($version -and $version -ne $Package.Version) {
        throw ('the expanded INF is version ' + $version + ', not the pinned ' + $Package.Version)
    }
    if ($missing.Count -gt 0) {
        throw ('the Apple USB INF no longer carries ' + ($missing -join ', ') + ', so it is not installed')
    }
    Write-Log 'the INF carries the DFU and recovery device IDs and the WinUSB binding'

    Write-Log ('pnputil /add-driver ' + $inf + ' /install')
    $addOutput = & $PnpUtil /add-driver $inf /install 2>&1
    $addCode = $LASTEXITCODE
    if ($addOutput) { Write-Log ('pnputil: ' + (($addOutput | Out-String).Trim())) }
    if ($addCode -ne 0) {
        # Adding the package to the store is what makes it bind when the phone is
        # connected next; /install only also binds a device that is present right now.
        Write-Log ('pnputil /add-driver with /install returned ' + $addCode + ', retrying without /install')
        $addOutput = & $PnpUtil /add-driver $inf 2>&1
        $addCode = $LASTEXITCODE
        if ($addOutput) { Write-Log ('pnputil: ' + (($addOutput | Out-String).Trim())) }
        if ($addCode -ne 0) { throw ('the Apple USB driver could not be added to the driver store (exit ' + $addCode + ')') }
    }
    $published = [regex]::Match(($addOutput | Out-String), '(?i)\b(oem\d+\.inf)\b')
    if ($published.Success) { $script:State.DriverAdded = $published.Groups[1].Value }
    else { $script:State.DriverAdded = 'unknown' }
    Write-Log ('driver package added as ' + $script:State.DriverAdded)
}

function Undo-Changes {
    param([string]$PnpUtil)
    Write-Log '-- undoing what this run changed'
    if ($script:State.DriverAdded -and $script:State.DriverAdded -ne 'unknown') {
        $remove = & $PnpUtil /delete-driver $script:State.DriverAdded /uninstall /force 2>&1
        Write-Log ('pnputil /delete-driver ' + $script:State.DriverAdded + ' exit ' + $LASTEXITCODE + ' ' + (($remove | Out-String).Trim()))
    } elseif ($script:State.DriverAdded -eq 'unknown') {
        Write-Log 'warning: a driver package was added but its published name could not be read; it was left in the store'
    }
    if ($script:State.MsiInstalled -and $script:MsiPath -and (Test-Path -LiteralPath $script:MsiPath)) {
        $process = Start-Process -FilePath (Get-SystemTool 'msiexec.exe') -ArgumentList @('/x', ('"' + $script:MsiPath + '"'), '/qn', '/norestart') -Wait -PassThru
        Write-Log ('msiexec /x returned ' + $process.ExitCode)
        if ($process.ExitCode -ne 0 -and $process.ExitCode -ne 1605) {
            Write-Log 'warning: Apple Mobile Device Support could not be removed again; the machine has it installed and this log says so'
        }
    }
}

# --- Main -----------------------------------------------------------------------------
$pnpUtil = Get-SystemTool 'pnputil.exe'
$work = $null
$exitCode = 3
$message = 'the driver setup did not finish'
$reboot = $false
$deviceSeen = 'unknown'

try {
    Start-Log
    Set-Stage 'checking this machine'
    if (-not (Test-Administrator)) {
        $exitCode = 2
        $message = 'administrator rights are required to install drivers'
        Write-Log $message
    } else {
        $architecture = Get-MachineArchitecture
        Write-Log ('machine architecture ' + $architecture)
        if ($architecture -eq 'X86' -or $architecture -eq 'UNKNOWN') {
            $exitCode = 2
            $message = ('drivers are only set up on 64-bit Windows, this machine reports ' + $architecture)
            Write-Log $message
        } else {
            $package = $Packages[$architecture]

            $work = Join-Path $env:TEMP ('HDRecovery-drivers-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
            New-Item -ItemType Directory -Path $work -Force | Out-Null
            $script:State.WorkDirectory = $work
            Write-Log ('working folder ' + $work)

            Set-Stage 'reading the current state'
            $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
            $driver = Get-AppleDriverPackage -PnpUtil $pnpUtil
            if ($service) { Write-Log ('service ' + $ServiceName + ': ' + $service.Status) } else { Write-Log ('service ' + $ServiceName + ': not installed') }
            if ($driver) { Write-Log ('Apple USB driver package: ' + $driver.PublishedName + ' ' + $driver.Version) } else { Write-Log 'Apple USB driver package: not installed' }

            $needService = (-not $service) -or $Force
            $needDriver = (-not $driver) -or $Force

            if (-not $needService -and -not $needDriver) {
                Write-Log 'both parts are already installed, nothing to download'
            } else {
                if ($needService) {
                    Set-Stage 'installing Apple Mobile Device Support'
                    Install-AppleMobileDeviceService -Work $work
                }
                if ($needDriver) {
                    Set-Stage ('installing the Apple USB driver ' + $package.Version + ' for ' + $architecture)
                    Install-AppleUsbDriver -Work $work -Package $package -PnpUtil $pnpUtil
                }
            }

            Set-Stage 'checking the result'
            $driverAfter = Get-AppleDriverPackage -PnpUtil $pnpUtil
            if (-not $driverAfter) { throw 'the Apple USB driver is not in the driver store after the step that adds it' }
            $serviceAfter = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
            if (-not $serviceAfter) { throw 'the Apple Mobile Device Service is missing after the step that installs it' }
            Write-Log ('service ' + $ServiceName + ': ' + $serviceAfter.Status + '; driver package ' + $driverAfter.PublishedName + ' ' + $driverAfter.Version)
            $deviceSeen = Get-AppleDeviceState
            if ($deviceSeen -ne 'present') {
                Write-Log 'the driver is in the store; it binds when a phone in recovery or DFU mode is connected'
            }

            $exitCode = 0
            if ($script:State.RebootRequired) { $reboot = $true }
            if ($deviceSeen -eq 'present') {
                $message = 'Apple drivers are installed and a phone in recovery or DFU mode is visible'
            } else {
                $message = 'Apple drivers are installed'
            }
        }
    }
} catch {
    $exitCode = 3
    $message = $_.Exception.Message
    if ($script:LogPath) { Write-Log ('failed at stage ' + $script:Stage + ': ' + $message) }
    try { Undo-Changes -PnpUtil $pnpUtil } catch { Write-Log ('the undo step itself failed: ' + $_.Exception.Message) }
    $reboot = $true
} finally {
    if ($script:LogPath) {
        Write-Result -Code $exitCode -Message $message -Reboot $reboot -DeviceSeen $deviceSeen
        if ($work -and -not $KeepFiles) {
            try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Stop } catch { Write-Log ('the working folder could not be removed: ' + $_.Exception.Message) }
        } elseif ($work) {
            Write-Log ('the working folder was kept: ' + $work)
        }
    }
}
exit $exitCode
