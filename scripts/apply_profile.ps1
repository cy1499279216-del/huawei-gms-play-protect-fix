param(
    [string]$Serial = "",
    [string]$ProfilePath = (Join-Path $PSScriptRoot "..\profiles\pixel6-android12-ids.xml")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $ProfilePath)) {
    Write-Error "Profile file not found: $ProfilePath"
    exit 1
}

$adbArgs = @()
if ($Serial -ne "") {
    $adbArgs += @("-s", $Serial)
}

$pkg = "io.github.imkamaran.hidemydevice"
$xmlContent = [System.IO.File]::ReadAllText((Resolve-Path $ProfilePath).Path, [System.Text.Encoding]::UTF8)
$xmlB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($xmlContent))

Write-Host "[*] Pushing profile to $pkg..."
$script = @"
set -e
DIR="/data/user/0/$pkg"
if [ ! -d "`$DIR" ]; then
  echo "ERROR: $pkg is not installed. Please install HideMyDevice APK first." >&2
  exit 1
fi
UID=`$(stat -c %u "`$DIR")
GID=`$(stat -c %g "`$DIR")
CTX=`$(ls -Zd "`$DIR" | awk '{print `$1}')
mkdir -p "`$DIR/shared_prefs"
echo "$xmlB64" | base64 -d > "`$DIR/shared_prefs/ids.xml"
chown -R `$UID:`$GID "`$DIR/shared_prefs"
chmod 771 "`$DIR/shared_prefs"
chmod 660 "`$DIR/shared_prefs/ids.xml"
chcon -R "`$CTX" "`$DIR/shared_prefs"
ls -laZ "`$DIR/shared_prefs/ids.xml"
"@

$script = $script -replace "`r`n", "`n"
$script | & adb @adbArgs shell su
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to push profile via adb shell su."
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "[OK] Profile written to /data/user/0/$pkg/shared_prefs/ids.xml"
Write-Host "Next steps:"
Write-Host "  1. Open LSPosed -> Modules -> Hide My Device -> Enable it."
Write-Host "  2. Show system apps in scope and select ONLY:"
Write-Host "       - Google Play Services (com.google.android.gms)"
Write-Host "       - Google Play Store (com.android.vending)"
Write-Host "  3. Open Hide My Device once for 2 seconds (it auto-migrates ids.xml to LSPosed remote prefs)."
Write-Host "  4. Run: python scripts/verify_cache.py --refresh"
