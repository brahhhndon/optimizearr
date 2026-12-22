#!/usr/bin/env python3
"""Is the Unraid template people install the one in this repo? A release step (CONTRIBUTING.md, Versions).

Unraid and docs/install.md read the template from a second repository (the TemplateURL in unraid/optimizearr.xml), so
a change here reaches nobody until it is copied there. This downloads that public file and compares the two. It only
reads: copying the file over is the maintainer's own step.

    python3 tools/check_unraid_template.py      # exit 0 the same, 1 different (prints what differs), 2 not readable"""
import difflib
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "unraid", "optimizearr.xml")
URL = "https://raw.githubusercontent.com/brahhhndon/unraid-templates/main/templates/optimizearr.xml"
SIZE_MAX = 1 << 20


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "optimizearr-release-check", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read(SIZE_MAX).decode("utf-8")


def difference(ours, published):
    """the lines that differ, cut to a readable width; line endings don't count"""
    diff = difflib.unified_diff(published.splitlines(), ours.splitlines(), "published", "unraid/optimizearr.xml",
                                lineterm="", n=0)
    return [ln if len(ln) <= 200 else ln[:197] + "..." for ln in diff]


def main(get=fetch, path=TEMPLATE):
    with open(path, encoding="utf-8") as fh:
        ours = fh.read()
    if re.findall(r"<TemplateURL>([^<]*)</TemplateURL>", ours) != [URL]:
        print("the template's TemplateURL isn't the address this check reads: change both together", file=sys.stderr)
        return 2
    try:
        published = get(URL)
    except (OSError, ValueError) as e:
        print("can't read the published template: %s" % e, file=sys.stderr)
        return 2
    diff = difference(ours, published)
    if not diff:
        print("the published Unraid template is the same as unraid/optimizearr.xml")
        return 0
    print("\n".join(diff))
    print("\nThe published Unraid template is different: copy unraid/optimizearr.xml over templates/optimizearr.xml in "
          "the unraid-templates repository.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
