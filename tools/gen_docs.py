#!/usr/bin/env python3
"""Rewrite the parts of docs/tiers.md that list data: the x264 tier rows and the LQ groups, from data/tiers.json the
way the builder reads it (Radarr's lists; Sonarr swaps in its own WEB lists). Each part sits between
<!-- gen:NAME --> and <!-- /gen:NAME --> markers; the text around them is written by hand.

    python3 tools/gen_docs.py            # rewrite docs/tiers.md
    python3 tools/gen_docs.py --check    # exit 1 when it is out of date (tests/test_docs_sync.py runs this)"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import arrtool as T  # noqa: E402

TIERS_MD = os.path.join(ROOT, "docs", "tiers.md")


class _Lists:
    """just what Builder.group_lists reads"""
    def __init__(self, d, app):
        self.d, self.app = d, app


def parts(d):
    gl = T.Builder.group_lists(_Lists(d, "radarr"))
    sc = d["scores"]
    rows = ["| Tier | Score | Built from |", "|---|---:|---|"]
    rows += [f"| x264 Tier {i} | {sc['t' + str(i)]} | {', '.join(gl['t' + str(i)])} |" for i in (1, 2, 3)]
    return {"x264-tiers": "\n".join(rows),
            "lq-groups": f"LQ groups ({sc['lq']}): " + ", ".join(d["lq_groups"]) + "."}


def render(text, d):
    for name, body in parts(d).items():
        rx = re.compile(rf"(<!-- gen:{name} -->\n).*?(\n<!-- /gen:{name} -->)", re.S)
        if not rx.search(text):
            raise SystemExit(f"docs/tiers.md has no <!-- gen:{name} --> ... <!-- /gen:{name} --> block")
        text = rx.sub(lambda m: m.group(1) + body + m.group(2), text)
    return text


def main(argv):
    with open(os.path.join(ROOT, "data", "tiers.json")) as fh:
        d = json.load(fh)
    with open(TIERS_MD) as fh:
        old = fh.read()
    new = render(old, d)
    if "--check" in argv:
        if new != old:
            print("docs/tiers.md is out of date: run python3 tools/gen_docs.py")
            return 1
        print("up to date: docs/tiers.md")
        return 0
    if new != old:
        with open(TIERS_MD, "w") as fh:
            fh.write(new)
        print("wrote docs/tiers.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
