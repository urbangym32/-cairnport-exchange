# Portwallet mainnet release: owner runbook

One command per step. Each step says where to run it:

- **[Ubuntu on the owner's PC]**: Ubuntu (WSL) on the owner's Windows PC, in the repository clone
  (`cd ~/cairnport-exchange` first; clone it there once if it is not).
- **[PowerShell on the owner's PC]**: Windows PowerShell on the same PC.
- **[Terminal on the Mac]**: the test Mac.
- **[On the Electrum server]**, **[On the seller server]**, **[On the website server]**: an SSH session on
  that server.

Replace everything in `<angle brackets>`. Never paste a private key, seed or password into a chat,
an issue or a commit. Background: [PORTWALLET.md](PORTWALLET.md), [INSTALLERS.md](INSTALLERS.md),
[../RELEASE-SIGNING.md](../RELEASE-SIGNING.md), [../../deploy/electrum/README.md](../../deploy/electrum/README.md),
[../../deploy/swap-seller/README.md](../../deploy/swap-seller/README.md).

## Where things stand (26 Dec 2026)

Check at any time:

**[Ubuntu on the owner's PC]**

    python3 -I scripts/portwallet-release-check.py

| Item | State |
|---|---|
| Release `portwallet-v5.1.0` | Tagged 25 Dec 2026, built by the workflow (all jobs green), on the GitHub release page with `SHA256SUMS.txt.minisig`, `RELEASE-INPUTS.txt` and the seller kit. Its `RELEASE-INPUTS.txt` equals the files in `swap/portwallet/release-inputs/` today. |
| `btc-checkpoints.txt` | Height 981345 (block time 23 Dec 2026). Good for a new release build until **17 Mar 2027**; take a new one for any release after that (step B). |
| `release-notice.txt` | Key and URL set (`/portwallet/notice.txt` on the website onion). The signed notice itself must be on the website and renewed every 30 days (step A). |
| `verified-sellers.txt`, `rendezvous.txt` | One seller and one rendezvous point (seller kit). |
| `electrum-mainnet.txt` | Empty. **Optional** since 24 Dec 2026: the app uses independent public servers over Tor and the checkpoint guards the chain. Own servers improve privacy and independence (step D). |
| Trust-anchor manifest | Signed by `dave@cairnport` (step E after any change). |
| Code signing (Windows certificate, Apple Developer ID) | Not set up: Windows SmartScreen and macOS Gatekeeper warn (INSTALLERS.md, "Signing"). |
| First run on real Windows and Mac | Not recorded (step F). |
| First mainnet swap | Not recorded (step G). The website shows swaps as "opening soon" until then. |
| Website download page for 5.1.0 | On branch `website-windows`, not merged yet (step I). |

Order for what is left: A (notice live) → F (real machines) → G (small swap) → I (website).
B, C, D, E and H are needed again only for the next release or when a server or seller changes.

---

## A. Release notice: key, first notice, 30-day renewal

The app fetches `<url>` and `<url>.sig` from `release-notice.txt` through Tor and shows the notice
only if the signature matches the key compiled into the app. Keep the private key on an encrypted
USB stick (or an offline laptop), never on a server or in the repository. Below the stick is drive
`D:`, which is `/mnt/d` in Ubuntu.

### A1. Make the key (only if there is none yet)

The 5.1.0 key already exists (the `key` line in `release-notice.txt`). A new key means a new
release, because the key is compiled into the app. Skip to A2 unless the key is lost.

**[Ubuntu on the owner's PC]** (network off while the key is made)

    scripts/release-notice.sh keygen /mnt/d/portwallet-notice-key.pem

It prints `key <64 hex>`. Put that line and the notice address into
`swap/portwallet/release-inputs/release-notice.txt`:

    key <the printed hex>
    url http://<website onion>/portwallet/notice.txt

Then follow step E (manifest) and make a release (step H).

### A2. Sign a notice

**[Ubuntu on the owner's PC]**

    mkdir -p ~/notice && cd ~/notice

**[Ubuntu on the owner's PC]**

    ~/cairnport-exchange/scripts/release-notice.sh sign /mnt/d/portwallet-notice-key.pem 5.1.0 http://<website onion>/download.html "Portwallet 5.1.0 is the current release."

It writes `notice.json` and `notice.json.sig` (valid 60 days; the sequence number is the time, so
each new notice is higher). Check it against the key in the repository:

**[Ubuntu on the owner's PC]**

    ~/cairnport-exchange/scripts/release-notice.sh verify "$(awk '$1=="key"{print $2}' ~/cairnport-exchange/swap/portwallet/release-inputs/release-notice.txt)" notice.json notice.json.sig

It must print `Signature Verified Successfully`. Unplug the stick.

### A3. Publish it on the website

The URL ends in `notice.txt`, so the files take that name in the site's `portwallet/` folder:

**[Ubuntu on the owner's PC]**

    mkdir -p ~/cairnport-exchange/website/site/portwallet

**[Ubuntu on the owner's PC]**

    cp notice.json ~/cairnport-exchange/website/site/portwallet/notice.txt

**[Ubuntu on the owner's PC]**

    cp notice.json.sig ~/cairnport-exchange/website/site/portwallet/notice.txt.sig

Then publish the site as in step I (I4 to I6). Check in Tor Browser that
`http://<website onion>/portwallet/notice.txt` shows the JSON, and in Portwallet that
Settings shows the notice.

### A4. Renew every 30 days

Repeat A2 and A3 at least every 30 days (set a calendar reminder). After 30 days without a fresh
notice the app shows "could not check for a current notice". For a new release, sign with the new
version number and its page on the day the release is published.

---

## B. Bitcoin checkpoint (before the next release)

Needed for every release build; the current one is good until 17 Mar 2027.

**[Ubuntu on the owner's PC]** (current tip height)

    curl -s https://mempool.space/api/blocks/tip/height

Take a height about 1,000 below that number.

**[Ubuntu on the owner's PC]**

    python3 -I scripts/release-inputs.py fetch <height>

It asks mempool.space and blockstream.info, refuses if they differ, checks the header and prints
one line `<height> <hash> <header>`. Check the hash in a third place you control. On an Electrum
server from step D:

**[On the Electrum server]**

    cd ~/electrum && sudo docker compose exec -u bitcoin bitcoind bitcoin-cli -rpccookiefile=/home/bitcoin/cookie/.cookie getblockhash <height>

It must print the same hash. Replace the last line of
`swap/portwallet/release-inputs/btc-checkpoints.txt` with the printed line (keep the comments), then:

**[Ubuntu on the owner's PC]**

    python3 -I scripts/release-inputs.py check --release

**[Ubuntu on the owner's PC]**

    python3 -I scripts/release-inputs.py crosscheck

Then step E (the file is a trust anchor).

---

## C. Verified swap seller

The 5.1.0 seller and rendezvous point already run (seller kit). Use this for a replacement or a
second seller. Run it on an existing server that has a VEY mainnet node and does **not** host an
Electrum server. The kit installs only its own user, Tor instance and folders.

### C1. Get and check the seller kit

**[On the seller server]**

    mkdir -p ~/seller && cd ~/seller

Download `cairnport-swap-seller-linux-x86_64.tar.gz`, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig`
from the release (GitHub release page, or the website's downloads folder) into `~/seller`, then:

**[On the seller server]**

    sudo apt-get install -y minisign

**[On the seller server]**

    minisign -Vm SHA256SUMS.txt -P RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by

**[On the seller server]**

    sha256sum -c --ignore-missing SHA256SUMS.txt

**[On the seller server]**

    tar xzf cairnport-swap-seller-linux-x86_64.tar.gz && cd cairnport-swap-seller

### C2. Install and back up

**[On the seller server]** (fixed price in BTC per VEY; you choose it)

    sudo ./cairnport-seller.sh install --btc <BTC per VEY>

It waits up to 10 minutes for the seller's peer id, then prints the lines for
`verified-sellers.txt` and `rendezvous.txt`.

**[On the seller server]**

    sudo ./cairnport-seller.sh backup

Copy the file it names to the offline stick (from the PC: `scp <user>@<seller server>:<file> /mnt/d/`),
then shred it on the server as the script says.

**[On the seller server]** (the lines again, any time)

    sudo ./cairnport-seller.sh ids

### C3. Put it into the release inputs

Add the printed peer id as a new line of `swap/portwallet/release-inputs/verified-sellers.txt`. If
this server also runs a new rendezvous point, add its line to `rendezvous.txt`. Then:

**[Ubuntu on the owner's PC]**

    python3 -I scripts/release-inputs.py check --release

and step E. The app picks up new ids only in a new release (step H).

### C4. A seller on another server than the rendezvous point

The kit lets its own seller register (`--verified-seller` in `/etc/cairnport/seller/rendezvous.env`).
A seller on a different server must be added on the rendezvous server by hand:

**[On the seller server]** (the one running the rendezvous point)

    sudo nano /etc/cairnport/seller/rendezvous.env

Make the one line name every verified seller:

    VERIFIED_SELLER_ARGS=--verified-seller <peer id 1> --verified-seller <peer id 2>

**[On the seller server]**

    sudo systemctl restart cairnport-rendezvous

Note: `install` and `rekey` on that server rewrite this file with its own seller only; add the
others again after either.

### C5. Fund the seller

**[On the seller server]**

    sudo ./cairnport-seller.sh address

Send only the VEY you are willing to sell to that address. Check with
`sudo ./cairnport-seller.sh balance` and `sudo ./cairnport-seller.sh status`.

---

## D. Cairnport's own Electrum servers (optional)

Cheapest useful setup: two budget VPS (1 TB SSD, 8 GB RAM, 4 cores, unmetered traffic) at two
different hosting companies, outside the UK, not on a seller or exchange machine. Start with one
server that has both an onion and a TLS entry, and add the second later. First sync takes 1 to 3
days plus about 12 hours of indexing. Repeat D1 to D5 per server (`electrum1`, `electrum2`).

### D1. Server software

**[On the Electrum server]**

    sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 age certbot

**[Ubuntu on the owner's PC]** (copy the kit; the repository is private)

    scp -r deploy/electrum <user>@<server ip>:electrum

**[On the Electrum server]**

    cd ~/electrum && sudo docker compose build

**[On the Electrum server]**

    sudo docker compose up -d

**[On the Electrum server]** (wait for `progress=1.000000`; Ctrl+C to leave the log)

    sudo docker compose logs -f bitcoind

**[On the Electrum server]** (wait for `finished full compaction`)

    sudo docker compose logs -f electrs

**[On the Electrum server]** (the onion address)

    sudo docker compose exec tor cat /var/lib/tor/electrum/hostname

### D2. Onion key backup, encrypted with age

Make the backup key once, offline:

**[Ubuntu on the owner's PC]**

    age-keygen -o /mnt/d/electrum-backup.agekey

It prints `Public key: age1...`. Then:

**[On the Electrum server]**

    cd ~/electrum && sudo docker compose exec -T tor tar -C /var/lib/tor -cf - electrum | age -r <age1... public key> > electrum1-onion.tar.age

**[Ubuntu on the owner's PC]**

    scp <user>@<server ip>:electrum/electrum1-onion.tar.age /mnt/d/

**[Ubuntu on the owner's PC]** (must list `electrum/hostname` and the key files)

    age -d -i /mnt/d/electrum-backup.agekey /mnt/d/electrum1-onion.tar.age | tar -tf -

**[On the Electrum server]**

    rm ~/electrum/electrum1-onion.tar.age

### D3. TLS port

Point a DNS name (for example `electrum1.<your domain>`) at the server first. Port 80 must be free.

**[On the Electrum server]**

    sudo certbot certonly --standalone -d <electrum1.your domain>

**[On the Electrum server]**

    mkdir -p ~/electrum/tls && sudo install -m 0644 /etc/letsencrypt/live/<electrum1.your domain>/fullchain.pem ~/electrum/tls/fullchain.pem

**[On the Electrum server]**

    sudo install -m 0400 -o 101 -g 101 /etc/letsencrypt/live/<electrum1.your domain>/privkey.pem ~/electrum/tls/privkey.pem

**[On the Electrum server]**

    cd ~/electrum && sudo docker compose --profile tls up -d

Add the renewal hook from `deploy/electrum/README.md` ("Optional TLS port", step 3) as
`/etc/letsencrypt/renewal-hooks/deploy/electrum-tls.sh` (with `D=` set to the full path of
`~/electrum`), then:

**[On the Electrum server]**

    sudo chmod 0700 /etc/letsencrypt/renewal-hooks/deploy/electrum-tls.sh

**[On the Electrum server]**

    sudo certbot renew --dry-run --run-deploy-hooks

If the server has a firewall, open only TCP 50002 (and 22 for SSH):

**[On the Electrum server]**

    sudo ufw allow 22/tcp && sudo ufw allow 50002/tcp && sudo ufw enable

### D4. Fill `electrum-mainnet.txt`

Take each onion address from the backup (D2), not from a copy sent in chat:

**[Ubuntu on the owner's PC]**

    age -d -i /mnt/d/electrum-backup.agekey /mnt/d/electrum1-onion.tar.age | tar -xOf - electrum/hostname

Add one line per server entry to `swap/portwallet/release-inputs/electrum-mainnet.txt`:

    tcp://<onion of electrum1>.onion:50001
    ssl://<electrum1.your domain>:50002

(and the same two for `electrum2` once it runs). Then:

**[Ubuntu on the owner's PC]**

    python3 -I scripts/release-inputs.py check --release

and step E. On the seller server, set `CAIRNPORT_OPERATOR_ELECTRUM` as in the Electrum README so
the seller counts these servers as one operator.

### D5. Keep it running

Rebuild Tor at least weekly and within a day of every Tor security release:

**[On the Electrum server]**

    cd ~/electrum && sudo docker compose build --pull --no-cache tor && sudo docker compose up -d tor

---

## E. Sign the trust-anchor manifest

After any change to a release-input file or another trust anchor, with the key listed in
`security/allowed_signers` (`dave@cairnport`):

**[Ubuntu on the owner's PC]** (lists the anchors that changed; they must be exactly yours)

    python3 -I scripts/check-trust-anchors.py

**[Ubuntu on the owner's PC]**

    python3 -I scripts/check-trust-anchors.py --update

**[Ubuntu on the owner's PC]**

    ssh-keygen -Y sign -f ~/.ssh/cairnport_signing -n cairnport-trust-anchors security/trust-anchors.manifest

(This writes `security/trust-anchors.manifest.sig`; say yes to replace the old one.)

**[Ubuntu on the owner's PC]**

    python3 -I scripts/check-trust-anchors.py --require-signature

**[Ubuntu on the owner's PC]**

    python3 -I scripts/portwallet-release-check.py

Commit the input files, the manifest and the signature together in a signed commit, open a pull
request, and merge it after review.

---

## F. First run on real Windows and Mac machines

Use the files of the release (GitHub release page or the website). On each machine, check the
download first.

### F1. Windows

**[PowerShell on the owner's PC]**

    cd $HOME\Downloads

Download `Portwallet_5.1.0_x64-setup.exe`, `SHA256SUMS.txt` and `SHA256SUMS.txt.minisig` there,
and `minisign.exe` (minisign's own release page) into the same folder.

**[PowerShell on the owner's PC]**

    .\minisign.exe -Vm SHA256SUMS.txt -P RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by

**[PowerShell on the owner's PC]** (compare with the line in `SHA256SUMS.txt`)

    (Get-FileHash .\Portwallet_5.1.0_x64-setup.exe -Algorithm SHA256).Hash.ToLower()

**[PowerShell on the owner's PC]**

    .\Portwallet_5.1.0_x64-setup.exe

The installer is not code-signed yet: SmartScreen shows "Windows protected your PC"; choose
"More info", then "Run anyway".

### F2. Mac

**[Terminal on the Mac]**

    cd ~/Downloads

Download the `.dmg` for the Mac (`aarch64` for Apple silicon, `x64` for Intel), `SHA256SUMS.txt` and
`SHA256SUMS.txt.minisig` there.

**[Terminal on the Mac]**

    brew install minisign

**[Terminal on the Mac]**

    minisign -Vm SHA256SUMS.txt -P RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by

**[Terminal on the Mac]**

    shasum -a 256 -c --ignore-missing SHA256SUMS.txt

Open the `.dmg` and drag Portwallet to Applications. The app is not signed with an Apple Developer
ID yet, so Gatekeeper blocks the first start. Try System Settings > Privacy & Security > "Open
Anyway" first. If macOS says the app "is damaged", remove the download flag (only for a file
whose checksum you checked above):

**[Terminal on the Mac]**

    xattr -dr com.apple.quarantine /Applications/Portwallet.app

### F3. What to check (both machines)

Write down the result of each line (pass or fail, with a screenshot of any error):

1. The app starts; the built-in Tor connects (Settings > Tor shows the built-in Tor and its version).
2. First-run node screen: your own VEY node, on this computer or your node's `.onion` (tick "This
   onion node is my own"). A clearnet node elsewhere must be refused while Tor is on.
3. Create a wallet: a password under 12 characters is refused; write the 25 words down offline.
4. A VEY receive address shows; a small VEY payment to it arrives and the balance updates.
5. The Bitcoin wallet syncs (balance 0 is fine) and shows a receive address.
6. Settings shows the signed release notice (after step A), not "could not check".
7. Buy VEY lists Cairnport's seller marked as verified, with price and network fee.
8. Copy an address: the clipboard warning and the first/last 6 characters show.
9. Quit the app: no `veylorah-wallet-rpc` or `tor` is left running (Windows: Task Manager;
   Mac: Activity Monitor).
10. Start it again: the wallet opens with the password, the history is still there.

---

## G. Small mainnet swap test

Use the smallest amount the seller accepts (the kit's default limits are 0.0001 to 0.001 BTC per
swap) and a wallet that holds only test money.

**[On the seller server]** (the seller runs and has VEY to sell)

    sudo ./cairnport-seller.sh status

**[On the seller server]**

    sudo ./cairnport-seller.sh balance

Then in Portwallet on the Windows PC (from step F):

1. Buy VEY, pick Cairnport's verified seller, enter the smallest amount, read the confirmations
   and time the approval screen names, approve.
2. Send the BTC to the deposit address shown (check the first and last 6 characters).
3. Wait. The app waits for the seller's VEY lock to be deep enough (at least 31 VEY blocks) before it
   lets the seller take the BTC. Keep the app and the computer on.
4. The VEY arrives; the swap shows done at 10 confirmations.

**[On the seller server]** (the BTC arrived on the seller's side)

    sudo ./cairnport-seller.sh balance

Write down the swap id, the times and the amounts. If the swap stops or goes to refund, keep the
app open (it refunds on its own) and save the app log and `sudo journalctl -u cairnport-seller
--since today` for the developers. After a successful swap, set `SWAPS_LIVE = True` in
`website/settings.py` (branch `website-windows`), and publish the site (step I).

---

## H. Tag a release (next release only)

5.1.0 is tagged and built. For the next release, the developers first change the app version in
the patches (the 5.1.0 file names come from the upstream base), and steps B and E are done. Then:

**[Ubuntu on the owner's PC]**

    git checkout main && git pull --ff-only

**[Ubuntu on the owner's PC]**

    python3 -I scripts/portwallet-release-check.py

It must end with `would pass these checks`.

**[Ubuntu on the owner's PC]**

    git tag -s portwallet-v<version> -m "Portwallet <version>"

**[Ubuntu on the owner's PC]**

    git push origin portwallet-v<version>

On GitHub, Actions > Portwallet installers: approve the `release` environment twice (before the
build jobs and before the release job). The run takes about 1 hour 40 minutes. The workflow
"Attach release files" puts the installers, `SHA256SUMS.txt`, its `.minisig`, `RELEASE-INPUTS.txt`
and the seller kit on the GitHub release. Then sign a notice for the new version (step A2) and
publish everything (step I).

---

## I. Publish on the Cairnport website

The site may not link to other sites, so the release files are served from the site's own
`downloads/` folder. They are copied in at publish time and are not committed.

**[Ubuntu on the owner's PC]** (the download page for the release; until `website-windows` is merged)

    git fetch origin && git checkout website-windows

**[Ubuntu on the owner's PC]**

    python3 -I website/build.py && website/check.sh

It must print `site OK`.

**[Ubuntu on the owner's PC]**

    mkdir -p website/site/downloads/portwallet && cd website/site/downloads/portwallet

**[Ubuntu on the owner's PC]** (needs `gh auth login` once; or download the files from the release page)

    gh release download portwallet-v5.1.0 -R urbangym32/-cairnport-exchange -p 'Portwallet_*' -p 'SHA256SUMS.txt*' -p 'cairnport-swap-seller-*'

**[Ubuntu on the owner's PC]** (once)

    sudo apt-get install -y minisign

**[Ubuntu on the owner's PC]**

    minisign -Vm SHA256SUMS.txt -P RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by && sha256sum -c --ignore-missing SHA256SUMS.txt

**[Ubuntu on the owner's PC]**

    cd ~/cairnport-exchange

Put the signed notice in place (step A3) if it is not there yet. Then copy the site:

**[On the website server]** (remove the old upload first)

    rm -rf ~/cairnport-web/site

**[Ubuntu on the owner's PC]** (I4)

    scp -r website/site administrator@cairnport.veylorah.co.uk:cairnport-web/site

**[On the website server]** (I5)

    cd ~/cairnport-web && sudo ./cairnport-website.sh publish

**[On the website server]** (I6)

    sudo ./cairnport-website.sh status

In Tor Browser, open the download page, download one installer and check it against
`SHA256SUMS.txt`, and open `/portwallet/notice.txt`. To go back to the previous site:
`sudo ./cairnport-website.sh rollback` **[On the website server]**.

Every later site update replaces the whole `site` folder: keep `downloads/` and `portwallet/` in
`website/site` on the PC (they are not in git), or copy them in again before I4.
