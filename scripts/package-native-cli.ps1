param(
    [string]$Target = "x86_64-pc-windows-msvc",
    [switch]$SmokeTest
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Version = (Get-Content "VERSION" -Raw).Trim()
$Dist = Join-Path $Root "dist"
$Stage = Join-Path $Root ".build-aigametools\native-cli-windows-x86_64"
$Iss = Join-Path $Root "scripts\aigametools.iss"
$LicenseFile = Join-Path $Root "LICENSE"
New-Item -ItemType Directory -Force -Path $Dist | Out-Null
New-Item -ItemType Directory -Force -Path $Stage | Out-Null

rustup target add $Target | Out-Null
cargo build --release --manifest-path src/cli/Cargo.toml --target $Target

$Exe = Join-Path $Root "src/cli/target/$Target/release/aigametools.exe"
& $Exe version
& $Exe help | Out-Null

$RawExe = Join-Path $Stage "aigametools.exe"
Copy-Item $Exe $RawExe -Force

function Find-Iscc {
    $cmd = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { return $cmd.Source }

    $searchRoots = @()
    $pf86 = ${env:ProgramFiles(x86)}
    if ($pf86) { $searchRoots += $pf86 }
    if ($env:ProgramFiles) { $searchRoots += $env:ProgramFiles }
    if ($env:LOCALAPPDATA) { $searchRoots += (Join-Path $env:LOCALAPPDATA "Programs") }

    foreach ($root in $searchRoots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $dirs = Get-ChildItem -LiteralPath $root -Directory -Filter "Inno Setup *" -ErrorAction SilentlyContinue | Sort-Object Name -Descending
        foreach ($dir in $dirs) {
            $candidate = Join-Path $dir.FullName "ISCC.exe"
            if (Test-Path -LiteralPath $candidate) { return $candidate }
        }
    }
    return $null
}

function Resolve-Iscc {
    $iscc = Find-Iscc
    if ($iscc) { return $iscc }

    $choco = Get-Command "choco.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($choco) {
        Write-Host "Inno Setup not found; installing via Chocolatey..."
        & $choco.Source install innosetup --no-progress -y | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "failed to install Inno Setup via Chocolatey" }
        $iscc = Find-Iscc
        if ($iscc) { return $iscc }
    }

    throw "ISCC.exe not found; install Inno Setup 6 or newer before packaging"
}

function Test-UserPathContains {
    param([string]$Dir)
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $userPath) { return $false }
    $normalized = $Dir.TrimEnd('\')
    foreach ($entry in ($userPath -split ';')) {
        $trimmed = $entry.Trim()
        if ($trimmed -and ($trimmed.TrimEnd('\') -ieq $normalized)) {
            return $true
        }
    }
    return $false
}

$Name = "aigametools-$Version-windows-x86_64.exe"
$Output = Join-Path $Dist $Name
Remove-Item -Force -ErrorAction SilentlyContinue $Output, "$Output.sha256"

$Iscc = Resolve-Iscc
& $Iscc `
    "/DAppVersion=$Version" `
    "/DSourceExe=$RawExe" `
    "/DOutputDir=$Dist" `
    "/DLicenseFile=$LicenseFile" `
    "/Qp" `
    $Iss
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup compilation failed with exit code $LASTEXITCODE"
}
if (-not (Test-Path -LiteralPath $Output)) {
    throw "installer not found: $Output"
}

$Hash = (Get-FileHash $Output -Algorithm SHA256).Hash.ToLower()
Set-Content -Path "$Output.sha256" -Value "$Hash  $Name" -Encoding ascii

if ($SmokeTest) {
    Write-Host "==> smoke testing Windows installer"
    $install = Start-Process -FilePath $Output `
        -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-") `
        -PassThru -Wait
    if ($install.ExitCode -ne 0) {
        throw "installer failed with exit code $($install.ExitCode)"
    }

    $InstallDir = Join-Path $env:LOCALAPPDATA "Programs\AIGameTools"
    $InstalledExe = Join-Path $InstallDir "aigametools.exe"
    if (-not (Test-Path -LiteralPath $InstalledExe)) {
        throw "installed executable not found: $InstalledExe"
    }
    if (-not (Test-UserPathContains $InstallDir)) {
        throw "installer did not add $InstallDir to the user PATH"
    }

    $VersionOutput = (& $InstalledExe version | Out-String).Trim()
    $Reported = ($VersionOutput -split '\s+')[0]
    if ($Reported -ne $Version) {
        throw "installed CLI version mismatch: expected $Version, got $Reported"
    }
    & $InstalledExe help | Out-Null

    $Uninstaller = Join-Path $InstallDir "unins000.exe"
    if (-not (Test-Path -LiteralPath $Uninstaller)) {
        throw "uninstaller not found: $Uninstaller"
    }
    $uninstall = Start-Process -FilePath $Uninstaller `
        -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") `
        -PassThru -Wait
    if ($uninstall.ExitCode -ne 0) {
        throw "uninstaller failed with exit code $($uninstall.ExitCode)"
    }

    $removedFromPath = $false
    for ($i = 0; $i -lt 40; $i++) {
        if (-not (Test-UserPathContains $InstallDir)) {
            $removedFromPath = $true
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if (-not $removedFromPath) {
        throw "uninstaller did not remove $InstallDir from the user PATH"
    }
    Write-Host "installer smoke test OK"
}

Get-ChildItem $Dist | Format-Table Name, Length
