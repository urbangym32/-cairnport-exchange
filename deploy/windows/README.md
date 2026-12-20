# Cairnport on Windows

## Now: the signed Linux app through WSL 2

`cairnport-wsl.ps1` sets up Cairnport on a Windows PC in one paste. It:

1. checks that WSL is installed (if not, it says to run `wsl --install --no-distribution` as administrator and restart),
2. creates a separate WSL distribution named `Cairnport` from Ubuntu's 24.04 WSL image (checked against Ubuntu's
   SHA256SUMS); other WSL distributions are not touched,
3. installs Java 21 and minisign inside it, downloads the release (`haveno-v1.0.0-mainnet` by default, or
   `CAIRNPORT_TAG`), checks `SHA256SUMS.txt` against the release key
   `RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by` and `desktop.jar` against `SHA256SUMS.txt`, and
   refuses to install on any mismatch,
4. adds a `Cairnport` shortcut on the desktop and in the Start menu. The window opens through WSLg (Windows 11, or
   Windows 10 with the Microsoft Store version of WSL).

Run in a normal PowerShell window:

    irm https://raw.githubusercontent.com/urbangym32/-cairnport-exchange/main/deploy/windows/cairnport-wsl.ps1 | iex

Run it again to update to a newer release; the app's data (wallets, trades) stays in the `Cairnport` distribution.

Back up: the app's data lives in WSL at `/home/cairnport/.local/share/` inside the `Cairnport` distribution
(`\\wsl$\Cairnport\home\cairnport\.local\share` in Explorer). Use the app's own wallet backup as well.

Remove everything (deletes the app's wallets and trades):

    wsl --unregister Cairnport

## Next: native Windows installer

A native build (Windows VEY wallet binaries, Windows JavaFX, a signed installer in the release) is in progress.
