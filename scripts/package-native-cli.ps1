# package-native-cli.ps1 - build and package the Windows CLI executable.
param(
    [string]$Target = "x86_64-pc-windows-msvc"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Version = (Get-Content "VERSION" -Raw).Trim()
$Dist = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

rustup target add $Target | Out-Null
cargo build --release --manifest-path src/cli/Cargo.toml --target $Target

$Exe = Join-Path $Root "src/cli/target/$Target/release/aigametools.exe"
& $Exe version
& $Exe help | Out-Null

$Name = "aigametools-$Version-windows-x86_64.exe"
$Output = Join-Path $Dist $Name
Copy-Item $Exe $Output -Force

$Hash = (Get-FileHash $Output -Algorithm SHA256).Hash.ToLower()
Set-Content -Path "$Output.sha256" -Value "$Hash  $Name" -Encoding ascii

Get-ChildItem $Dist | Format-Table Name, Length
