# Your Cairnport wallet: a plain-language guide

This guide is for people who use Cairnport Exchange. It explains where your VEY is at each moment, what the balance
numbers mean, and how to keep a backup that really brings everything back.

## Your wallet and the escrow are two different places

**Your wallet** holds VEY that belongs only to you. Only your Cairnport app, opened with your password, can spend it.
Cairnport asks for a password when you create your account, also on a quick start, so the wallet on your disk is never
left unlocked. You can send your VEY anywhere, at any time.

**An escrow** is a shared lockbox made for one trade. When a trade starts, the buyer and the seller each put a
security deposit into it, and the seller also puts in the VEY being sold. Three parties hold keys to the escrow: you,
the other trader and the arbitrator. Any two of them together can release it, and no single party can release it alone.

- When the trade finishes normally, you and the other trader release the escrow together. The VEY goes to the buyer
  and each deposit goes back to its owner, all in one transaction.
- If there is a dispute, the arbitrator decides with one of the traders.
- Cairnport never holds your wallet's keys. The arbitrator holds one escrow key and cannot move escrow funds on their own.

VEY inside an escrow does not show as available in your wallet. It comes back to your wallet when the trade ends.

## What the balance numbers mean

| Shown as | What it means | Can I send it now? |
| --- | --- | --- |
| **Available** | VEY in your wallet that has enough confirmations to spend. | Yes |
| **Pending** | VEY that has arrived but is waiting for confirmations (about 10 blocks, roughly 20 minutes). | Not yet. It becomes available on its own. |
| **Reserved for offers** | VEY set aside for an offer you posted, so it is there if someone takes the offer. | Not while the offer is open. Cancel the offer and it is released straight away. |
| **Locked in trades** | Your share of open escrows: your deposit, plus the VEY you are selling if you are the seller. | No. It returns or is paid out when the trade ends. |
| **Total** | Everything above added together. | Only the Available part. |

## Receiving VEY

Each time you ask for a receive address, Cairnport gives you a new one. Every one of them belongs to the same wallet,
so you can use any of them. Using a new address each time keeps your payments harder to link together.

## Sending VEY

Before anything is sent, Cairnport shows the amount, the address and the network fee. Nothing leaves your wallet until
you confirm. Once a send is confirmed it cannot be reversed, so check the address carefully.

**Check every pasted address.** Some malware watches the clipboard and swaps a copied address for its own. When you
copy the other trader's payment address, Cairnport shows the first and last six characters and the whole address in
groups of four. After pasting it into your wallet, compare it with that window before you send. If anything differs,
do not send: your computer may be infected. A payment to the wrong address cannot be recovered, not even in a dispute.

## History, fees and confirmations

Your history lists every payment in and out, with its fee and how many confirmations it has. A payment counts as
final once it has 10 confirmations.

## Your password

Your password protects the wallet and your trade data on this computer. Cairnport cannot reset it or recover it for
you. It needs at least 12 characters and must not be a common word or pattern; a few random words work well. An
account cannot be left without a password, and the password cannot be removed later.

How it works: the account's data key is locked under your password with a slow, memory-hard function (Argon2id), so
each guess costs an attacker real time and memory. Your wallets are locked with a separate random key derived from
that data key, never with the password itself.

**Changing your password replaces the keys.** Cairnport creates a new data key and a new wallet key, moves your
wallets to the new key straight away, and re-encrypts all your trade data the next time it starts. Restart Cairnport
after a change. From then on, an old copy of the account files (for example an old backup, a cloud copy or a copy on
a stolen disk) together with the old password no longer opens your current wallets or data. Old copies stay readable
with the old password for the data they already contained, so delete old backups you no longer need.

Accounts created with an earlier version are moved to the new scheme automatically the first time Cairnport starts
with this version. If your account has no password yet, Cairnport asks you to set one at every start until you do;
until then anyone who copies your data folder can spend your VEY.

## Backups: what the seed brings back, and what it does not

Cairnport gives you two kinds of backup. **You need both.**

1. **The seed (25 words).** It brings back your wallet: your addresses and the VEY in your wallet. Write it on paper
   and keep it somewhere safe and offline. Anyone with these words can take your VEY.
2. **The full account backup (a file).** It brings back everything else: your open trades and your keys to their
   escrows, your payment accounts, your offers and your settings.

**The seed alone does not bring back your trades.** Each escrow has its own keys, and they are not made from your
seed. If you lose your computer during a trade and have only the seed, you get your wallet back, but you cannot
take part in finishing that trade. The arbitrator can still help, through a dispute, but it is slower.

So:

- Make a full account backup after you start a trade, and again before you change computers.
- Keep the backup file somewhere other than the computer you trade on, such as an encrypted USB stick.
- The wallets and keys inside the backup file are encrypted with the password you had when you made it. Treat the
  file as private anyway. If you change your password later, make a fresh backup after restarting, and delete the old
  one: it still opens with the old password.

## Restoring

- **From a full account backup:** choose *Restore from backup* and give the file and its password. Your wallet, open
  trades and settings come back as they were.
- **From the seed only:** choose *Restore from seed*. Your wallet and its VEY come back after the app scans the
  blockchain, which can take a while. Open trades do not come back; see above.

## Protect this computer

Your password protects the wallet and trade data, but some things on your disk are not encrypted:

- the log files in the data folder (Cairnport keeps only a few small ones and shortens addresses, transaction ids and
  peer addresses in them);
- the Tor key that gives your app its address on the network;
- copies of memory that the operating system writes to disk: the swap or page file, the hibernation file and crash
  dumps.

So:

- Turn on full-disk encryption: FileVault on macOS, BitLocker (or Device Encryption) on Windows, LUKS on Linux. It
  protects all of the above if the computer is lost, stolen or seized while switched off.
- Do not sync the Cairnport data folder to a cloud drive (iCloud Drive, OneDrive, Dropbox, Google Drive), and keep it
  out of unencrypted system backups. Put full account backups on encrypted storage.
- Keep the operating system and Cairnport up to date, and do not install software you do not trust on the computer
  you trade on. Malware running as your user can read what Cairnport can read while it is open.
- Lock the screen when you leave the computer, and close Cairnport when you do not use it.

## If something goes wrong in a trade

If the other trader stops responding, open a dispute from the trade screen. If you sent VEY to an escrow after its
trade had already closed, contact support. The arbitrator can check the payment and co-sign its return to your own
address. Cairnport staff will never ask for your seed or your password.
