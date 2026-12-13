#!/usr/bin/env python3
"""Rewrite a jar deterministically: entries sorted by name, fixed timestamp, fixed permissions, same bytes inside."""
import re, sys, zipfile
# --maven: also drop the comment lines (build date) old Maven archivers write into META-INF/maven/**/pom.properties.
maven = "--maven" in sys.argv[1:]
src, dst = [a for a in sys.argv[1:] if a != "--maven"][:2]
POM_PROPS = re.compile(r"META-INF/maven/.+/pom\.properties")
with zipfile.ZipFile(src) as zin:
    names = sorted(zin.namelist(), key=lambda n: (n != "META-INF/", n != "META-INF/MANIFEST.MF", n))
    with zipfile.ZipFile(dst, "w") as zout:
        for n in names:
            info = zipfile.ZipInfo(n, date_time=(2026, 11, 17, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED if n.endswith("/") else zipfile.ZIP_DEFLATED
            info.external_attr = (0o40755 << 16 | 0x10) if n.endswith("/") else (0o100644 << 16)
            info.create_system = 3
            data = zin.read(n)
            if maven and POM_PROPS.fullmatch(n):
                data = b"".join(l for l in data.splitlines(True) if not l.startswith(b"#"))
            zout.writestr(info, data, compresslevel=9 if info.compress_type == zipfile.ZIP_DEFLATED else None)
