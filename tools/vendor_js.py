#!/usr/bin/env python3
"""Vendor Preact and htm into ui/js/vendor/ from npm tarballs you downloaded, and write ui/js/vendor/MANIFEST.json.

    npm pack preact@11.3.0 htm@3.1.1                   # in an empty folder of its own (or download the two .tgz)
    python3 tools/vendor_js.py preact-11.3.0.tgz htm-3.1.1.tgz
    python3 tools/vendor_js.py preact-11.3.0.tgz htm-3.1.1.tgz --check    # exit 1 when ui/js/vendor differs

Nothing here, and nothing in service.py, fetches these files at run time: they change only by a reviewed commit of
the regenerated files (AGENTS.md, "Data leaving the machine"). The tarballs are read, never run or unpacked to disk.

Each tarball must match the npm registry's integrity (sha512) for its version, written below in PACKAGES: to update,
change the version and integrity there (from `npm view preact@<version> dist.integrity`) in the same commit.

What is copied, and the only changes made to it (the manifest records the SHA-256 before and after):
  - preact/dist/preact.mjs  -> vendor/preact.mjs  (the trailing sourceMappingURL line dropped: no .map is served)
  - preact/hooks/dist/hooks.mjs -> vendor/hooks.mjs (its bare import "preact" made "./preact.mjs", so a browser
    loads it with no import map, which would be an inline script; the sourceMappingURL line dropped)
  - htm/dist/htm.mjs -> vendor/htm.mjs (unchanged)
  - each package's LICENSE -> LICENSES/<Name>-<SPDX>.txt
"""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS_DIR = os.path.join(ROOT, "ui", "js")
MANIFEST = os.path.join(JS_DIR, "vendor", "MANIFEST.json")
_MAP_RX = re.compile(rb"\n//# sourceMappingURL=[A-Za-z0-9._-]+\.map\s*\Z")

PACKAGES = (
    {"name": "preact", "version": "11.3.0", "license": "MIT", "homepage": "https://github.com/preactjs/preact",
     "integrity": "sha512-wVrk8JgYg6prRFvdGssPI+ZDFNKc5sAlihtovQ/9ZiLYgqctQMGCzlXuPUeYuAO7WwjTPLhvsrD+xMrHZqdKfg==",
     "license_file": "LICENSES/Preact-MIT.txt",
     "files": (("package/dist/preact.mjs", "vendor/preact.mjs", ("drop-sourcemap",)),
               ("package/hooks/dist/hooks.mjs", "vendor/hooks.mjs", ("import-preact-relative", "drop-sourcemap")))},
    {"name": "htm", "version": "3.1.1", "license": "Apache-2.0", "homepage": "https://github.com/developit/htm",
     "integrity": "sha512-983Vyg8NwUE7JkZ6NmOqpCZ+sh1bKv2iYTlUkzlWmA5JD2acKoxd4KVxbMmxX/85mtfdnDmTFoNKcg5DGAvxNQ==",
     "license_file": "LICENSES/htm-Apache-2.0.txt",
     "files": (("package/dist/htm.mjs", "vendor/htm.mjs", ()),)},
)
PATCH_WORDS = {"drop-sourcemap": "the trailing //# sourceMappingURL line removed (no .map file is served)",
               "import-preact-relative": "the bare import \"preact\" changed to \"./preact.mjs\" (no import map)"}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def patch(data, how):
    for p in how:
        if p == "drop-sourcemap":
            new = _MAP_RX.sub(b"\n", data)
        elif p == "import-preact-relative":
            new = data.replace(b'from"preact"', b'from"./preact.mjs"')
        else:
            raise SystemExit(f"unknown patch {p}")
        if new == data:
            raise SystemExit(f"patch {p} changed nothing: the upstream file is not what this tool expects")
        data = new
    return data


def read_package(tgz, pkg):
    raw = open(tgz, "rb").read()
    got = "sha512-" + base64.b64encode(hashlib.sha512(raw).digest()).decode()
    if got != pkg["integrity"]:
        raise SystemExit(f"{tgz}: integrity {got} is not npm's {pkg['integrity']} for {pkg['name']}@{pkg['version']}")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tf:
        meta = json.load(tf.extractfile("package/package.json"))
        if meta.get("name") != pkg["name"] or meta.get("version") != pkg["version"]:
            raise SystemExit(f"{tgz} is {meta.get('name')}@{meta.get('version')}, not {pkg['name']}@{pkg['version']}")
        for src, _dst, _how in pkg["files"]:
            out[src] = tf.extractfile(src).read()
        out["package/LICENSE"] = tf.extractfile("package/LICENSE").read()
    return out


def build(tgzs):
    """{repo-relative path: bytes} to write, and the manifest dict"""
    by_name = {}
    for t in tgzs:
        base = os.path.basename(t)
        pkg = next((p for p in PACKAGES if base == f"{p['name']}-{p['version']}.tgz"), None)
        if pkg is None:
            raise SystemExit(f"{base}: expected one of " + ", ".join(f"{p['name']}-{p['version']}.tgz" for p in PACKAGES))
        by_name[pkg["name"]] = (t, pkg)
    if len(by_name) != len(PACKAGES):
        raise SystemExit("give one tarball for each of: " + ", ".join(p["name"] for p in PACKAGES))
    files, entries = {}, []
    for pkg in PACKAGES:
        t, _ = by_name[pkg["name"]]
        got = read_package(t, pkg)
        rows = []
        for src, dst, how in pkg["files"]:
            up = got[src]
            shipped = patch(up, how)
            files[os.path.join("ui", "js", dst)] = shipped
            rows.append({"path": dst, "from": src, "sha256_upstream": sha256(up), "sha256": sha256(shipped),
                         "changes": [PATCH_WORDS[p] for p in how]})
        files[pkg["license_file"]] = got["package/LICENSE"]
        entries.append({"name": pkg["name"], "version": pkg["version"], "license": pkg["license"],
                        "homepage": pkg["homepage"],
                        "source": f"https://registry.npmjs.org/{pkg['name']}/-/{pkg['name']}-{pkg['version']}.tgz",
                        "integrity": pkg["integrity"], "license_file": pkg["license_file"],
                        "license_sha256": sha256(got["package/LICENSE"]), "files": rows})
    manifest = {"about": "Third-party script vendored by tools/vendor_js.py from the npm tarballs named here. Paths "
                         "are under ui/js. sha256 is the file as shipped; sha256_upstream the file in the tarball. "
                         "tests/test_page_script.py checks every hash.",
                "packages": entries}
    files[os.path.relpath(MANIFEST, ROOT)] = (json.dumps(manifest, indent=2) + "\n").encode()
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tarballs", nargs="+")
    ap.add_argument("--check", action="store_true", help="compare with the files in the repo; write nothing")
    a = ap.parse_args(argv)
    files = build(a.tarballs)
    diff = []
    for rel, data in sorted(files.items()):
        path = os.path.join(ROOT, rel)
        try:
            same = open(path, "rb").read() == data
        except OSError:
            same = False
        if not same:
            diff.append(rel)
            if not a.check:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(data)
    if a.check:
        print("differs: " + ", ".join(diff) if diff else "ui/js/vendor matches the tarballs")
        return 1 if diff else 0
    print("wrote: " + ", ".join(diff) if diff else "nothing changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
