#!/usr/bin/env python3
"""Regression corpus: labelled release names from TRaSH Guides and Dictionarry, each tied to the one
regex in data/tiers.json that covers the same thing. tests/test_corpus.py checks that ours agrees.

  python3 tools/import_corpus.py trash          -> tests/corpus/trash.json (committed: the test names TRaSH
                                                   publishes with its MIT guide; see NOTICE)
  python3 tools/import_corpus.py dictionarry    -> tests/corpus/local/dictionarry.json (gitignored, never shipped:
                                                   the Dictionarry database repo has no LICENSE file)

Dev-time only, standard library only, network needed. Re-run when trash-watch or dict-watch report a regex change.
TRaSH's test names come from the regex101 page each custom format links (`trash_regex`), split by its "# MATCH" /
"# NO MATCH" headings; Dictionarry's from the `tests:` block of each regex pattern file."""
import datetime, io, json, os, re, sys, tarfile, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tests", "corpus")
UA = {"User-Agent": "optimizearr-corpus"}

# target names: regex:<key in tiers regex>, streaming:<name>, lq_title:<name>, list:<three_d|lq_title|obfuscated>
STREAMING = {"amzn": "AMZN", "atvp": "ATVP", "dsnp": "DSNP", "hbo": "HBO", "hmax": "HMAX", "max": "MAX",
             "hulu": "HULU", "it": "iT", "ma": "MA", "nf": "NF", "pcok": "PCOK", "pmtp": "PMTP", "stan": "STAN",
             "crav": "CRAV", "crit": "CRiT", "roku": "ROKU", "ip": "iP", "itvx": "ITVX", "now": "NOW", "aubc": "AUBC",
             "cbc": "CBC", "bcore": "BCORE", "strp": "STRP", "play": "PLAY", "fah": "FAH", "atv": "ATV", "imf": "IMF"}
TRASH = dict({"upscaled": "regex:ai_upscale", "3d": "list:three_d", "extras": "regex:extras",
              "lq-release-title": "list:lq_title", "obfuscated": "list:obfuscated", "x265": "regex:x265",
              "x264": "regex:x264", "av1": "regex:av1", "x266": "regex:vvc"},
             **{k: f"streaming:{v}" for k, v in STREAMING.items()})
RADARR_ONLY = {"3d", "extras"}     # built for Radarr only ("Bonus" is a common episode title)
DICT = {"3D": "list:three_d", "Upscaled": "regex:ai_upscale", "Extras": "regex:extras",
        "Amazon Prime": "streaming:AMZN", "Apple TV+": "streaming:ATVP", "Disney+": "streaming:DSNP",
        "HBO Max": "streaming:HMAX", "Max": "streaming:MAX", "Hulu": "streaming:HULU", "iTunes": "streaming:iT",
        "Movies Anywhere": "streaming:MA", "Netflix": "streaming:NF", "Peacock TV": "streaming:PCOK",
        "Paramount+": "streaming:PMTP", "Stan": "streaming:STAN", "Crave": "streaming:CRAV",
        "Criterion Channel": "streaming:CRiT", "Roku": "streaming:ROKU", "Mubi": "streaming:MUBI",
        "BBC iPlayer": "streaming:iP", "Now": "streaming:NOW", "Bravia Core": "streaming:BCORE",
        "x265": "regex:x265", "x264": "regex:x264", "AV1": "regex:av1", "VVC": "regex:vvc", "Xvid": "lq_title:XviD",
        "BEN THE MEN": "lq_title:BEN THE MEN", "SiCFoI": "lq_title:SicFoI", "CREATiVE24": "lq_title:CREATiVE24 title",
        "jennaortegaUHD": "lq_title:jennaortega"}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(2 * (i + 1))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(2 * (i + 1))
    return None


def _r101_json(raw):
    """regex101 answers JSON; an HTML error page (or anything else) is no test string, not a crash"""
    try:
        d = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return None
    return d if isinstance(d, dict) else None


def regex101(link):
    """-> test string of the newest version of a regex101 permalink ("latest" is not an API version)"""
    m = re.search(r"regex101\.com/r/([A-Za-z0-9]+)(?:/(\d+|latest))?", link or "")
    if not m:
        return None
    frag, ver = m.group(1), m.group(2)
    if ver and ver != "latest":
        d = _r101_json(get(f"https://regex101.com/api/regex/{frag}/{ver}") or b"")
    else:
        d, v = None, 1                       # walk the versions; keep the newest body (no second fetch)
        while v < 60:
            raw = get(f"https://regex101.com/api/regex/{frag}/{v}")
            if not raw:
                break
            d = _r101_json(raw) or d
            v += 1
    if not d:
        return None
    return "\n".join(t.get("value") or "" for t in d.get("testStrings") or [] if isinstance(t, dict)) or \
        d.get("testString")


def labelled(text):
    """'# MATCH' / '# NO MATCH' sections -> [(line, expected)]; lines before any heading are skipped"""
    out, cur = [], None
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s:
            continue
        if s.startswith("#"):
            h = s.lstrip("#").strip().upper()
            cur = False if re.search(r"\b(NO|NOT|DON'?T|SHOULD ?N'?T)\b", h) else True if "MATCH" in h else None
            continue
        if cur is not None:
            out.append((s, cur))
    return out


