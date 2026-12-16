# Cairnport website

Static site for the Cairnport Exchange, served as a Tor onion service (`deploy/website`).

- `pages/*.html`: the body of each page. The first two lines are the page title and description.
- `settings.py`: brand names, the notice bar, the footer, and the launch details (source link, support
  contact, release keys). An empty value shows "published at launch".
- `site/`: the built site that gets published. `style.css` and `img/` live here directly; the `.html`
  files are written by `build.py`. Do not edit the built `.html` files by hand.
- `build.py`: builds `site/*.html` from `pages/` and `settings.py`.
- `check.sh`: refuses JavaScript, SVG, outside links or loads, unfilled placeholders, broken local links,
  unbalanced tags, and upstream project names users must not see.

    python3 -I website/build.py && website/check.sh

Rules for content: Veylorah colours (`docs/wallet/BRANDING.md`); crypto payments only; no promise that
anyone will buy, sell or redeem at any price; not for UK residents; never show the upstream exchange
project's name (licence notices stay in the apps); downloads say "Coming soon" until a signed release
exists. Screenshots in `img/` are from the test network and say so.

## Before launch

Fill in `settings.py` (`SOURCE_URL`, `SUPPORT`, `MINISIGN_KEY`), replace each "Coming soon" download with
the release file links (files served from this site, next to `SHA256SUMS.txt` and its `.minisig`), set the
launch trading fee on the About page, and add the market-data onion to the Exchange page. Change the notice
bar in `settings.py` once the release is out.
