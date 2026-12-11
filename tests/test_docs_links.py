"""The docs' links, anchors, pictures and arrtool commands resolve: every relative link and #anchor in README, AGENTS,
CONTRIBUTING, SECURITY and docs/*.md points at a file and a heading that exist (GitHub's slug rules), every picture
exists and every screenshot is used, and every `arrtool.py CMD --flag` the docs name is a real command and flag.
Run: python3 -m unittest discover -s tests -v"""
import argparse, glob, os, re, sys, unicodedata, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

FENCE = re.compile(r"^\s*(```|~~~)")
MD_LINK = re.compile(r"(!?)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
ATTR = re.compile(r"\b(href|src)=\"([^\"]+)\"")
SRCSET = re.compile(r"\bsrcset=\"([^\"]+)\"")
EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _files():
    top = [os.path.join(ROOT, n) for n in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md")]
    return [p for p in top + sorted(glob.glob(os.path.join(ROOT, "docs", "*.md"))) if os.path.exists(p)]


def _lines(path):
    """(line number, text) outside fenced code blocks, inline code taken out"""
    fenced = False
    with open(path, encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            if FENCE.match(line):
                fenced = not fenced
                continue
            if not fenced:
                yield i, re.sub(r"`[^`]*`", "", line)


def slug(heading):
    """GitHub's heading anchor: tags and link targets out, lower case, backticks and punctuation dropped (letters,
    digits, '-', '_' and spaces kept), spaces to '-'"""
    h = re.sub(r"<[^>]+>", "", heading)
    h = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", h).strip().lower().replace("`", "")
    out = "".join(c for c in h if c in "-_ " or unicodedata.category(c)[0] in "LN")
    return out.replace(" ", "-")


_ANCHORS = {}


def anchors(path):
    """every #anchor GitHub makes for a file: one per heading (a repeat gets -1, -2 …), plus <a name/id>"""
    if path not in _ANCHORS:
        seen, out, fenced = {}, set(), False
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if FENCE.match(line):
                    fenced = not fenced
                    continue
                if fenced:
                    continue
                m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
                if m:
                    s = slug(m.group(2))
                    n = seen.get(s, 0)
                    seen[s] = n + 1
                    out.add(s if n == 0 else f"{s}-{n}")
                out.update(re.findall(r"<a (?:name|id)=\"([^\"]+)\"", line))
        _ANCHORS[path] = out
    return _ANCHORS[path]


def check_target(src, url, problems, where, used_pictures=None, picture=False):
    if EXTERNAL.match(url) or url.startswith("//"):
        return
    path, _, frag = url.partition("#")
    target = os.path.normpath(os.path.join(os.path.dirname(src), path)) if path else src
    if picture and used_pictures is not None:
        used_pictures.add(target)
    if not os.path.exists(target):
        problems.append(f"{where}: {url} (no such file)")
    elif frag and target.endswith(".md") and frag not in anchors(target):
        problems.append(f"{where}: {url} (no such heading)")


def link_problems():
    """-> (problems, pictures used)"""
    problems, used = [], set()
    for f in _files():
        rel = os.path.relpath(f, ROOT)
        for i, line in _lines(f):
            where = f"{rel}:{i}"
            for m in MD_LINK.finditer(line):
                check_target(f, m.group(2), problems, where, used, picture=m.group(1) == "!" or
                             m.group(2).lower().endswith((".png", ".jpg", ".svg", ".gif")))
            for m in ATTR.finditer(line):
                check_target(f, m.group(2), problems, where, used, picture=m.group(1) == "src")
            for m in SRCSET.finditer(line):
                for part in m.group(1).split(","):
                    if part.strip():
                        check_target(f, part.split()[0], problems, where, used, picture=True)
    return problems, used


def arrtool_cli():
    """{command: its option strings}, "_global": the top-level ones, read from arrtool's own parser"""
    import arrtool
    got = {}

    class Stop(Exception):
        pass

    def capture(self, *a, **k):
        got["p"] = self
        raise Stop

    with mock.patch.object(argparse.ArgumentParser, "parse_args", capture):
        try:
            arrtool.main(["doctor"])
        except Stop:
            pass
    ap = got["p"]
    out = {"_global": {o for a in ap._actions for o in a.option_strings}}
    for a in ap._actions:
        if isinstance(a, argparse._SubParsersAction):
            for name, sp in a.choices.items():
                out[name] = {o for x in sp._actions for o in x.option_strings}
    return out


CMD_RX = re.compile(r"arrtool\.py\s+((?:--[\w-]+(?:[ =]\S+)?\s+)*)([a-z][\w-]*)([^`|\n;&]*)")
BARE_RX = re.compile(r"`([a-z][\w-]*)((?: --?[\w-]+(?:[ =][^`\s]+)?)+)`")


def cli_problems(cli):
    problems, mentioned = [], set()
    cmds = set(cli) - {"_global"}
    for f in _files():
        rel = os.path.relpath(f, ROOT)
        with open(f, encoding="utf-8") as fh:
            text = fh.read().splitlines()
        for i, line in enumerate(text, 1):
            for m in CMD_RX.finditer(line):
                cmd, rest = m.group(2), m.group(3)
                if cmd == "py":
                    continue
                if cmd not in cmds:
                    problems.append(f"{rel}:{i}: arrtool has no command {cmd!r}")
                    continue
                mentioned.add(cmd)
                for fl in re.findall(r"(?<![\w-])(--[a-z][\w-]*)", rest):
                    if fl not in cli[cmd] and fl not in cli["_global"] and fl != "--help":
                        problems.append(f"{rel}:{i}: {cmd} has no {fl}")
            for m in BARE_RX.finditer(line):
                cmd = m.group(1)
                if cmd in cmds:
                    mentioned.add(cmd)
                    for fl in re.findall(r"(--[a-z][\w-]*)", m.group(2)):
                        if fl not in cli[cmd] and fl not in cli["_global"]:
                            problems.append(f"{rel}:{i}: `{cmd}{m.group(2)}`: {cmd} has no {fl}")
            mentioned.update(c for c in re.findall(r"`([a-z][\w-]+)`", line) if c in cmds)
    return problems, cmds - mentioned


class DocsLinks(unittest.TestCase):
    def test_slug_follows_github(self):
        self.assertEqual(slug("Safe mode: the config was refused at start"), "safe-mode-the-config-was-refused-at-start")
        self.assertEqual(slug("4K and anime packs (opt in)"), "4k-and-anime-packs-opt-in")
        self.assertEqual(slug("Queue removal: the page's bulk button"), "queue-removal-the-pages-bulk-button")
        self.assertEqual(slug("Settings → `General`"), "settings--general")

    def test_relative_links_and_anchors_resolve(self):
        problems, _ = link_problems()
        self.assertEqual(problems, [])

    def test_every_screenshot_is_used(self):
        _, used = link_problems()
        unused = [os.path.relpath(p, ROOT) for p in sorted(glob.glob(os.path.join(ROOT, "docs", "screenshots", "*.png")))
                  if os.path.normpath(p) not in used]
        self.assertEqual(unused, [])

    def test_arrtool_commands_and_flags_in_the_docs_exist(self):
        cli = arrtool_cli()
        self.assertGreater(len(cli), 50)
        problems, _ = cli_problems(cli)
        self.assertEqual(problems, [])

    def test_every_command_is_in_the_command_reference(self):
        cli = arrtool_cli()
        with open(os.path.join(ROOT, "docs", "commands.md"), encoding="utf-8") as fh:
            ref = fh.read()
        missing = sorted(c for c in set(cli) - {"_global"} if f"`{c}" not in ref)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
