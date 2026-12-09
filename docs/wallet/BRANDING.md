# Portwallet branding settings

Portwallet is the working name; every product name, link and colour comes from one place,
so a release can be renamed without touching the screens.

## Build-time settings (environment variables for `vite build`)

| Variable | Default | What it sets |
|---|---|---|
| `VITE_BRAND_APP_NAME` | `Portwallet` | Product name in text and dialogs |
| `VITE_BRAND_COMPANY` | `Cairnport` | Company / network name |
| `VITE_BRAND_TAGLINE` | `Trade directly. On your terms.` | Tagline |
| `VITE_BRAND_SUPPORT_URL` | not set (hidden) | "Contact support" button (https only) |
| `VITE_BRAND_WEBSITE_URL` | not set (hidden) | Website link (https only) |
| `VITE_BRAND_SOURCE_URL` | not set (hidden) | Source-code link in "Licence and credits" (needed before public release: GPL source offer) |
| `VITE_BRAND_DOCS_URL` | not set (hidden) | Help pages base URL (`anti_spam_deposit`, `bitcoin_wallet_descriptor`) |
| `VITE_BRAND_VEY_EXPLORER_TX_URL` | empty | VEY explorer link with `{txid}`; empty = no explorer links |
| `VITE_BRAND_BTC_EXPLORER_TX_URL` | empty | Bitcoin explorer link with `{txid}` |

Window title, installer name and app id are in `src-tauri/tauri.conf.json`
(`productName`, `app.windows[0].title`, `identifier` = `com.cairnport.portwallet`).
Changing the identifier changes where the app keeps its data.

## Colours

Veylorah theme (`src-gui/src/renderer/components/theme.tsx`, `VEYLORAH`): navy `#071321`,
surface `#101f30`, teal accent `#71dfd1`, silver text `#e3eaf1`, muted `#a9bbcb`,
borders `#294052` / `#405567`, warning gold `#f0c75e`. Dark theme is the default.

## Names users never see

No eigenwallet, UnstoppableSwap, Haveno or Monero names appear in the screens. The one exception
is Settings / Help, "Licence and credits": Portwallet is a modified version of eigenwallet
(GPL-3.0), and the licence requires that notice and a source offer to stay.
