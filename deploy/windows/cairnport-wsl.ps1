# Cairnport Exchange on Windows, through WSL 2 (Windows Subsystem for Linux).
#
# Until the native Windows installer ships, this runs the signed Linux release of the Cairnport desktop app on
# Windows: it makes a separate WSL distribution called "Cairnport" (Ubuntu 24.04, checked against Ubuntu's SHA256SUMS),
# installs Java 21 and minisign in it, downloads the release, checks SHA256SUMS.txt against the Cairnport release
# key and every file against SHA256SUMS.txt, and puts a "Cairnport" shortcut on the desktop and in the Start menu.
# The app window opens on the Windows desktop through WSLg (Windows 11, or Windows 10 with the Store version of WSL).
#
# Run in PowerShell (a normal window, not as administrator):
#   irm https://raw.githubusercontent.com/urbangym32/-cairnport-exchange/main/deploy/windows/cairnport-wsl.ps1 | iex
# Running it again updates the app to the release named in $Tag and keeps the app's data (wallets, trades).
# It never touches other WSL distributions.

# Native commands are checked through $LASTEXITCODE (Windows PowerShell 5.1 turns their stderr into errors under 'Stop').
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$env:WSL_UTF8 = '1'

$Distro   = 'Cairnport'
$Tag      = if ($env:CAIRNPORT_TAG) { $env:CAIRNPORT_TAG } else { 'haveno-v1.0.0-mainnet' }
$Repo     = 'urbangym32/-cairnport-exchange'
$PubKey   = 'RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by'
$Home_    = Join-Path $env:LOCALAPPDATA 'Cairnport'
$WslDir   = Join-Path $Home_ 'wsl'
$RootfsUrl  = 'https://cloud-images.ubuntu.com/wsl/releases/24.04/current/ubuntu-noble-wsl-amd64-wsl.rootfs.tar.gz'
$RootfsSums = 'https://cloud-images.ubuntu.com/wsl/releases/24.04/current/SHA256SUMS'
$Ref        = if ($env:CAIRNPORT_REF) { $env:CAIRNPORT_REF } else { 'main' }
$IconUrl    = "https://raw.githubusercontent.com/$Repo/$Ref/deploy/windows/Cairnport.ico"

