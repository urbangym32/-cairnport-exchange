<#
Cairnport audit: Portwallet checks on Windows (free, built-in Windows tools only).

Run in PowerShell **as Administrator** (needed to read other processes' connections and the DNS log):

  powershell -ExecutionPolicy Bypass -File audit\windows\portwallet-checks.ps1 `
      -Installer C:\path\Portwallet_x.y.z_x64-setup.exe -SumsFile C:\path\SHA256SUMS-x86_64-pc-windows-msvc.txt `
      -Minutes 30

What it does:
  1. Installer: SHA-256 matches the workflow's SHA256SUMS file; Authenticode signature is valid.
  2. Starts watching. You then start Portwallet (Tor mode, the default) and use it normally for
     -Minutes minutes: open the wallet, refresh, get a quote, start/cancel a swap, send on testnet.
  3. Tor leak: every second, every TCP connection of Portwallet and its wallet-rpc must go to
     loopback only. Only tor.exe may talk to the internet.
  4. DNS leak: the Windows DNS client log must show no lookups made by Portwallet or wallet-rpc.
  5. Listening ports: Portwallet, wallet-rpc and its tor.exe listen on loopback only.
  6. When the time is up you quit Portwallet; 15 s later none of its processes may be running.
  7. Wallet data folders: no access for Everyone / Users / Authenticated Users.
Results go to audit-results-windows-<time>\SUMMARY.md beside where you run it.
#>
param(
  [string]$Installer = "",
  [string]$SumsFile = "",
  [int]$Minutes = 30,
  [string[]]$AppNames = @("portwallet", "veylorah-wallet-rpc*", "monero-wallet-rpc*")
)
$ErrorActionPreference = "Stop"
$out = Join-Path (Get-Location) ("audit-results-windows-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $out | Out-Null
$sum = Join-Path $out "SUMMARY.md"
$script:fails = 0
"# Portwallet Windows checks`n`nRun $(Get-Date -Format o) on $env:COMPUTERNAME ($([Environment]::OSVersion.VersionString)).`n`n| Check | Result | Detail |`n| --- | --- | --- |" | Set-Content $sum
function Row($check, $result, $detail) {
  "| $check | $result | $detail |" | Add-Content $sum
  Write-Host ("{0,-34} {1,-7} {2}" -f $check, $result, $detail)
  if ($result -eq "FAIL") { $script:fails++ }
}
function IsLoopback($a) { return ($a -like "127.*" -or $a -eq "::1" -or $a -eq "0.0.0.0" -or $a -eq "::") }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { Write-Host "Run this in an Administrator PowerShell." -ForegroundColor Red; exit 2 }

# 1. Installer hash and signature
if ($Installer) {
  $h = (Get-FileHash -Algorithm SHA256 $Installer).Hash.ToLower()
  if ($SumsFile) {
    $name = Split-Path $Installer -Leaf
    $line = Select-String -Path $SumsFile -Pattern ([regex]::Escape($name)) | Select-Object -First 1
    if ($line -and $line.Line.ToLower().Contains($h)) { Row "Installer SHA-256" "PASS" "$h matches $(Split-Path $SumsFile -Leaf)" }
    else { Row "Installer SHA-256" "FAIL" "$h not listed for $name in $(Split-Path $SumsFile -Leaf)" }
  } else { Row "Installer SHA-256" "REVIEW" "$h (no -SumsFile given to compare)" }
  $sig = Get-AuthenticodeSignature $Installer
  if ($sig.Status -eq "Valid") { Row "Installer code signature" "PASS" "signed by $($sig.SignerCertificate.Subject)" }
  else { Row "Installer code signature" "FAIL" "status $($sig.Status) (expected until the Windows signing certificate exists)" }
}

# Enable the DNS client log so lookups are recorded with the process that made them.
$dnsLog = "Microsoft-Windows-DNS-Client/Operational"
wevtutil sl $dnsLog /e:true | Out-Null
$start = Get-Date

Write-Host "`nNow start Portwallet (Tor mode) and use it normally for $Minutes minutes. Watching..." -ForegroundColor Cyan
$seen = @{}; $leaks = @(); $listenBad = @()
$end = (Get-Date).AddMinutes($Minutes)
while ((Get-Date) -lt $end) {
  $procs = Get-Process -Name $AppNames -ErrorAction SilentlyContinue
  foreach ($p in $procs) { $seen[$p.Id] = $p.ProcessName }
  # tor.exe started by Portwallet (its parent is a Portwallet process)
  $tors = Get-CimInstance Win32_Process -Filter "Name='tor.exe'" | Where-Object { $seen.ContainsKey([int]$_.ParentProcessId) }
  foreach ($t in $tors) { $seen[[int]$t.ProcessId] = "tor(portwallet)" }
  $appPids = @($procs | ForEach-Object { $_.Id })
  if ($appPids.Count -gt 0) {
    Get-NetTCPConnection -ErrorAction SilentlyContinue | Where-Object { $appPids -contains $_.OwningProcess } | ForEach-Object {
      if ($_.State -ne "Listen" -and -not (IsLoopback $_.RemoteAddress)) {
        $leaks += "$(Get-Date -Format o) $($seen[[int]$_.OwningProcess]) pid $($_.OwningProcess) -> $($_.RemoteAddress):$($_.RemotePort) $($_.State)"
      }
    }
  }
  $allPids = @($seen.Keys)
  Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $allPids -contains $_.OwningProcess } | ForEach-Object {
    if (-not ($_.LocalAddress -like "127.*" -or $_.LocalAddress -eq "::1")) { $listenBad += "$($seen[[int]$_.OwningProcess]) listens on $($_.LocalAddress):$($_.LocalPort)" }
  }
  Start-Sleep -Seconds 1
}
$leaks | Sort-Object -Unique | Set-Content (Join-Path $out "tcp-leaks.txt")
$seen.GetEnumerator() | ForEach-Object { "$($_.Key) $($_.Value)" } | Set-Content (Join-Path $out "processes-seen.txt")
if ($seen.Count -eq 0) { Row "Tor leak (TCP)" "FAIL" "Portwallet was never seen running; start it during the watch" }
elseif ($leaks.Count -eq 0) { Row "Tor leak (TCP)" "PASS" "0 non-loopback connections from Portwallet or wallet-rpc in $Minutes min" }
else { Row "Tor leak (TCP)" "FAIL" "$(($leaks | Sort-Object -Unique).Count) connections bypassed Tor, see tcp-leaks.txt" }
$listenBad = $listenBad | Sort-Object -Unique
if ($listenBad.Count -eq 0) { Row "Loopback-only listening" "PASS" "no Portwallet, wallet-rpc or Tor port on a network interface" }
else { $listenBad | Set-Content (Join-Path $out "listen-bad.txt"); Row "Loopback-only listening" "FAIL" "$($listenBad.Count) ports open beyond loopback, see listen-bad.txt" }

# 4. DNS leak from the DNS client log (event 3006 = query started, recorded with the calling process)
$events = Get-WinEvent -FilterHashtable @{ LogName = $dnsLog; Id = 3006; StartTime = $start } -ErrorAction SilentlyContinue
$appDns = @($events | Where-Object { $seen.ContainsKey([int]$_.ProcessId) -and $seen[[int]$_.ProcessId] -ne "tor(portwallet)" } |
  ForEach-Object { "$($_.TimeCreated.ToString('o')) $($seen[[int]$_.ProcessId]) $(([xml]$_.ToXml()).Event.EventData.Data | Where-Object Name -eq 'QueryName' | ForEach-Object '#text')" })
$appDns | Set-Content (Join-Path $out "dns-leaks.txt")
if ($appDns.Count -eq 0) { Row "DNS leak" "PASS" "no DNS lookups by Portwallet or wallet-rpc" }
else { Row "DNS leak" "FAIL" "$($appDns.Count) DNS lookups outside Tor, see dns-leaks.txt" }

# 6. Leftover processes after quit
Write-Host "`nTime is up. Quit Portwallet now (File/close window), then press Enter." -ForegroundColor Cyan
[void](Read-Host)
Start-Sleep -Seconds 15
$left = @($seen.Keys | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
if ($left.Count -eq 0) { Row "No processes left after quit" "PASS" "$($seen.Count) Portwallet processes all exited" }
else { Row "No processes left after quit" "FAIL" ("still running: " + (($left | ForEach-Object { "$($seen[$_]) pid $_" }) -join ", ")) }

# 7. Wallet data folder permissions
$dirs = @(Get-ChildItem $env:APPDATA -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "com.cairnport.portwallet*" -or $_.Name -like "cairnport-vey-swap*" })
if ($dirs.Count -eq 0) { Row "Data folder permissions" "REVIEW" "no Portwallet data folder found under $env:APPDATA" }
foreach ($d in $dirs) {
  $bad = (Get-Acl $d.FullName).Access | Where-Object { $_.IdentityReference -match "Everyone|BUILTIN\\Users|Authenticated Users" }
  if (-not $bad) { Row "Data folder permissions" "PASS" "$($d.Name): only owner, SYSTEM, Administrators" }
  else { Row "Data folder permissions" "FAIL" "$($d.Name): readable by $((($bad | ForEach-Object IdentityReference) | Sort-Object -Unique) -join ', ')" }
}

"`n**Overall: $(if ($script:fails -eq 0) { 'no FAIL' } else { "$($script:fails) FAIL" }).**" | Add-Content $sum
Write-Host "`nSummary: $sum"
exit [int]($script:fails -gt 0)
