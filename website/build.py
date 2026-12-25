#!/usr/bin/env python3
"""Build the Cairnport website into website/site/.

Each page is a body fragment in website/pages/NAME.html. This script wraps it in the shared header,
notice bar and footer from settings.py, and writes website/site/NAME.html. Run it after editing a page
or a setting:

    python3 -I website/build.py

Then run website/check.sh. The output is plain static HTML and CSS: no JavaScript, no outside links
for fonts or images, so it works in Tor Browser at the Safest setting.
"""
import html
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import settings as S  # noqa: E402

PAGES = HERE / "pages"
OUT = HERE / "site"

NAV = [
    ("index", "Home"),
    ("markets", "Live markets"),
    ("exchange", "Exchange"),
    ("wallet", "Portwallet"),
    ("swaps", "Swaps"),
    ("safety", "Stay safe"),
    ("about", "About"),
]


def header(current: str) -> str:
    items = []
    for name, label in NAV:
        cur = ' aria-current="page"' if name == current else ""
        items.append(f'<li><a href="{name}.html"{cur}>{label}</a></li>')
    cur = ' aria-current="page"' if current == "download" else ""
    items.append(f'<li><a class="nav-cta" href="download.html"{cur}>Download</a></li>')
    nav = "\n        ".join(items)
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="site-head">
  <div class="wrap">
    <a class="brand" href="index.html" aria-label="{S.BRAND} home">
      <span class="cairn" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="brand-name">{S.BRAND_SHORT}<small>Exchange</small></span>
    </a>
    <nav aria-label="Main">
      <ul class="nav">
        {nav}
      </ul>
    </nav>
  </div>
</header>
<div class="notice" role="note">
  <div class="wrap">{S.NOTICE}</div>
</div>"""


def footer() -> str:
    return f"""<footer class="site-foot">
  <div class="wrap">
    <div class="cols">
      <div>
        <a class="brand" href="index.html">
          <span class="cairn" aria-hidden="true"><i></i><i></i><i></i></span>
          <span class="brand-name">{S.BRAND_SHORT}<small>Exchange</small></span>
        </a>
        <p style="margin-top:14px">{S.TAGLINE}</p>
        <p class="small">This site has no JavaScript, no cookies, no trackers and no outside fonts or images.
        The server keeps no visitor logs.</p>
      </div>
      <div>
        <h2>Products</h2>
        <ul>
          <li><a href="exchange.html">{S.BRAND} app</a></li>
          <li><a href="wallet.html">{S.WALLET}</a></li>
          <li><a href="swaps.html">Atomic swaps</a></li>
          <li><a href="download.html">Download and verify</a></li>
        </ul>
      </div>
      <div>
        <h2>Help</h2>
        <ul>
          <li><a href="safety.html">Stay safe</a></li>
          <li><a href="about.html#faq">Questions</a></li>
          <li><a href="about.html#who">Who can use it</a></li>
          <li><a href="about.html#licences">Licences and source</a></li>
        </ul>
      </div>
    </div>
    <p class="fine">{S.FOOTER_FINE}</p>
  </div>
</footer>"""


def page(name: str, title: str, description: str, body: str) -> str:
    full_title = S.BRAND if name == "index" else f"{title} | {S.BRAND}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark">
<meta name="description" content="{html.escape(description)}">
<title>{html.escape(full_title)}</title>
<link rel="stylesheet" href="style.css">
<link rel="icon" href="favicon.png" type="image/png">
</head>
<body>
{header(name)}
<main id="main">
{body}
</main>
{footer()}
</body>
</html>
"""


def main() -> None:
    for src in sorted(PAGES.glob("*.html")):
        text = src.read_text(encoding="utf-8")
        # first two lines: <!-- title: ... --> and <!-- description: ... -->
        lines = text.split("\n", 2)
        title = lines[0].removeprefix("<!-- title: ").removesuffix(" -->").strip()
        desc = lines[1].removeprefix("<!-- description: ").removesuffix(" -->").strip()
        body = lines[2]
        for key, value in S.SUBST.items():
            body = body.replace("{{" + key + "}}", value)
        if "{{" in body:
            raise SystemExit(f"{src.name}: unknown {{{{...}}}} placeholder left")
        (OUT / src.name).write_text(page(src.stem, title, desc, body), encoding="utf-8")
        print("built", src.name)
    # read by the live markets job on the server (deploy/website/live)
    (OUT / "status").mkdir(exist_ok=True)
    (OUT / "status" / "swaps.txt").write_text("live\n" if S.SWAPS_LIVE else "soon\n", encoding="ascii")


if __name__ == "__main__":
    main()
