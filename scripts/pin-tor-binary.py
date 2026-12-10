#!/usr/bin/env python3
"""Add the SHA-256 of each built tor-binary jar to its component in Haveno's gradle/verification-metadata.xml.

    pin-tor-binary.py VERIFICATION_METADATA_XML TOR-BINARY-SHA256SUMS

Each hash goes in as <also-trust> next to the existing value (the placeholder jar's hash, which only the localhost
test build uses), so Gradle accepts either jar and nothing else. Used by scripts/build-tor-binary.sh --pin.
"""
import re
import sys


def pin(xml, sha, name):
    m = re.search(r'(<artifact name="%s">\s*<sha256 value="[0-9a-f]{64}"[^>]*?)(/>|>)' % re.escape(name), xml)
    if not m:
        sys.exit("pin-tor-binary: no verification-metadata entry for " + name)
    if sha in xml[m.start():xml.find('</artifact>', m.start())]:
        return xml
    trust = '<also-trust value="%s"/>' % sha
    if m.group(2) == '/>':
        return xml[:m.start(2)] + '>\n               ' + trust + '\n            </sha256>' + xml[m.end(2):]
    return xml[:m.end(2)] + '\n               ' + trust + xml[m.end(2):]


def main():
    path, sums = sys.argv[1], sys.argv[2]
    xml = open(path).read()
    for line in open(sums):
        if not line.strip():
            continue
        sha, name = line.split()
        if not re.fullmatch(r'[0-9a-f]{64}', sha) or not re.fullmatch(r'tor-binary-[a-z0-9-]+-[0-9a-f]{40}\.jar', name):
            sys.exit("pin-tor-binary: bad line: " + line.strip())
        xml = pin(xml, sha, name)
    open(path, 'w').write(xml)
    print("pin-tor-binary: pinned", path)


if __name__ == "__main__":
    main()