function Say($m) { Write-Host "[Cairnport] $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "[Cairnport] $m" -ForegroundColor Red; throw $m }
function Get-Distros { (& wsl.exe --list --quiet 2>$null) -replace "`0", '' | ForEach-Object { $_.Trim() } | Where-Object { $_ } }

if (-not [Environment]::Is64BitOperatingSystem) { Fail 'Cairnport needs 64-bit Windows.' }
New-Item -ItemType Directory -Force -Path $Home_ -ErrorAction Stop | Out-Null

# 1. WSL itself
& wsl.exe --status *> $null
if ($LASTEXITCODE -ne 0) {
    Say 'WSL is not installed yet. Open PowerShell as administrator, run:  wsl --install --no-distribution'
    Say 'then restart the PC and run this script again.'
    return
}
& wsl.exe --set-default-version 2 *> $null

# 2. The Cairnport distribution (its own, so nothing else in WSL is changed)
if ((Get-Distros) -notcontains $Distro) {
    $tgz = Join-Path $Home_ 'ubuntu-24.04-wsl.rootfs.tar.gz'
    Say 'Downloading Ubuntu 24.04 for WSL (about 350 MB)...'
    & curl.exe -fL --retry 3 -o $tgz $RootfsUrl
    if ($LASTEXITCODE -ne 0) { Fail 'Ubuntu download failed.' }
    $sums = (& curl.exe -fsSL $RootfsSums) -split "`n"
    $want = ($sums | Where-Object { $_ -match 'ubuntu-noble-wsl-amd64-wsl\.rootfs\.tar\.gz$' } | ForEach-Object { ($_ -split '\s+')[0] }) | Select-Object -First 1
    $have = (Get-FileHash -Algorithm SHA256 $tgz).Hash.ToLower()
    if (-not $want -or $have -ne $want.ToLower()) { Remove-Item $tgz -Force; Fail "Ubuntu image checksum mismatch ($have)." }
    Say 'Ubuntu image checksum OK. Creating the Cairnport WSL distribution...'
    New-Item -ItemType Directory -Force -Path $WslDir | Out-Null
    & wsl.exe --import $Distro $WslDir $tgz --version 2
    if ($LASTEXITCODE -ne 0) { Fail 'wsl --import failed.' }
    Remove-Item $tgz -Force
}

# 3. Inside the distribution: user, packages, signed release, launcher
$setup = @'
set -euo pipefail
TAG="$1"; REPO="$2"; PUB="$3"
export DEBIAN_FRONTEND=noninteractive
id cairnport >/dev/null 2>&1 || useradd -m -s /bin/bash cairnport
printf '[user]\ndefault=cairnport\n[boot]\nsystemd=false\n[interop]\nappendWindowsPath=false\n' > /etc/wsl.conf
echo "[Cairnport] Installing Java 21 and libraries (first run takes a few minutes)..."
apt-get update -q >/dev/null
apt-get install -y -q --no-install-recommends ca-certificates curl minisign openjdk-21-jre \
  libgtk-3-0t64 libgl1 libegl1 libxtst6 libxxf86vm1 libasound2t64 fonts-dejavu-core xdg-utils >/dev/null
mkdir -p /opt/cairnport/releases
dir=/opt/cairnport/releases/$TAG
if [ ! -s "$dir/OK" ]; then
  rm -rf "$dir.part"; mkdir -p "$dir.part"; cd "$dir.part"
  base="https://github.com/$REPO/releases/download/$TAG"
  echo "[Cairnport] Downloading release $TAG (about 200 MB)..."
  for f in SHA256SUMS.txt SHA256SUMS.txt.minisig desktop.jar VEY-NETWORK; do curl -fsSL --retry 3 -o "$f" "$base/$f"; done
  minisign -Vm SHA256SUMS.txt -P "$PUB" -q || { echo "[Cairnport] SIGNATURE CHECK FAILED - not installing" >&2; exit 1; }
  grep -E ' (desktop\.jar|VEY-NETWORK)$' SHA256SUMS.txt | sha256sum -c --strict - || { echo "[Cairnport] CHECKSUM FAILED - not installing" >&2; exit 1; }
  echo "[Cairnport] Signature and checksums OK."
  cd /; rm -rf "$dir"; mv "$dir.part" "$dir"; date -u > "$dir/OK"
fi
net=$(tr -d '[:space:]' < "$dir/VEY-NETWORK")
case $net in mainnet) NETARG=VEY_MAINNET;; testnet) NETARG=VEY_TESTNET;; *) echo "unknown network $net" >&2; exit 1;; esac
ln -sfn "$dir" /opt/cairnport/current
cat > /usr/local/bin/cairnport <<EOF
#!/bin/sh
# Cairnport desktop app ($TAG, VEY $net)
mem=\$(awk '/MemTotal/ {print int(\$2/1024/2)}' /proc/meminfo); [ "\$mem" -gt 4096 ] && mem=4096
exec java -Xmx\${mem}m -XX:+UseG1GC -XX:+ExitOnOutOfMemoryError -XX:-OmitStackTraceInFastThrow -XX:-UseBASE64Intrinsics \\
  -XX:+DisableAttachMechanism -Xss1280k -Dfile.encoding=UTF-8 -Dstdout.encoding=UTF-8 -Dstderr.encoding=UTF-8 \\
  --add-opens=java.base/java.lang.reflect=ALL-UNNAMED --add-opens=java.base/java.lang=ALL-UNNAMED \\
  --add-opens=java.base/java.util=ALL-UNNAMED --add-opens=java.base/java.nio=ALL-UNNAMED --add-opens=java.base/sun.nio.ch=ALL-UNNAMED \\
  -jar /opt/cairnport/current/desktop.jar --baseCurrencyNetwork=$NETARG "\$@"
EOF
chmod 755 /usr/local/bin/cairnport
echo "[Cairnport] Installed $TAG ($NETARG)."
'@
$tmp = Join-Path $Home_ 'setup.sh'
[IO.File]::WriteAllText($tmp, ($setup -replace "`r", ''), (New-Object Text.UTF8Encoding($false)))
$tmpLinux = (& wsl.exe -d $Distro -u root -- wslpath -a ($tmp -replace '\\', '/')).Trim()
& wsl.exe -d $Distro -u root -- bash $tmpLinux $Tag $Repo $PubKey
if ($LASTEXITCODE -ne 0) { Fail 'Setup inside WSL failed (see the messages above).' }
Remove-Item $tmp -Force
& wsl.exe --terminate $Distro *> $null   # picks up /etc/wsl.conf

# 4. Shortcuts
$ico = Join-Path $Home_ 'Cairnport.ico'
& curl.exe -fsSL -o $ico $IconUrl 2>$null
$shell = New-Object -ComObject WScript.Shell
$targets = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($d in $targets) {
    $lnk = $shell.CreateShortcut((Join-Path $d 'Cairnport.lnk'))
    $lnk.TargetPath = Join-Path $env:WINDIR 'System32\wsl.exe'
    $lnk.Arguments = "-d $Distro -u cairnport -- /usr/local/bin/cairnport"
    $lnk.WindowStyle = 7
    $lnk.Description = 'Cairnport Exchange'
    if (Test-Path $ico) { $lnk.IconLocation = $ico }
    $lnk.Save()
}
Say 'Done. Start Cairnport from the desktop shortcut or the Start menu (first start takes a minute or two).'
