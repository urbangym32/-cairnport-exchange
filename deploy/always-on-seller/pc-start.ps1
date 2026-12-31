& {
$ip = '@IP@'
$k = "$HOME/.ssh/cpseller"
$e = if ($PSVersionTable.PSVersion.Major -lt 7) { '""' } else { '' }
New-Item -ItemType Directory -Force "$HOME/.ssh" | Out-Null
if (-not (Test-Path $k)) { ssh-keygen -q -t ed25519 -C cpseller -N $e -f $k }
if (-not (Test-Path "$k.pub")) { Write-Host 'STOPPED: the key was not made. Nothing was changed.'; return }
$b = "$HOME/cairnport-backup"   # not Documents: OneDrive often copies that to the cloud
New-Item -ItemType Directory -Force $b | Out-Null
Copy-Item $k, "$k.pub" $b
$pub = (Get-Content "$k.pub" -Raw).Trim()
Write-Host 'STEP 1 of 2: type the server password if it asks (nothing shows while you type).'
ssh -t -i $k -o StrictHostKeyChecking=accept-new "administrator@$ip" "umask 077; mkdir -p ~/.ssh; touch ~/.ssh/authorized_keys; grep -qF '$pub' ~/.ssh/authorized_keys || echo '$pub' >> ~/.ssh/authorized_keys; echo key installed"
if ($LASTEXITCODE -ne 0) { Write-Host 'STOPPED: could not log in. Nothing was changed on the server.'; return }
Write-Host 'STEP 2 of 2: setting up (10 to 20 minutes). Type the server password once more if it asks.'
$c = '@COMMIT@'; $h = '@HASH@'
ssh -t -i $k -o IdentitiesOnly=yes -o ServerAliveInterval=30 "administrator@$ip" "set -e; sudo rm -rf ~/cpkit; mkdir ~/cpkit; cd ~/cpkit; curl -fsSL --retry 4 -o k.tgz https://codeload.github.com/urbangym32/-cairnport-exchange/tar.gz/$c; gunzip k.tgz; echo '$h  k.tar' | sha256sum -c; tar xf k.tar --strip-components=1; sudo bash deploy/always-on-seller/cairnport-seller-box.sh nodes"
if ($LASTEXITCODE -ne 0) { Write-Host 'NOT FINISHED: copy everything above to me. You can still log in with your password.' } else { Write-Host 'ALL DONE. Copy the last 15 lines to me.' }
}
