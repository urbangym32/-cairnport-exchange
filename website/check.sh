#!/usr/bin/env bash
# Checks the built site before it is published: run after build.py.
#   - no JavaScript, inline handlers, iframes, forms or SVG (Tor Browser "Safest" blocks scripts and SVG)
#   - no links or loads from other sites (fonts, images, styles), no clearnet links at all
#   - no "Haveno" or other upstream names users must not see
#   - every local link and image points at a file that exists
set -euo pipefail
cd "$(dirname "$0")/site"
fail=0
bad() { echo "FAIL: $*"; fail=1; }

grep -n -i -E '<script|javascript:|\son[a-z]+=|<iframe|<form|<svg|\.svg|<object|<embed' -- *.html && bad "active content found"
grep -n -i -E '(src|href)="(https?:)?//' -- *.html style.css && bad "outside link or load found"
grep -n -i -E '@import|url\(' style.css && bad "CSS loads something"
grep -n -i -E 'haveno|eigenwallet|unstoppable' -- *.html style.css && bad "upstream name visible to users"
grep -n -E '\{\{' -- *.html && bad "unfilled placeholder"

for f in *.html; do
    for ref in $(grep -o -E '(href|src)="[^"#]+' "$f" | sed -E 's/^(href|src)="//'); do
        case "$ref" in downloads/*) continue ;; esac   # release files are added on the server at publish time
        [ -e "$ref" ] || bad "$f links to missing $ref"
    done
done
python3 -I - "$PWD" <<'PY'
import html.parser, pathlib, sys
VOID = {"meta", "link", "img", "br", "hr", "input"}
class P(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.stack = []; self.errs = []
    def handle_starttag(self, tag, attrs):
        if tag not in VOID: self.stack.append((tag, self.getpos()))
    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1][0] != tag:
            self.errs.append(f"</{tag}> at {self.getpos()} does not close {self.stack[-1] if self.stack else None}")
        else: self.stack.pop()
bad = 0
for f in sorted(pathlib.Path(sys.argv[1]).glob("*.html")):
    p = P(); p.feed(f.read_text()); p.close()
    for e in p.errs + [f"unclosed {t}" for t in p.stack]:
        print(f"FAIL: {f.name}: {e}"); bad = 1
sys.exit(bad)
PY
[ $? = 0 ] || fail=1
[ $fail = 0 ] && echo "site OK: $(ls *.html | wc -l) pages"
exit $fail
