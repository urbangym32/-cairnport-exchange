#!/usr/bin/env python3
"""Package one verified Tor Expert Bundle as a haveno-dex tor-binary jar, byte for byte reproducibly.

    package-tor-binary.py BUNDLE.tar.gz ARTIFACT RESOURCE DECLARED_VERSION PROVENANCE OUT.jar

ARTIFACT   e.g. tor-binary-linux64 (tor-binary-geoip packs data/geoip and data/geoip6 instead of tor/)
RESOURCE   path in the jar, e.g. native/linux/x64/tor.tar.xz (ignored for tor-binary-geoip)
DECLARED_VERSION  the Tor version the jar declares in its pom.properties (BundledTorBinaryVersionTest reads it)
PROVENANCE text written to META-INF/CAIRNPORT-TOR-BINARY.txt

The layout matches github.com/haveno-dex/tor-binary (the jar netlayer's NativeTor reads): the bundle's tor/ folder
as tor.tar.xz. Sorted entries, fixed times, owners and modes, an xz stream with a fixed preset and stored (not
deflated) zip entries, so the same bundle gives the same jar with the same tools. The xz stream comes from
Python's lzma module (liblzma): its encoder output is not promised to stay the same across liblzma releases, and
tarfile/zipfile details can change between Python versions, so record the versions next to pinned hashes
(`package-tor-binary.py --versions`, written to TOR-BINARY-TOOLS.txt by build-tor-binary.sh). The bundle must already be verified;
this only refuses layouts netlayer would refuse (links, paths outside the folder).
"""
import io
import lzma
import sys
import tarfile
import zipfile

GROUP = "com.github.haveno-dex.tor-binary"
EPOCH = 1764000000  # 2025-11-24, fixed time for every entry
ZIP_TIME = (2025, 11, 24, 0, 0, 0)


def fail(msg):
    sys.stderr.write("package-tor-binary: " + msg + "\n")
    sys.exit(1)


def read_bundle(path):
    """Returns {name: (bytes, executable)} for the bundle's regular files; refuses links and odd names."""
    files = {}
    with tarfile.open(path, "r:gz") as tar:
        for m in tar.getmembers():
            name = m.name
            while name.startswith("./"):
                name = name[2:]
            if not name or name == ".":
                continue
            # one name per file: no absolute paths, no "..", no "." or empty components inside the path
            # ("tor/./x" and "tor//x" would be a second name for "tor/x"), no backslashes
            parts = (name[:-1] if name.endswith("/") and m.isdir() else name).split("/")
            if name.startswith("/") or "\\" in name or any(p in ("", ".", "..") for p in parts):
                fail("unsafe path in bundle: " + m.name)
            if m.issym() or m.islnk():
                fail("link in bundle (netlayer refuses links): " + m.name)
            if m.isdir():
                continue
            if not m.isfile():
                fail("special file in bundle: " + m.name)
            if name in files:
                fail("duplicate entry in bundle: " + m.name)
            files[name] = (tar.extractfile(m).read(), bool(m.mode & 0o111))
    return files


def tar_xz(entries):
    """entries: {relative name: (bytes, executable)} -> deterministic tar.xz bytes ("./name" like tar -C dir -cJf . )."""
    dirs = set()
    for name in entries:
        parts = name.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]))
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tar:
        def info(name, kind, mode, size=0):
            ti = tarfile.TarInfo(name)
            ti.type, ti.mode, ti.size, ti.mtime = kind, mode, size, EPOCH
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            return ti
        tar.addfile(info(".", tarfile.DIRTYPE, 0o755))
        for name in sorted(list(dirs) + list(entries)):
            if name in dirs:
                tar.addfile(info("./" + name, tarfile.DIRTYPE, 0o755))
            else:
                data, executable = entries[name]
                tar.addfile(info("./" + name, tarfile.REGTYPE, 0o755 if executable else 0o644, len(data)), io.BytesIO(data))
    return lzma.compress(buf.getvalue(), format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=6)


def pom(artifact, version):
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<project xmlns=\"http://maven.apache.org/POM/4.0.0\">\n"
            "  <modelVersion>4.0.0</modelVersion>\n"
            f"  <groupId>{GROUP}</groupId>\n  <artifactId>{artifact}</artifactId>\n  <version>{version}</version>\n"
            "  <packaging>jar</packaging>\n</project>\n")


def versions():
    """Python and liblzma versions: the jar bytes are reproducible for the same versions."""
    import ctypes
    import ctypes.util
    import platform
    lib = ctypes.util.find_library("lzma")
    xz = "unknown"
    if lib:
        f = ctypes.CDLL(lib).lzma_version_string
        f.restype = ctypes.c_char_p
        xz = f().decode()
    return "python %s (%s)\nliblzma %s\n" % (platform.python_version(), platform.python_implementation(), xz)


def main():
    if sys.argv[1:] == ["--versions"]:
        sys.stdout.write(versions())
        return
    if len(sys.argv) != 7:
        fail("usage: package-tor-binary.py BUNDLE.tar.gz ARTIFACT RESOURCE DECLARED_VERSION PROVENANCE OUT.jar")
    bundle, artifact, resource, declared, provenance, out = sys.argv[1:]
    files = read_bundle(bundle)
    content = {}
    if artifact == "tor-binary-geoip":
        for g in ("geoip", "geoip6"):
            if "data/" + g not in files:
                fail("no data/%s in %s" % (g, bundle))
            content[g] = files["data/" + g][0]
    else:
        tor = {n[len("tor/"):]: v for n, v in files.items() if n.startswith("tor/")}
        exe = "tor.exe" if "/windows/" in resource else "tor"
        if exe not in tor:
            fail("no tor/%s in %s" % (exe, bundle))
        content[resource] = tar_xz(tor)
    props = f"groupId={GROUP}\nartifactId={artifact}\nversion={declared}\n"
    entries = {
        "META-INF/MANIFEST.MF": b"Manifest-Version: 1.0\r\nCreated-By: Cairnport scripts/build-tor-binary.sh\r\n\r\n",
        "META-INF/CAIRNPORT-TOR-BINARY.txt": provenance.encode() + b"\n",
        f"META-INF/maven/{GROUP}/{artifact}/pom.xml": pom(artifact, declared).encode(),
        f"META-INF/maven/{GROUP}/{artifact}/pom.properties": props.encode(),
    }
    entries.update(content)
    dirs = set()
    for name in entries:
        parts = name.split("/")[:-1]
        for i in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:i]) + "/")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        # the manifest goes first, as in any jar
        for name in ["META-INF/", "META-INF/MANIFEST.MF"] + sorted((dirs | set(entries)) - {"META-INF/", "META-INF/MANIFEST.MF"}):
            zi = zipfile.ZipInfo(name, ZIP_TIME)
            zi.create_system = 3
            zi.external_attr = ((0o40755 if name.endswith("/") else 0o100644) << 16) | (0x10 if name.endswith("/") else 0)
            z.writestr(zi, b"" if name.endswith("/") else entries[name])


if __name__ == "__main__":
    main()
