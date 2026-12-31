& {
$ip = '@IP@'
$k = "$HOME/.ssh/cpseller"
$b = "$HOME/cairnport-backup"   # not Documents: OneDrive often copies that to the cloud
New-Item -ItemType Directory -Force $b | Out-Null
$o = '-i', $k, '-o', 'IdentitiesOnly=yes', '-o', 'ServerAliveInterval=30'
Write-Host 'Type the server password if it asks (nothing shows while you type).'
ssh -t @o "administrator@$ip" 'sudo cairnport-seller start-selling @SELL@'
if ($LASTEXITCODE -ne 0) { Write-Host 'NOT FINISHED: copy the last 20 lines to me.'; return }
Write-Host 'Copying the backup to this PC...'
$f = Join-Path $b ('cairnport-seller-backup-' + (Get-Date -Format 'yyyyMMdd-HHmm') + '.tar')
scp -q @o "administrator@${ip}:cairnport-seller-backup.tar" $f
$r = [string](ssh @o "administrator@$ip" 'sha256sum cairnport-seller-backup.tar')
if ((Test-Path $f) -and $r.StartsWith((Get-FileHash $f).Hash.ToLower())) {
  ssh @o "administrator@$ip" 'shred -u cairnport-seller-backup.tar'
  Write-Host "Backup is in $f. It holds the wallet words: never send it to anyone."
  Write-Host 'ALL DONE. Copy the last 25 lines to me.'
} else { Write-Host 'NOT FINISHED: the backup did not arrive whole. Copy the last 20 lines to me.' }
}
