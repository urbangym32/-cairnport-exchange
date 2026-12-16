"""Names and launch details for the Cairnport website. Change them here, then run build.py.

Anything still marked "coming soon" is filled in at the first Cairnport release (see website/README.md).
"""

BRAND = "Cairnport Exchange"
BRAND_SHORT = "Cairnport"
WALLET = "Portwallet"
TAGLINE = "Trade directly. On your terms."

# Shown at the top of every page until the first Cairnport release is out.
NOTICE = (
    "<strong>VEY is live. Cairnport Exchange and Portwallet are coming soon.</strong> Downloads appear on "
    "this site once the first Cairnport release is signed. Until then, anyone offering you a Cairnport "
    "download is not us."
)

FOOTER_FINE = (
    "Cairnport is a peer-to-peer platform. It never holds your coins or your keys, and it does not buy or "
    "sell coins itself. Payments are in cryptocurrency only. Not for residents of the United Kingdom. "
    "Nothing on this site is financial advice or a promise that a trade will happen at any price."
)

# Release details. Leave a value empty until it exists: the pages then say "published when Cairnport opens".
WEB_ONION = "u34en5uenxl4jfsyx635mmoywituuc2a62uakbgffyofszbfw7qrpsid.onion"  # this site (tor@cpweb on 85.190.124.73)
SOURCE_URL = ""          # public source code (AGPL-3.0 and GPL-3.0 need this before a release)
SUPPORT = ""             # the one official support contact
MINISIGN_KEY = ""        # release signing key (docs/RELEASE-SIGNING.md)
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
    "SOURCE": (_or_soon("") if not SOURCE_URL else f'<a href="{SOURCE_URL}">{SOURCE_URL}</a>'),
    "WEB_ONION": f"<code>http://{WEB_ONION}/</code>",
    "SUPPORT": _or_soon(SUPPORT),
    "MINISIGN_KEY": _or_soon(MINISIGN_KEY),
    "GPG_FINGERPRINT": _or_soon(GPG_FINGERPRINT),
}
