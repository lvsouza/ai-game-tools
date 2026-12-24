# package-native-cli.ps1 - build and package the Windows CLI archive.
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

$Stage = Join-Path $Root ".build-aigametools/native-cli-$Target"
if (Test-Path $Stage) {
    Remove-Item -Recurse -Force $Stage
}
New-Item -ItemType Directory -Force -Path $Stage | Out-Null
Copy-Item $Exe (Join-Path $Stage "aigametools.exe")
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $Stage "LICENSE")

$Name = "aigametools-$Version-$Target"
$Archive = Join-Path $Dist "$Name.zip"
Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Archive -Force

$Hash = (Get-FileHash $Archive -Algorithm SHA256).Hash.ToLower()
Set-Content -Path "$Archive.sha256" -Value "$Hash  $Name.zip" -Encoding ascii

Get-ChildItem $Dist | Format-Table Name, Length