def cmd_trash():
    cases, seen = [], set()
    for app in ("radarr", "sonarr"):
        for f, target in TRASH.items():
            if app == "sonarr" and f in RADARR_ONLY:
                continue
            raw = get(f"https://raw.githubusercontent.com/TRaSH-Guides/Guides/master/docs/json/{app}/cf/{f}.json")
            if not raw:
                continue
            link = json.loads(raw).get("trash_regex")
            for t, exp in labelled(regex101(link)):
                if (target, t) not in seen:
                    seen.add((target, t))
                    cases.append({"target": target, "src": f"{app}/{f}", "t": t, "match": exp})
            print(f"  {app}/{f}: {link or 'no regex101 link'}")
    write(os.path.join(OUT, "trash.json"), "TRaSH Guides: the test names on the regex101 page each TRaSH custom "
          "format links (published by the TRaSH maintainers with their MIT guide; see NOTICE), labelled by its MATCH "
          "/ NO MATCH headings. Factual release names, used only as test input", cases)


_YAML_ESC = {"0": "\0", "a": "\a", "b": "\b", "t": "\t", "\t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r",
             "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\", "N": "\x85", "_": "\xa0", "L": "\u2028",
             "P": "\u2029"}


def _quote_end(v):
    """index of the quote that closes the quoted scalar v starts with, or -1 (not closed on this text)"""
    q, i = v[0], 1
    while i < len(v):
        if q == '"' and v[i] == "\\":
            i += 2
            continue
        if v[i] == q:
            if q == "'" and v[i + 1:i + 2] == "'":
                i += 2
                continue
            return i
        i += 1
    return -1


def _yaml_scalar(v):
    """one YAML flow scalar: single-quoted ('' is '), double-quoted (YAML escapes), or plain (a ' #' ends it)"""
    v = v.strip()
    if v[:1] in ("'", '"'):
        e = _quote_end(v)
        if e > 0:
            body = v[1:e]
            if v[0] == "'":
                return body.replace("''", "'")
            out, i = [], 0
            while i < len(body):
                ch = body[i]
                if ch != "\\" or i + 1 >= len(body):
                    out.append(ch)
                    i += 1
                    continue
                nx = body[i + 1]
                n = {"x": 2, "u": 4, "U": 8}.get(nx)
                if n and re.fullmatch(r"[0-9A-Fa-f]{%d}" % n, body[i + 2:i + 2 + n]):
                    out.append(chr(int(body[i + 2:i + 2 + n], 16)))
                    i += 2 + n
                else:
                    out.append(_YAML_ESC.get(nx, "\\" + nx))
                    i += 2
            return "".join(out)
    m = re.search(r"(^|\s)#", v)
    return v[:m.start()].rstrip() if m else v


def yaml_tests(text):
    """the `tests:` list of a Dictionarry pattern file -> [(input, expected)]; enough YAML for this one shape:
    list items at column 0 or indented under `tests:`, `input:` / `expected:` keys, values plain or quoted and
    folded over deeper-indented lines, `#` comments"""
    out, lines, i, cur, item_ind = [], text.splitlines(), 0, None, None
    while i < len(lines) and not re.match(r"^tests:\s*(#.*)?$", lines[i]):
        i += 1
    i += 1

    def flush():
        if cur and "input" in cur and "expected" in cur:
            out.append((cur["input"], cur["expected"]))

    while i < len(lines):
        ln = lines[i]
        body = ln.lstrip(" ")
        if not body or body.startswith("#"):
            i += 1
            continue
        ind = len(ln) - len(body)
        if body == "-" or body.startswith("- "):
            if item_ind is None:
                item_ind = ind
            if ind < item_ind:
                break
            if ind == item_ind:
                flush()
                cur = {}
                rest = body[1:].lstrip(" ")
                ind, body = len(ln) - len(rest), rest
        elif item_ind is None or ind <= item_ind:
            break                                # the next top-level key: the list is over
        m = re.match(r"^(expected|input):(?:\s+(.*))?$", body)
        if m and cur is not None:
            k, v = m.group(1), (m.group(2) or "").strip()
            if v[:1] in ("'", '"'):
                # a long quoted value folds over the next lines
                while _quote_end(v) < 0 and i + 1 < len(lines):
                    i += 1
                    v += " " + lines[i].strip()
            else:
                # so does a plain one: deeper-indented lines that are not a "key:" of their own
                while i + 1 < len(lines) and lines[i + 1].strip() and \
                        len(lines[i + 1]) - len(lines[i + 1].lstrip(" ")) > ind and \
                        not re.match(r"^\s*(-\s+)?[\w]+:(\s|$)", lines[i + 1]):
                    i += 1
                    v += " " + lines[i].strip()
            val = _yaml_scalar(v)
            cur[k] = val if k == "input" else val.strip().lower() == "true"
        i += 1
    flush()
    return out


def cmd_dictionarry():
    raw = get("https://codeload.github.com/Dictionarry-Hub/database/tar.gz/refs/heads/stable")
    if not raw:
        sys.exit("could not download Dictionarry's database")
    cases = []
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for mem in tar.getmembers():
            m = re.search(r"/regex_patterns/(.+)\.yml$", mem.name)
            if not (m and mem.isfile() and m.group(1) in DICT):
                continue
            text = tar.extractfile(mem).read().decode("utf-8", "replace")
            for t, exp in yaml_tests(text):
                cases.append({"target": DICT[m.group(1)], "src": m.group(1), "t": t, "match": exp})
    write(os.path.join(OUT, "local", "dictionarry.json"), "Dictionarry database (stable branch), regex pattern tests. "
          "Local only: the repo has no LICENSE file, so this file is gitignored and never committed or shipped", cases)


def write(path, about, cases):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump({"_about": about, "fetched": datetime.date.today().isoformat(), "cases": cases}, fh, indent=1,
                  ensure_ascii=False)
        fh.write("\n")
    print(f"{len(cases)} cases -> {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    which = sys.argv[1:] or ["trash"]
    for w in which:
        {"trash": cmd_trash, "dictionarry": cmd_dictionarry}[w]()
