"""Names and launch details for the Cairnport website. Change them here, then run build.py.

Anything still marked "coming soon" is filled in at the first Cairnport release (see website/README.md).
"""

BRAND = "Cairnport Exchange"
BRAND_SHORT = "Cairnport"
WALLET = "Portwallet"
TAGLINE = "Trade directly. On your terms."

# Shown at the top of every page until the first Cairnport release is out.
NOTICE = (
    "<strong>Cairnport Exchange 1.0.1 for Windows and Linux is live on the VEY network.</strong> Get it only from this site's "
    "<a href=\"download.html\">download page</a> and check its signature. Portwallet and atomic swaps are coming soon."
)

FOOTER_FINE = (
    "Cairnport is a peer-to-peer platform. It never holds your coins or your keys, and it does not buy or "
    "sell coins itself. Payments are in cryptocurrency only. Not for residents of the United Kingdom. "
    "Nothing on this site is financial advice or a promise that a trade will happen at any price."
)

# Release details. Leave a value empty until it exists: the pages then say "published when Cairnport opens".
WEB_ONION = "u34en5uenxl4jfsyx635mmoywituuc2a62uakbgffyofszbfw7qrpsid.onion"  # this site (tor@cpweb on 85.190.124.73)
SOURCE_URL = "github.com/urbangym32/-cairnport-exchange"          # public source code (AGPL-3.0 and GPL-3.0 need this before a release)
SUPPORT = ""             # the one official support contact
MINISIGN_KEY = "RWSGjfLcT97lL4ntL/dMbG9LhlLqtiTHZraFItiM3gsxKx+K9gafK4by"        # release signing key (docs/RELEASE-SIGNING.md)
GPG_FINGERPRINT = ""     # optional second release key


def _or_soon(value: str, code: bool = True) -> str:
    if not value:
        return '<span class="pill pill-soon">published when Cairnport opens</span>'
    return f"<code>{value}</code>" if code else value


SUBST = {
    "BRAND": BRAND,
    "BRAND_SHORT": BRAND_SHORT,
    "WALLET": WALLET,
    "TAGLINE": TAGLINE,
    # shown as text, not a link: this onion site links only to itself
    "SOURCE": _or_soon(SOURCE_URL),
    "WEB_ONION": f"<code>http://{WEB_ONION}/</code>",
    "SUPPORT": _or_soon(SUPPORT),
    "MINISIGN_KEY": _or_soon(MINISIGN_KEY),
    "GPG_FINGERPRINT": _or_soon(GPG_FINGERPRINT),
}
