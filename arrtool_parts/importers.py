# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= import: other tools' settings -> a proposal (read-only)
# `import --from TOOL FILE` reads another tool's config (Recyclarr, Configarr, the Huntarr family, Decluttarr,
# Cleanuparr, qbit_manage, Maintainerr, Janitorr) and prints the Optimizearr settings that match it: a proposal the
# owner stages on Settings → Import (the page's own staging, then plan → Apply on Changes) or pastes in. It writes
# nothing, calls nothing and stores nothing. Keys, passwords, tokens, user names and addresses in the file are dropped
# while it is read (their names are listed under DROPPED, never their values). Writer switches are never proposed.
IMPORT_SOURCES = ("recyclarr", "configarr", "huntarr", "newtarr", "neutarr", "rangarr", "upgradinatorr",
                  "decluttarr", "cleanuparr", "qbit_manage", "maintainerr", "janitorr")
IMPORT_MAX_BYTES = 1024 * 1024              # a YAML, JSON or .conf file
IMPORT_MAX_DB_BYTES = 8 * 1024 * 1024       # a Cleanuparr, Huntarr 9 or Huntarr2 settings database
SQLITE_MAGIC = b"SQLite format 3\x00"
# the blocks an import may propose (top level) and, per library, the keys
IMPORT_BLOCKS = ("sweep", "queue_clean", "qbit_writes", "quarantine", "leaving_soon")
IMPORT_INSTANCE_KEYS = ("quality_profiles", "quality_sizes", "keep_formats")
# keys an import never proposes anywhere: each turns a writer on, or is a list the owner alone fills (AGENTS.md rule 8)
IMPORT_NEVER = {"enabled", "apply", "allow_protected", "protected_libraries", "cleanup_enabled",
                "add_import_exclusion", "repair_quality", "repair_imports", "delete", "plex_promote", "mover_pause",
                "efficient_first", "remove_files_to_quarantine", "change_category", "trigger_after_upgrade",
                "replace_corrupt", "remove_from_client", "slow_blocklist", "low_score_real_groups", "remove_imported_fakes",
                "remove_left_behind", "own_score", "own_score_under"}
# the lists of what to leave alone: an import adds to the owner's own list and never replaces it, or a title, tag or
# tracker they protected would lose that without a word. "*" is any name. The lists that say what to pick
# (include_tags, genres_in, labels_in, strike_rules...) are not here: added to, they would pick more. favorites_users is:
# a favorite of one of these people keeps a title out of Leaving Soon, so a longer list keeps more
IMPORT_JOIN = (("sweep", "exclude_tags"), ("queue_clean", "ignore_clients"), ("queue_clean", "ignore", "*"),
               ("qbit_writes", "signals", "nohl_exclude_tags"), ("leaving_soon", "libraries", "*", "keep_tags"),
               ("leaving_soon", "libraries", "*", "genres_not_in"), ("leaving_soon", "libraries", "*", "labels_not_in"),
               ("leaving_soon", "libraries", "*", "favorites_users"))
# a field whose value is never read into the proposal: keys, passwords, tokens, user names, cookies, addresses
_IMPORT_SECRET_RX = re.compile(
    r"(^|[_\-. ])(api[_\-]?key|apikey|key|keys|password|passwd|pass|pwd|token|tokens|secret|secrets|cookie|cookies|"
    r"user|username|usernames|auth|authorization|credentials?|passkey|webhook|webhooks|discordwebhook|"
    r"notifiarrpassthroughwebhook|url|urls|base[_\-]?url|baseurl|host|hostname|api[_\-]?url|external[_\-]?url|"
    r"notify[_\-]?url|avatar[_\-]?url|trash[_\-]?guide[_\-]?url|recyclarr[_\-]?config[_\-]?url)\Z", re.I)
_IMPORT_URLISH = re.compile(r"^\s*[A-Za-z][A-Za-z0-9+.-]{1,15}://")


# a secret word anywhere in a name (after camelCase is split): radarrApiKey, plexToken, qbitPassword, clientSecret…
_IMPORT_SECRET_ANY = re.compile(r"password|passwd|passkey|(^|_)pass(_|\Z)|token|secret|api_?key|cookie|credential|webhook|"
                                r"private_?key|(^|_)auth(_|\Z)|session_?id", re.I)
_IMPORT_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def import_joins(path):
    """is the setting at this path (its keys, from the block down) a list an import adds to (IMPORT_JOIN)?"""
    return any(len(path) == len(p) and all(b in ("*", a) for a, b in zip(path, p)) for p in IMPORT_JOIN)


def import_own_list(cur, path):
    """the owner's list at this path as it counts today: a missing keep_tags is its default, an empty one is empty"""
    if cur is None and path[-1] == "keep_tags":
        return list(LS_KEEP_TAGS)
    return list(cur) if isinstance(cur, list) else [cur] if isinstance(cur, str) and cur.strip() else []


def import_joined(own, new):
    """own with new's names added: compared as the tool compares them (any case), each once, own spelling and order"""
    out, seen = list(own), {str(x).strip().lower() for x in own}
    for x in new:
        if str(x).strip().lower() not in seen:
            seen.add(str(x).strip().lower())
            out.append(x)
    return out


def import_secret_key(k):
    """a field name that may hold a key, password, token, user name, cookie or address: its value is never read.
    camelCase counts like snake_case (case-insensitive), and a secret word anywhere in the name counts"""
    k = str(k).strip()
    k2 = _IMPORT_CAMEL.sub("_", k).replace("-", "_").replace(".", "_").replace(" ", "_")
    return bool(_IMPORT_SECRET_RX.search(k) or _IMPORT_SECRET_RX.search(k2) or _IMPORT_SECRET_ANY.search(k2))


def import_safe_value(v):
    """a couldn't-map row's value: only a plain number or yes/no is kept (a string that maps nowhere has no reason
    to be copied, and may be a credential under a name no rule knows)"""
    return v if isinstance(v, (bool, int, float)) else None


class YamlError(ValueError):
    pass


class _Dropped:
    """a value read under a secret tag (!secret, !env_var, !ENV, !file): never kept"""
    def __repr__(self):
        return "<dropped>"


DROPPED = _Dropped()
YAML_SECRET_TAGS = {"!secret", "!env_var", "!env", "!ENV", "!file", "!include"}
_YAML_INT = re.compile(r"^[-+]?(0|[1-9][0-9_]*)\Z")
_YAML_HEX = re.compile(r"^0x[0-9a-fA-F]+\Z")
_YAML_FLOAT = re.compile(r"^[-+]?(\d[\d_]*\.\d*|\.\d+|\d[\d_]*)([eE][-+]?\d+)?\Z")
YAML_MAX_DEPTH = 64
YAML_MAX_NODES = 200000


def yaml_load(text, dropped=None):
    """A small, restricted YAML reader (Python's standard library has none): block mappings and lists, flow [..] and
    {..}, plain, single- and double-quoted scalars, | and > blocks, comments. Anchors, aliases and merge keys are
    refused with a clear message, as are several documents in one file. !secret / !env_var / !ENV / !file values are
    recognized and dropped; so is every field _IMPORT_SECRET_RX names and every address (scheme://...), each listed
    in `dropped` by its path. Raises YamlError (with the line) on anything else it can't read."""
    return _Yaml(text, dropped if dropped is not None else []).load()


class _Yaml:
    def __init__(self, text, dropped):
        if text.startswith("﻿"):
            text = text[1:]
        self.raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.dropped, self.nodes = dropped, 0

    # ---- lines
    def err(self, i, msg):
        raise YamlError(f"line {i + 1}: {msg}")

    @staticmethod
    def _scan(s):
        """walk a line outside quotes: yields (index, char) of every character not inside a quoted string. A quote
        opens only where a value can start (after a space or one of : - [ { ,); '' and \\" stay inside"""
        q, prev, j, n = None, " ", 0, len(s)
        while j < n:
            ch = s[j]
            if q:
                if q == '"' and ch == "\\":
                    j += 2
                    continue
                if ch == q:
                    if q == "'" and j + 1 < n and s[j + 1] == "'":
                        j += 2
                        continue
                    q, prev = None, ch
            elif ch in "'\"" and (prev in " \t" or prev in ":-[{,"):
                q = ch
            else:
                yield j, ch
                prev = ch
            j += 1

    @classmethod
    def strip_comment(cls, s):
        """the line without its comment: a # at the start or after a space, outside quotes"""
        for j, ch in cls._scan(s):
            if ch == "#" and (j == 0 or s[j - 1] in " \t"):
                return s[:j].rstrip()
        return s.rstrip()

    def sig(self, i):
        """the next significant line from i: (index, indent, text) or None"""
        while i < len(self.raw):
            line = self.raw[i]
            body = self.strip_comment(line)
            if body.strip():
                lead = len(body) - len(body.lstrip(" "))
                if body[lead:lead + 1] == "\t" or "\t" in line[:lead]:
                    self.err(i, "a tab in the indentation (YAML indents with spaces)")
                t = body[lead:]
                if t.startswith("%"):
                    i += 1
                    continue
                return i, lead, t
            i += 1
        return None

    def load(self):
        s = self.sig(0)
        if s is None:
            return None
        i = s[0]
        if s[2] == "---" or s[2].startswith("--- "):
            rest = s[2][3:].strip()
            if rest:
                self.err(i, "a value on the --- line is not supported: put it on the next line")
            i += 1
        s = self.sig(i)
        if s is None:
            return None
        v, i = self.node(s[0], s[1], [], 0)
        s = self.sig(i)
        if s is not None:
            if s[2] in ("---", "...") or s[2].startswith("--- "):
                t = self.sig(s[0] + 1)
                if t is None:
                    return v
                self.err(s[0], "several YAML documents in one file: import one document at a time")
            self.err(s[0], f"unexpected text at indent {s[1]}")
        return v

    # ---- nodes
    def count(self, i):
        self.nodes += 1
        if self.nodes > YAML_MAX_NODES:
            self.err(i, f"more than {YAML_MAX_NODES} values: not a settings file")

    def node(self, i, indent, path, depth):
        if depth > YAML_MAX_DEPTH:
            self.err(i, "nested too deeply")
        s = self.sig(i)
        i, ind, t = s
        if t == "-" or t.startswith("- "):
            return self.seq(i, ind, path, depth)
        if self.split_key(t, i) is not None:
            return self.mapping(i, ind, path, depth)
        v, j = self.inline(t, i, ind, path, depth)
        return v, j

    def split_key(self, t, i):
        """'key: rest' -> (key, rest); None when the text is not a mapping entry"""
        if t.startswith(("&", "*")):
            self.err(i, "anchors and aliases (&name, *name) are not supported: write the values out")
        if t.startswith("? "):
            self.err(i, "complex keys (? ) are not supported")
        if t[:1] in "\"'":
            q = t[0]
            j = 1
            while j < len(t):
                if t[j] == q:
                    if q == "'" and t[j + 1:j + 2] == "'":
                        j += 2
                        continue
                    if q == '"' and t[j - 1] == "\\":
                        j += 1
                        continue
                    break
                j += 1
            after = t[j + 1:].lstrip()
            if after.startswith(":") and (len(after) == 1 or after[1] == " "):
                key, _ = self.quoted(t[:j + 1], i)
                return key, after[1:].strip()
            return None
        if t[:1] in "[{|>!%@`":
            return None
        m = re.match(r"^([^#]*?):(?:\s+(.*)|)\Z", t)
        if not m or not m.group(1).strip():
            return None
        key = m.group(1).strip()
        if key == "<<":
            self.err(i, "merge keys (<<) are not supported: write the values out")
        return self.scalar(key, i), (m.group(2) or "").strip()

    def mapping(self, i, indent, path, depth):
        out = collections.OrderedDict()
        while True:
            s = self.sig(i)
            if s is None or s[1] < indent:
                return out, (s[0] if s else len(self.raw))
            j, ind, t = s
            if ind > indent:
                self.err(j, f"unexpected indent ({ind} spaces, the block above uses {indent})")
            if t == "-" or t.startswith("- ") or t in ("---", "...") or t.startswith("--- "):
                return out, j
            kv = self.split_key(t, j)
            if kv is None:
                self.err(j, "expected 'key: value'")
            key, rest = kv
            self.count(j)
            k = str(key) if not isinstance(key, str) else key
            if key in out or k in out:
                self.err(j, f"the key {k!r} appears twice")
            sub = path + [k]
            if rest:
                v, nxt = self.inline(rest, j, ind, sub, depth)
            else:
                n = self.sig(j + 1)
                if n is not None and (n[1] > ind or (n[1] == ind and (n[2] == "-" or n[2].startswith("- ")))):
                    v, nxt = self.node(n[0], n[1], sub, depth + 1)
                else:
                    v, nxt = None, j + 1
            i = nxt
            if import_secret_key(k) or v is DROPPED or (isinstance(v, str) and _IMPORT_URLISH.match(v)):
                if v is not None and v != "":
                    self.dropped.append(".".join(sub))
                continue
            out[k] = v

    def seq(self, i, indent, path, depth):
        out = []
        while True:
            s = self.sig(i)
            if s is None or s[1] < indent:
                return out, (s[0] if s else len(self.raw))
            j, ind, t = s
            if ind > indent:
                self.err(j, f"unexpected indent ({ind} spaces, the list above uses {indent})")
            if not (t == "-" or t.startswith("- ")):
                return out, j
            self.count(j)
            sub = path + [str(len(out))]
            content = t[1:].lstrip(" ")
            if not content:
                n = self.sig(j + 1)
                if n is not None and n[1] > ind:
                    v, nxt = self.node(n[0], n[1], sub, depth + 1)
                else:
                    v, nxt = None, j + 1
            else:
                off = ind + (len(t) - len(content))
                if content == "-" or content.startswith("- ") or self.split_key(content, j) is not None:
                    # "- key: value" (or "- - x"): the item is a block that starts on this line, at this column
                    saved = self.raw[j]
                    self.raw[j] = " " * off + content
                    try:
                        v, nxt = self.node(j, off, sub, depth + 1)
                    finally:
                        self.raw[j] = saved
                else:
                    v, nxt = self.inline(content, j, ind, sub, depth)
            if v is DROPPED or (isinstance(v, str) and _IMPORT_URLISH.match(v)):
                self.dropped.append(".".join(sub))
            else:
                out.append(v)
            i = nxt

    def inline(self, t, i, indent, path, depth):
        """a value that starts on line i: -> (value, next line index)"""
        if t.startswith("&") or t.startswith("*"):
            self.err(i, "anchors and aliases (&name, *name) are not supported: write the values out")
        if t.startswith("!"):
            tag, _, rest = t.partition(" ")
            rest = rest.strip()
            if tag in YAML_SECRET_TAGS:
                return DROPPED, i + 1
            if tag in ("!!str", "!!int", "!!float", "!!bool", "!!null"):
                v, nxt = self.inline(rest, i, indent, path, depth) if rest else (None, i + 1)
                try:
                    v = {"!!str": lambda x: "" if x is None else str(x), "!!int": int, "!!float": float,
                         "!!bool": lambda x: x if isinstance(x, bool) else str(x).lower() == "true",
                         "!!null": lambda x: None}[tag](v)
                except (TypeError, ValueError):
                    self.err(i, f"{tag}: the value is not a {tag[2:]}")
                return v, nxt
            self.err(i, f"the tag {tag[:30]} is not supported")
        if t[:1] in "|>":
            return self.block_scalar(t, i, indent)
        if t[:1] in "[{":
            text, nxt = t, i + 1
            while not self.balanced(text):
                if nxt >= len(self.raw):
                    self.err(i, "a [ or { that never closes")
                text += " " + self.strip_comment(self.raw[nxt]).strip()
                nxt += 1
            v, pos = self.flow(text, 0, i, path, depth)
            if text[pos:].strip():
                self.err(i, "unexpected text after the closing bracket")
            return v, nxt
        if t[:1] in "\"'":
            v, used = self.quoted_span(t, i)
            if t[used:].strip():
                self.err(i, "unexpected text after the quoted value")
            return v, i + 1
        # a plain scalar may run on over more-indented lines
        parts, nxt = [t], i + 1
        while True:
            n = self.sig(nxt)
            if n is None or n[1] <= indent or n[2].startswith("- ") or self.split_key(n[2], n[0]) is not None:
                break
            parts.append(n[2])
            nxt = n[0] + 1
        return self.scalar(" ".join(parts), i), nxt

    def block_scalar(self, t, i, indent):
        m = re.match(r"^([|>])([+-]?)(\d?)([+-]?)\s*\Z", t)
        if not m:
            self.err(i, "a block scalar header (| or >) this reader doesn't know")
        style, chomp = m.group(1), m.group(2) or m.group(4)
        lines, j, block_ind = [], i + 1, None
        while j < len(self.raw):
            line = self.raw[j]
            if line.strip() == "":
                lines.append("")
                j += 1
                continue
            lead = len(line) - len(line.lstrip(" "))
            if block_ind is None:
                if lead <= indent:
                    break
                block_ind = int(m.group(3)) + indent if m.group(3) else lead
            if lead < block_ind:
                break
            lines.append(line[block_ind:])
            j += 1
        while lines and lines[-1] == "" and chomp != "+":
            lines.pop()
        if style == "|":
            text = "\n".join(lines)
        else:
            text = re.sub(r"(?<!\n)\n(?!\n)", " ", "\n".join(lines))
        if chomp != "-" and text:
            text += "\n"
        return text, j

    @staticmethod
    def balanced(s):
        depth = 0
        for _, ch in _Yaml._scan(s):
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
        return depth <= 0

    def flow(self, s, pos, i, path, depth):
        if depth > YAML_MAX_DEPTH:
            self.err(i, "nested too deeply")
        n = len(s)

        def ws(p):
            while p < n and s[p] in " \t":
                p += 1
            return p
        pos = ws(pos)
        if pos >= n:
            self.err(i, "a value is missing inside [ ] or { }")
        ch = s[pos]
        if ch in "&*":
            self.err(i, "anchors and aliases (&name, *name) are not supported: write the values out")
        if ch == "[":
            out, pos = [], ws(pos + 1)
            while True:
                if pos < n and s[pos] == "]":
                    return out, pos + 1
                self.count(i)
                v, pos = self.flow(s, pos, i, path + [str(len(out))], depth + 1)
                if v is DROPPED or (isinstance(v, str) and _IMPORT_URLISH.match(v)):
                    self.dropped.append(".".join(path + [str(len(out))]))
                else:
                    out.append(v)
                pos = ws(pos)
                if pos < n and s[pos] == ",":
                    pos = ws(pos + 1)
                    continue
                if pos < n and s[pos] == "]":
                    return out, pos + 1
                self.err(i, "expected , or ] in a [ ] list")
        if ch == "{":
            out, pos = collections.OrderedDict(), ws(pos + 1)
            while True:
                if pos < n and s[pos] == "}":
                    return out, pos + 1
                self.count(i)
                if s[pos] in "\"'":
                    key, used = self.quoted_span(s[pos:], i)
                    pos += used
                else:
                    m = re.compile(r"([^,:{}\[\]]+?)\s*(?=:(\s|,|}|\Z))").match(s, pos)
                    if not m:
                        self.err(i, "expected key: value in a { } map")
                    key, pos = self.scalar(m.group(1).strip(), i), m.end()
                pos = ws(pos)
                if pos >= n or s[pos] != ":":
                    self.err(i, "expected : after a key in a { } map")
                pos = ws(pos + 1)
                k = str(key)
                if k in out:
                    self.err(i, f"the key {k!r} appears twice")
                if pos < n and s[pos] in ",}":
                    v = None
                else:
                    v, pos = self.flow(s, pos, i, path + [k], depth + 1)
                if import_secret_key(k) or v is DROPPED or (isinstance(v, str) and _IMPORT_URLISH.match(v)):
                    if v is not None and v != "":
                        self.dropped.append(".".join(path + [k]))
                else:
                    out[k] = v
                pos = ws(pos)
                if pos < n and s[pos] == ",":
                    pos = ws(pos + 1)
                    continue
                if pos < n and s[pos] == "}":
                    return out, pos + 1
                self.err(i, "expected , or } in a { } map")
        if ch in "\"'":
            v, used = self.quoted_span(s[pos:], i)
            return v, pos + used
        if ch == "!":
            m = re.compile(r"!\S+").match(s, pos)
            tag = m.group(0)
            if tag in YAML_SECRET_TAGS:
                q = re.compile(r"[^,\]}]*").match(s, m.end())
                return DROPPED, q.end()
            self.err(i, f"the tag {tag[:30]} is not supported")
        m = re.compile(r"[^,\]}]*").match(s, pos)
        return self.scalar(m.group(0).strip(), i), m.end()

    def quoted_span(self, t, i):
        """a quoted scalar at the start of t -> (value, characters used)"""
        q, j = t[0], 1
        while j < len(t):
            if t[j] == q:
                if q == "'" and t[j + 1:j + 2] == "'":
                    j += 2
                    continue
                if q == '"':
                    bs = 0
                    k = j - 1
                    while k > 0 and t[k] == "\\":
                        bs += 1
                        k -= 1
                    if bs % 2:
                        j += 1
                        continue
                v, _ = self.quoted(t[:j + 1], i)
                return v, j + 1
            j += 1
        self.err(i, "a quote that never closes (a quoted value over several lines is not supported)")

    def quoted(self, t, i):
        body = t[1:-1]
        if t[0] == "'":
            return body.replace("''", "'"), len(t)
        out, j = [], 0
        esc = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "/": "/", "0": "\0", " ": " ", "e": "\x1b",
               "a": "\a", "b": "\b"}
        while j < len(body):
            c = body[j]
            if c == "\\" and j + 1 < len(body):
                n = body[j + 1]
                if n in esc:
                    out.append(esc[n])
                    j += 2
                    continue
                if n in "xuU":
                    size = {"x": 2, "u": 4, "U": 8}[n]
                    hx = body[j + 2:j + 2 + size]
                    if not re.match(r"^[0-9a-fA-F]+\Z", hx) or len(hx) != size:
                        self.err(i, "a bad \\x / \\u escape")
                    out.append(chr(int(hx, 16)))
                    j += 2 + size
                    continue
                self.err(i, f"an unknown escape \\{n}")
            out.append(c)
            j += 1
        return "".join(out), len(t)

    def scalar(self, s, i):
        if s[:1] in "\"'" and len(s) >= 2 and s[-1] == s[0]:
            return self.quoted(s, i)[0]
        if s in ("", "~") or s.lower() == "null":
            return None
        if s.lower() == "true":
            return True
        if s.lower() == "false":
            return False
        if (_YAML_INT.match(s) or _YAML_HEX.match(s)) and len(s) <= 100:     # longer: a string (int() refuses it)
            return int(s.replace("_", "")) if _YAML_INT.match(s) else int(s, 16)
        if _YAML_FLOAT.match(s) and any(c in s for c in ".eE"):
            try:
                return float(s.replace("_", ""))
            except ValueError:
                pass
        if s.lower() in (".inf", "+.inf"):
            return float("inf")
        if s.lower() == "-.inf":
            return float("-inf")
        return s


def import_drop_walk(obj, dropped, path=()):
    """the same secret and address rule as the YAML reader, for JSON and database values: -> a copy without them"""
    if isinstance(obj, dict):
        out = collections.OrderedDict()
        for k, v in obj.items():
            p = path + (str(k),)
            if import_secret_key(k) or (isinstance(v, str) and _IMPORT_URLISH.match(v)):
                if v not in (None, "", [], {}):
                    dropped.append(".".join(p))
                continue
            out[k] = import_drop_walk(v, dropped, p)
        return out
    if isinstance(obj, list):
        out = []
        for n, v in enumerate(obj):
            if isinstance(v, str) and _IMPORT_URLISH.match(v):
                dropped.append(".".join(path + (str(n),)))
                continue
            out.append(import_drop_walk(v, dropped, path + (str(n),)))
        return out
    return obj


# ---- the result
class ImportResult:
    """what an importer found: the proposal (top-level blocks and per-library keys this version knows), the rows that
    explain it, what can't be mapped, what was dropped, and warnings"""
    def __init__(self, source, model):
        self.source, self.model = source, model
        self.blocks, self.instances = collections.OrderedDict(), collections.OrderedDict()
        self.mapped, self.unmapped, self.warnings, self.dropped = [], [], [], []
        self.blockers = []

    @staticmethod
    def _known(where, key):
        """does this version know `key` inside `where` (a dotted block path)?"""
        if where == "sweep":
            return key in KNOWN_SWEEP_KEYS
        if where == "queue_clean":
            return key in QUEUE_CLEAN_DEFAULTS
        if where == "queue_clean.categories":
            return key in QUEUE_CLEAN_DEFAULTS["categories"]
        if where == "queue_clean.ignore":
            return key in QUEUE_IGNORE_KEYS
        if where == "queue_clean.strikes":
            return key == "default" or key in QUEUE_CATEGORIES
        if where == "qbit_writes":
            return key in QBIT_WRITES_DEFAULTS
        if where == "qbit_writes.signals":
            return key in SIGNALS_DEFAULTS
        if where == "qbit_writes.category_moves":
            return key in CATEGORY_MOVES_DEFAULTS
        if where == "quarantine":
            return key in QUARANTINE_DEFAULTS
        if where == "leaving_soon":
            return key in LEAVING_SOON_KEYS
        if where.startswith("leaving_soon.libraries."):
            return key in LEAVING_SOON_LIB_KEYS
        return False

    def put(self, where, key, value, frm, note=""):
        """propose where.key = value (where: "sweep", "queue_clean.categories", "leaving_soon.libraries.<lib>")"""
        if key in IMPORT_NEVER:
            raise AssertionError(f"an importer proposed the writer switch {where}.{key}")
        if where == "sweep" and key == "lanes" and isinstance(value, dict) and set(value) & {*FIX_LANES, OWN_SCORE}:
            # a fix lane (or own_score) from 0 to above 0 turns a writer on (AGENTS.md rule 8): the owner sets it on Schedule
            raise AssertionError("an importer proposed a fix lane, sweep.lanes."
                                 f"{sorted(set(value) & {*FIX_LANES, OWN_SCORE})[0]}")
        to = f"{where}.{key}"
        if not self._known(where, key):
            raise AssertionError(f"an importer proposed {to}, a key this version doesn't know")
        if where == "sweep" and key == "lanes" and any((v or 0) > SWEEP_LANE_MAX for v in value.values()):
            # the config check refuses more, and the whole sweep block with it
            value = collections.OrderedDict((k, min(v, SWEEP_LANE_MAX) if v else v) for k, v in value.items())
            note += f". Cut to {SWEEP_LANE_MAX} a day, the most a lane takes"
        parts = where.split(".")
        d = self.blocks
        for p in parts:
            d = d.setdefault(p, collections.OrderedDict())
        d[key] = value
        self.mapped.append({"from": frm, "to": to, "value": value, "note": note})

    def put_inst(self, inst, key, sub, value, frm, note=""):
        """propose instances.<inst>.<key> (quality_profiles / quality_sizes: sub is the entry's name; keep_formats:
        sub None, value a name to add)"""
        assert key in IMPORT_INSTANCE_KEYS
        ic = self.instances.setdefault(inst, collections.OrderedDict())
        if key == "keep_formats":
            lst = ic.setdefault(key, [])
            if value not in lst:
                lst.append(value)
            to = f"instances.{inst}.keep_formats"
        else:
            ic.setdefault(key, collections.OrderedDict())[sub] = value
            to = f"instances.{inst}.{key}.{sub}"
        self.mapped.append({"from": frm, "to": to, "value": value, "note": note})

    def miss(self, frm, why, value=None):
        self.unmapped.append({"from": frm, "value": import_safe_value(value), "why": why})

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def as_json(self):
        return collections.OrderedDict([
            ("source", self.source),
            ("proposal", collections.OrderedDict([("blocks", self.blocks), ("instances", self.instances)])),
            ("mapped", self.mapped), ("unmapped", self.unmapped),
            ("dropped", sorted(set(self.dropped))), ("warnings", self.warnings), ("blockers", self.blockers)])


def import_target(model, app, want=None):
    """the library an import for this app goes to -> (name or None, why not). want: a name the owner gave, or the
    source's own instance name (used when it is a library of this app)"""
    insts = model.c.get("instances") or {}
    if want and want in insts and (insts[want] or {}).get("app") == app:
        if insts[want].get("mode") == "protect":
            return None, f"{want} is protected (Read only): nothing is staged for it"
        return want, ""
    ok = [n for n, c in insts.items() if isinstance(c, dict) and c.get("app") == app and c.get("mode") != "protect"]
    if not ok:
        return None, f"no {APP_LABEL.get(app, app)} library in this config that may be written (not protected)"
    prim = [n for n in ok if insts[n].get("primary")]
    if len(ok) == 1:
        return ok[0], ""
    if len(prim) == 1:
        return prim[0], ""
    return None, f"several {APP_LABEL.get(app, app)} libraries ({', '.join(ok)}): pick one"


def _imp_num(v, lo=None, hi=None):
    """a plain number in range, or None"""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            v = float(str(v).strip()[:64])
        except (TypeError, ValueError):
            return None
        if math.isfinite(v) and v == int(v):
            v = int(v)
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        return None
    return v


def _imp_days(v):
    """'14d', '2w', '36h', '30' (days), 30 -> whole days (at least 1), or None"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return max(1, int(math.ceil(v))) if v > 0 else None
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([dwhm]?)\s*\Z", str(v or ""), re.I)
    if not m:
        return None
    n, u = float(m.group(1)), m.group(2).lower()
    days = {"": n, "d": n, "w": n * 7, "h": n / 24, "m": n / 1440}[u]
    return max(1, int(math.ceil(days))) if days > 0 else None


def _imp_size_gb(v):
    """'50GB', '700 MB', '1.5TB' -> GB, or None"""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]i?B?)?\s*\Z", str(v or ""), re.I)
    if not m:
        return None
    n = float(m.group(1))
    u = (m.group(2) or "GB").upper()[0]
    gb = {"K": n / 1e6, "M": n / 1e3, "G": n, "T": n * 1e3}[u]
    return round(gb, 2) if gb else None


def _imp_kbps(v):
    """'100KB', '1 MB', 100 (KB/s) -> KB/s, or None"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v if v > 0 else None
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([KMG]i?B?)?(/s)?\s*\Z", str(v or ""), re.I)
    if not m:
        return None
    n = float(m.group(1))
    u = (m.group(2) or "KB").upper()[0]
    k = {"K": n, "M": n * 1000, "G": n * 1e6}[u]
    return int(k) if k == int(k) else k


def _imp_hhmm(v):
    m = re.match(r"^\s*(\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?\s*\Z", str(v or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _imp_invert_window(win):
    """an 'allowed' window 'HH:MM-HH:MM' -> the quiet hours outside it, or None"""
    m = re.match(r"^\s*(\S+)\s*-\s*(\S+)\s*\Z", str(win or ""))
    if not m:
        return None
    a, b = _imp_hhmm(m.group(1)), _imp_hhmm(m.group(2))
    if not a or not b or a == b:
        return None
    return f"{b}-{a}"


def _imp_left(res, obj, used, prefix, why="no setting here does the same"):
    """every key of obj not in `used` -> a couldn't-map row"""
    if not isinstance(obj, dict):
        return
    for k, v in obj.items():
        if k not in used and not str(k).startswith("_"):
            res.miss(f"{prefix}{k}", why, v if not isinstance(v, (dict, list)) else None)


# ---- Recyclarr and Configarr
def import_recyclarr(res, obj, opts):
    """Recyclarr (and Configarr, the same shape): quality_profiles, quality_definition and custom_formats per
    Radarr/Sonarr instance. TRaSH ids resolve from the vendored data/trash-ids.json"""
    if not isinstance(obj, dict):
        raise Abort("this is not a Recyclarr/Configarr config: the top level is not a map")
    trash = import_trash_ids()
    cleanup = set(res.model.d.get("cleanup_delete") or [])
    handled = {"radarr", "sonarr"}
    for app in ("radarr", "sonarr"):
        block = obj.get(app)
        if block is None:
            continue
        if not isinstance(block, dict):
            res.miss(app, "not a map of instances")
            continue
        if obj.get(f"{app}Enabled") is False:                  # Configarr's switch for a whole app
            res.miss(app, f"{app}Enabled is false in the file: skipped")
            continue
        pick, goes = getattr(opts, f"{app}_library", None), collections.OrderedDict()
        for src, inst in block.items():
            if not isinstance(inst, dict):
                res.miss(f"{app}.{src}", "not a map of settings")
                continue
            if inst.get("enabled") is False:
                res.miss(f"{app}.{src}", "this instance is off in the file: skipped")
                continue
            target, why = import_target(res.model, app, pick or src)
            if not target:
                res.miss(f"{app}.{src}", why)
                continue
            goes.setdefault(target, []).append(src)
        for target, srcs in goes.items():
            # two instances for one library: the one with its name is it, else the owner says which (never the last one)
            one = [s for s in srcs if s == target] or srcs
            for src in srcs:
                if len(one) > 1 or src != one[0]:
                    res.miss(f"{app}.{src}", f"{' and '.join(map(str, srcs))} would all go to {target}: "
                             + ("nothing was taken from them. Import a copy of the file that has only the one you want"
                                if len(one) > 1 else f"only the one named {target} was taken"))
            if len(one) > 1:
                res.warn(f"{len(srcs)} {APP_LABEL[app]} instances in the file would go to {target}, so none was taken: "
                         "say which one by importing a copy of the file with only that one.")
                continue
            _recyclarr_instance(res, app, target, f"{app}.{one[0]}.", block[one[0]], trash, cleanup)
    for k in ("lidarr", "readarr", "whisparr"):
        if obj.get(k):
            handled.add(k)
            res.miss(k, f"{k.capitalize()} is only read by Optimizearr (AGENTS.md): nothing to import")
    if res.source == "configarr":
        for k in ("trashGuideUrl", "recyclarrConfigUrl", "trashRevision", "recyclarrRevision"):
            handled.add(k)
        for k in ("customFormatDefinitions", "localCustomFormatsPath", "localConfigTemplatesPath"):
            if obj.get(k):
                handled.add(k)
                res.miss(k, "your own custom formats: add them under the library's custom_formats by hand "
                            "(docs/profiles.md); this tool never copies format conditions from a file")
    _imp_left(res, obj, handled | {"secrets", "radarrEnabled", "sonarrEnabled"}, "", "not a Radarr/Sonarr setting")


def _recyclarr_instance(res, app, target, pre, inst, trash, cleanup):
    used = {"quality_definition", "quality_profiles", "custom_formats", "media_naming", "custom_format_groups",
            "delete_old_custom_formats", "replace_existing_custom_formats", "delete_unmanaged_custom_formats",
            "include", "quality_profile", "score_set", "enabled"}
    qd = inst.get("quality_definition")
    if isinstance(qd, dict):
        qs = qd.get("qualities")
        preset = (trash.get("sizes") or {}).get(app, {}).get(str(qd.get("type") or ""))
        sizes, frm = collections.OrderedDict(), {}
        for name, v in (preset or {}).items():
            sizes[name] = collections.OrderedDict(zip(("min", "preferred", "max"), v))
        for q in qs if isinstance(qs, list) else []:        # laid over the type's own sizes, as Recyclarr does
            if not isinstance(q, dict) or not q.get("name"):
                continue
            name = str(q["name"])[:60]
            at = f"{pre}quality_definition.qualities.{q['name']}"
            val = collections.OrderedDict(sizes.get(name) or {})
            for f in ("min", "preferred", "max"):
                if f in q:
                    n = _imp_num(q[f], 0)
                    if n is None and q[f] is not None and str(q[f]).lower() != "unlimited":
                        res.miss(f"{at}.{f}", "not a size (a number, or unlimited)")
                        continue
                    val[f], frm[name] = n, at
            if val:
                sizes[name] = val
        for name, val in sizes.items():
            res.put_inst(target, "quality_sizes", name, val, frm.get(name) or f"{pre}quality_definition.type {qd.get('type')}",
                         "" if name in frm else "TRaSH's sizes for this type (vendored in data/trash-ids.json)")
        if not preset and qd.get("type"):
            res.miss(f"{pre}quality_definition.type", "not a TRaSH size type this version knows", qd.get("type"))
        if qd.get("preferred_ratio") is not None:
            res.miss(f"{pre}quality_definition.preferred_ratio", "set preferred per quality instead (the sizes above "
                     "carry TRaSH's own preferred values)", qd.get("preferred_ratio"))
    for k in ("delete_old_custom_formats", "replace_existing_custom_formats", "delete_unmanaged_custom_formats"):
        if inst.get(k) is True:
            res.warn(f"{pre}{k} is on: that tool deletes or rewrites formats it doesn't manage, Optimizearr's among "
                     "them. Turn it off (or stop that tool) before you apply.")
    if inst.get("media_naming"):
        res.miss(f"{pre}media_naming", "naming: Optimizearr's naming fix (rename-plan, rename-apply --set-format) "
                 "puts group and codec in the file name; TRaSH's names are not copied")
    if inst.get("custom_format_groups"):
        res.miss(f"{pre}custom_format_groups", "format groups: no counterpart; the formats Optimizearr doesn't manage "
                 "stay in Radarr/Sonarr as they are")
    if inst.get("include"):
        res.miss(f"{pre}include", "templates and includes are not followed: run `recyclarr config create "
                 "--template ...` to write them out, then import that file")
    tp = (trash.get("profiles") or {}).get(app, {})
    for n, p in enumerate(inst.get("quality_profiles") or []):
        if not isinstance(p, dict):
            continue
        _recyclarr_profile(res, app, target, f"{pre}quality_profiles.{n}", p, tp)
    tcf = (trash.get("cf") or {}).get(app, {})
    managed, job = set(), {}            # job: {a name of theirs: the format of ours that does its job}
    try:
        R = Builder(res.model, target).build()
        managed = set(R.get("cfs") or {}) | set(R.get("managed_extra") or ())
        job = {a: t for t, v in R["adopt"].items() for a in v}
    except (Abort, Exception):          # a library that doesn't build: every name is "left alone"
        managed, job = set(), {}
    shared = sorted(managed & set(tcf.values()))
    if shared:
        res.warn(f"{target}: {IMPORT_LABEL[res.source]} takes over a format it finds by name, and {', '.join(shared)} "
                 f"{'has' if len(shared) == 1 else 'have'} TRaSH's own {'name' if len(shared) == 1 else 'names'} here. Stop it for "
                 "this app before you apply, or each sync puts TRaSH's conditions back and changes scores.")
    twice = sorted(set(job) & {tcf.get(str(t)) for cf in inst.get("custom_formats") or [] if isinstance(cf, dict)
                               for t in (cf.get("trash_ids") if isinstance(cf.get("trash_ids"), list) else [])})
    if twice or job and any(isinstance(p, dict) and p.get("trash_id") for p in inst.get("quality_profiles") or []):
        res.warn(f"{target}: Optimizearr has formats of its own for the job of {', '.join(twice) or 'TRaSH tier formats, LQ and Repack/Proper'}, "
                 f"and sets those to 0 in the profiles it scores. Turn {IMPORT_LABEL[res.source]}'s scores off for these profiles, or each sync puts its "
                 "scores back (its formats may stay).")
    for n, cf in enumerate(inst.get("custom_formats") or []):
        if not isinstance(cf, dict):
            continue
        ids = cf.get("trash_ids") or ([cf["trash_id"]] if cf.get("trash_id") else [])
        scores = cf.get("assign_scores_to") or cf.get("quality_profiles") or []
        for tid in ids if isinstance(ids, list) else []:
            name = tcf.get(str(tid))
            frm = f"{pre}custom_formats.{n} {tid}"
            if not name:
                res.miss(frm, "a trash_id not in the vendored TRaSH list (data/trash-ids.json)", tid)
                continue
            if name in managed:
                res.miss(f"{frm} ({name})", "Optimizearr builds this format itself: its score comes from the tiers "
                         "(score_overrides to change it)")
            elif name in job:
                res.miss(f"{frm} ({name})", f"Optimizearr's own '{job[name]}' does this job: this one stays in Radarr/Sonarr "
                         "as it is and scores 0 where Optimizearr scores")
            elif name in cleanup:
                res.put_inst(target, "keep_formats", None, name, f"{frm} ({name})",
                             "kept: Optimizearr's cleanup would otherwise retire it")
            else:
                res.mapped.append({"from": f"{frm} ({name})", "to": "(left alone)", "value": None,
                                   "note": "Optimizearr doesn't manage this format: it stays in Radarr/Sonarr as it is"})
            for s in scores if isinstance(scores, list) else []:
                if isinstance(s, dict) and s.get("score") is not None and name not in managed:
                    res.miss(f"{frm} score on {s.get('name')}", "a score for a format this tool doesn't manage: it "
                             "stays as Radarr/Sonarr has it (set it in Radarr/Sonarr)", s.get("score"))
    _imp_left(res, inst, used, pre, "not a profile, size or format setting")


def _recyclarr_profile(res, app, target, frm, p, tp):
    base = None
    if p.get("trash_id"):
        base = tp.get(str(p["trash_id"]))
        if not base:
            res.miss(f"{frm}.trash_id", "a profile trash_id not in the vendored TRaSH list", p.get("trash_id"))
            return
    name = str(p.get("name") or (base or {}).get("name") or "").strip()
    if not name:
        res.miss(frm, "a profile with no name")
        return
    val = collections.OrderedDict((base or {}).get("value") or {})
    why = list((base or {}).get("why") or [])
    up = p.get("upgrade") if isinstance(p.get("upgrade"), dict) else {}
    qs = p.get("qualities")
    if isinstance(qs, list) and qs:
        entries = []
        for q in qs:
            if isinstance(q, dict) and q.get("name") and q.get("enabled", True) is not False:
                mem = q.get("qualities")
                entries.append((q["name"], [str(m) for m in mem] if isinstance(mem, list) and mem else None))
        cut = up.get("until_quality") or val.get("cutoff") or (entries[0][0] if entries else None)
        val, why = template_value(entries, cut, up.get("allowed", val.get("upgrade_allowed", True)),
                                  p.get("language") or val.get("language"), app)
    else:
        if up.get("until_quality"):
            val["cutoff"] = str(up["until_quality"])
        if "allowed" in up:
            val["upgrade_allowed"] = bool(up["allowed"])
        lang = p.get("language")
        if app == "radarr" and isinstance(lang, str) and lang.lower() in QP_LANGUAGES:
            val["language"] = QP_LANGUAGES[lang.lower()]["name"]
    if app == "radarr" and p.get("language") and str(p["language"]).lower() not in QP_LANGUAGES:
        res.miss(f"{frm}.language", "only Any or Original can be set here: use a language format", p.get("language"))
    if why:
        res.miss(frm, f"profile {name}: " + "; ".join(why))
        return
    if "language" in val and ((res.model.c.get("instances") or {}).get(target) or {}).get("features", {}) \
            .get("profile_language_any"):
        val.pop("language")
        res.miss(f"{frm}.language", f"{target} sets the profile language with features.profile_language_any: "
                 "the config keeps one of the two")
    if not val:
        res.miss(frm, f"profile {name}: no qualities, cutoff or upgrade setting to import")
        return
    res.put_inst(target, "quality_profiles", name[:120], val, frm,
                 f"TRaSH template {base['name']}" if base else "")
    th = [f"{k} {p[k]}" for k in ("min_format_score", "min_upgrade_format_score") if p.get(k) is not None]
    if up.get("until_score") is not None:
        th.append(f"until_score {up['until_score']}")
    if th:
        res.miss(f"{frm} scores", "score thresholds: Optimizearr's ladder sets them (thresholds per library); yours "
                 "were " + ", ".join(th))
    rus = p.get("reset_unmatched_scores")
    if rus is True or (isinstance(rus, dict) and rus.get("enabled")):
        res.warn(f"{frm}: reset_unmatched_scores is on. That tool sets every score it doesn't manage to 0, "
                 "Optimizearr's tier scores included, on each sync. Turn it off or add except_patterns for this "
                 "tool's format names before you apply.")
    for k in ("score_set", "quality_sort", "min_format_score", "min_upgrade_format_score", "reset_unmatched_scores",
              "upgrade", "qualities", "language", "name", "trash_id"):
        p = {x: y for x, y in p.items() if x != k}
    _imp_left(res, p, set(), f"{frm}.", "no profile setting here does the same")


# ---- the Huntarr family (Huntarr 6 / NewtArr / NeutArr JSON, Huntarr 9 SQLite)
_HUNT_APPS = ("radarr", "sonarr", "lidarr", "readarr", "whisparr", "eros")


SWEEP_IMPORT_BATCH, SWEEP_IMPORT_BATCH_MAX = 5, 50     # the sweep's default batch; the page's Schedule field max


def _imp_window_hours(win):
    """an 'HH:MM-HH:MM' window -> its length in hours (across midnight too), or None"""
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*\Z", str(win or ""))
    if not m:
        return None
    a, b = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
    if a == b or a >= 1440 or b >= 1440:
        return None
    return ((b - a) % 1440) / 60


class _SweepAcc:
    """settings from several instances folded into one sweep block"""
    def __init__(self):
        self.pause, self.missing, self.cutoff, self.hourly, self.maxq, self.free = [], 0, 0, 0, [], []
        self.missing_set = self.cutoff_set = self.hourly_set = False
        self.excl, self.incl, self.grace, self.recheck, self.quiet = [], [], [], [], []
        self.season = None                          # (from, note): the cutoff lane searches whole seasons
        self.active = 1.0                           # the share of the day their searching may run (active hours)

    def emit(self, res, src):
        if self.pause:
            res.put("sweep", "pause", int(min(self.pause)), src + "sleep / interval",
                    "seconds between batches (theirs is between cycles; the shortest one)")
            # a batch is SWEEP_IMPORT_BATCH titles unless told otherwise: with their long interval and many items
            # a cycle, the rate would drop several times over. One batch then searches what one of their cycles did
            per_day = [x for x in (self.missing if self.missing_set else None,
                                   self.cutoff if self.cutoff_set else None) if x]
            if per_day and None not in (self.missing if self.missing_set else 0,
                                        self.cutoff if self.cutoff_set else 0):
                full = sum(per_day) / max(self.active, 1 / 24)
                batch = min(SWEEP_IMPORT_BATCH_MAX, int(math.ceil(full * min(self.pause) / 86400 - 1e-9)))
                if batch > SWEEP_IMPORT_BATCH:
                    res.put("sweep", "batch", batch, src + "items per cycle",
                            "titles a batch: their items per cycle, so each batch searches as many titles as one of "
                            f"their cycles did (at most {SWEEP_IMPORT_BATCH_MAX})")
        lanes = collections.OrderedDict()
        if self.missing_set:
            lanes["missing"] = self.missing
        if self.cutoff_set:
            lanes["cutoff"] = self.cutoff
        if lanes:
            res.put("sweep", "lanes", lanes, src + "items per cycle",
                    "searches per day: items per cycle x cycles a day, summed over instances (None: no lane cap)")
        if self.hourly_set:
            res.put("sweep", "max_searches_per_hour", min(self.hourly, SWEEP_HOURLY_MAX), src + "hourly cap",
                    f"summed over instances (at most {SWEEP_HOURLY_MAX}; 0 is no cap)")
        if self.season:
            res.put("sweep", "cutoff_season_search", True, src + self.season[0], self.season[1])
        if self.maxq:
            res.put("sweep", "max_queue", int(min(self.maxq)), src + "queue limit", "the smallest one")
        if self.free:
            res.put("sweep", "root_free_margin_gb", max(self.free), src + "minimum free space", "the largest one")
        if self.excl:
            res.put("sweep", "exclude_tags", sorted(set(self.excl), key=str.lower), src + "exempt / exclude tags")
        if self.incl:
            res.put("sweep", "include_tags", sorted(set(self.incl), key=str.lower), src + "include tags")
        if self.grace:
            res.put("sweep", "release_grace_days", max(self.grace), src + "post-release grace", "hours rounded up")
        if self.recheck:
            res.put("sweep", "recheck_days", max(self.recheck), src + "retry / cooldown", "the longest one")
        if self.quiet:
            res.put("sweep", "quiet_hours", self.quiet[0], src + "allowed hours",
                    "flipped: theirs is when searching may run, ours is when it may not")


def _per_day(n, sleep):
    """items per cycle and seconds per cycle -> searches a day (None: unlimited)"""
    if n is None:
        return None
    if n < 0:
        return None
    return int(round(n * 86400 / max(60, sleep or 900)))


def import_huntarr(res, obj, opts):
    """Huntarr 6.x / NewtArr / NeutArr settings JSON (one app's file, or {app: {...}}), or the app_configs rows of a
    Huntarr 9 database (read by import_read_db) -> the sweep block. Huntarr2's settings JSON (its /api/settings
    answer, camelCase) goes to import_huntarr2"""
    if not isinstance(obj, dict):
        raise Abort("this is not a Huntarr settings file: the top level is not a map")
    if res.source == "huntarr" and (set(obj) & (set(_H2_CAMEL) - {"enabled"}) or isinstance(obj.get("settings"),
                                                                                           dict)):
        import_huntarr2_json(res, obj)
        return
    apps = {k: v for k, v in obj.items() if k in _HUNT_APPS and isinstance(v, dict)}
    if not apps:
        keys = set(obj)
        app = "radarr" if any("movie" in k for k in keys) else "sonarr" if keys & {
            "hunt_missing_items", "hunt_missing_mode", "skip_future_episodes", "upgrade_mode"} else None
        if app is None:
            if keys & {"stateful_management_hours", "command_wait_delay", "api_timeout"}:
                apps = {"general": obj}
            else:
                raise Abort("can't tell which app this Huntarr file is for (no hunt_* settings): import radarr.json "
                            "or sonarr.json")
        else:
            apps = {app: obj}
    acc = _SweepAcc()
    for app, conf in list(apps.items()) + ([("general", obj["general"])] if isinstance(obj.get("general"), dict)
                                           else []):
        pre = f"{app}."
        if app in ("lidarr", "readarr", "whisparr", "eros"):
            res.miss(app, f"{app.capitalize()} is never searched by Optimizearr's upgrade search (only read)")
            continue
        if app == "general":
            used = set()
            for k in ("stateful_management_hours", "state_management_hours"):
                if conf.get(k) is not None:
                    used.add(k)
                    res.miss(pre + k, "Optimizearr re-checks a title after sweep.recheck_days (30) and snoozes ones "
                             "that keep failing; a short reset is not copied", conf[k])
            for k in ("command_wait_delay", "command_wait_attempts", "api_timeout", "minimum_download_queue_size",
                      "log_refresh_interval_seconds", "debug_mode", "ui_theme", "check_for_updates", "low_usage_mode"):
                if k in conf:
                    used.add(k)
            _imp_left(res, conf, used, pre)
            continue
        insts = conf.get("instances") if isinstance(conf.get("instances"), list) else [conf]
        for n, ic in enumerate(insts):
            if not isinstance(ic, dict):
                continue
            merged = dict(conf, **ic) if ic is not conf else conf
            ip = pre + (f"instances.{n}." if ic is not conf else "")
            if merged.get("enabled") is False:
                res.miss(ip.rstrip("."), "this instance is off in the file: skipped")
                continue
            _huntarr_one(res, merged, ip, acc)
    acc.emit(res, "")


def _huntarr_one(res, c, pre, acc):
    used = {"instances", "enabled", "name", "monitored_only"}
    sleep = _imp_num(c.get("sleep_duration"), 1)
    if sleep:
        acc.pause.append(sleep)
        used.add("sleep_duration")
    for kind, keys in (("missing", ("hunt_missing_movies", "hunt_missing_items", "hunt_missing_shows",
                                    "hunt_missing_episodes")),
                       ("cutoff", ("hunt_upgrade_movies", "hunt_upgrade_items", "hunt_upgrade_episodes"))):
        for k in keys:
            if k in c:
                used.add(k)
                n = _imp_num(c[k])
                if n is None:
                    continue
                per = _per_day(n, sleep)
                if kind == "missing":
                    acc.missing_set = True
                    acc.missing = None if per is None or acc.missing is None else acc.missing + per
                else:
                    acc.cutoff_set = True
                    acc.cutoff = None if per is None or acc.cutoff is None else acc.cutoff + per
    if _imp_num(c.get("hourly_cap"), 0) is not None:
        used.add("hourly_cap")
        acc.hourly_set = True
        acc.hourly += int(_imp_num(c["hourly_cap"], 0))
    for k in ("max_download_queue_size", "minimum_download_queue_size"):
        if k in c:
            used.add(k)
            v = _imp_num(c[k], 1)
            if v:
                acc.maxq.append(v)
    if _imp_num(c.get("min_free_space_gb"), 1):
        used.add("min_free_space_gb")
        acc.free.append(_imp_num(c["min_free_space_gb"], 1))
    for k in ("exempt_tags", "exclude_tags"):
        if isinstance(c.get(k), list):
            used.add(k)
            acc.excl += [str(x) for x in c[k] if str(x).strip()]
    for k in ("skip_future_releases", "skip_future_episodes"):
        if k in c:
            used.add(k)
            res.mapped.append({"from": pre + k, "to": "(always)", "value": c[k],
                               "note": "the sweep never searches an unreleased title"})
    for k in ("upgrade_tag", "tag_processed_items", "custom_tags", "tag_enabled_missing", "tag_enabled_upgrade",
              "tag_enabled_shows"):
        if k in c:
            used.add(k)
            if c[k]:
                res.miss(pre + k, "it writes tags into Radarr/Sonarr; Optimizearr's upgrade search writes none (why-not and the "
                         "Upgrade search page say what was searched)", c[k] if not isinstance(c[k], dict) else None)
    if str(c.get("upgrade_mode") or "").lower() in ("seasons_packs", "season_packs", "seasons"):
        used.add("upgrade_mode")
        acc.season = (pre + "upgrade_mode", "Sonarr's cutoff lane sends one season search per season")
    elif "upgrade_mode" in c:
        used.add("upgrade_mode")
        res.mapped.append({"from": pre + "upgrade_mode", "to": "sweep.cutoff_season_search", "value": False,
                           "note": f"theirs: {str(c['upgrade_mode'])[:40]}. Left off (the default): 1-2 episodes are "
                                   "searched one by one, 3 or more as a season"})
    for k in ("search_order", "hunt_missing_mode", "upgrade_selection_method"):
        if k in c:
            used.add(k)
            res.miss(pre + k, "the upgrade search ranks its own targets (watched titles, largest gain first)", c[k])
    if "max_seed_queue_size" in c:
        used.add("max_seed_queue_size")
        res.miss(pre + "max_seed_queue_size", "no seed-queue gate", c["max_seed_queue_size"])
    for k in ("state_management_mode", "state_management_hours", "api_timeout", "command_wait_delay",
              "command_wait_attempts", "swaparr_enabled", "torrent_client", "max_seed_queue_client"):
        if k in c and k not in used:
            used.add(k)
            if k.startswith("state_management") and c[k]:
                res.miss(pre + k, "Optimizearr re-checks a title after sweep.recheck_days (30)", c[k])
    _imp_left(res, c, used, pre)


# ---- Huntarr2 (a fork of Huntarr): huntarr2.db, or its settings JSON
# its setting keys (settings.setting_key), their defaults, and the camelCase names its /api/settings answer uses
_H2_DEFAULTS = {"batch_size": "4", "cooldown_period": "24h", "search_window_start": "", "search_window_end": "",
                "search_interval": "30m", "search_limit": "100", "enabled": "true", "search_missing": "true"}
_H2_CAMEL = {"batchSize": "batch_size", "cooldownPeriod": "cooldown_period", "searchWindowStart": "search_window_start",
             "searchWindowEnd": "search_window_end", "searchInterval": "search_interval", "searchLimit": "search_limit",
             "enabled": "enabled", "searchMissing": "search_missing"}
_GO_DURATION = re.compile(r"(\d+(?:\.\d+)?)(ns|us|µs|ms|s|m|h)")
_GO_UNIT = {"ns": 1e-9, "us": 1e-6, "µs": 1e-6, "ms": 1e-3, "s": 1, "m": 60, "h": 3600}


def _imp_go_duration(v):
    """a Go duration ("30m", "1h30m", "24h0m0s") or a plain number of seconds -> seconds, or None"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v if v > 0 else None
    t = str(v or "").strip()[:64]
    if not t:
        return None
    if re.match(r"^\d+(\.\d+)?\Z", t):
        return float(t) or None
    parts = _GO_DURATION.findall(t)
    if not parts or "".join(a + b for a, b in parts) != t:
        return None
    sec = sum(float(a) * _GO_UNIT[b] for a, b in parts)
    return sec if sec > 0 else None


def _imp_bool(v):
    if isinstance(v, bool):
        return v
    t = str(v).strip().lower()
    return True if t in ("1", "t", "true") else False if t in ("0", "f", "false") else None


def import_huntarr2_db(res, db):
    """huntarr2.db: global settings (instance_id NULL) and per-instance overrides -> the sweep block"""
    glob, per = collections.OrderedDict(), collections.defaultdict(collections.OrderedDict)
    for r in db.get("settings") or []:
        k = str(r.get("setting_key") or "")
        if not k or import_secret_key(k):
            continue
        (glob if r.get("instance_id") in (None, "") else per[str(r.get("instance_id"))])[k] = r.get("value")
    insts = [(str(i.get("name") or "?")[:60], str(i.get("app_type") or "?")[:20], per.get(str(i.get("id")), {}))
             for i in db.get("instances") or []]
    if not insts:
        raise Abort("this Huntarr2 database has no instances: add them in Huntarr2 first, or import its settings "
                    "JSON")
    _huntarr2(res, glob, insts)


def import_huntarr2_json(res, obj):
    """Huntarr2's settings as JSON: the /api/settings answer ({batchSize, searchInterval, ...}) or the
    {"settings": [{"key", "value"}]} shape its page sends (made {name: value} by import_run, secrets dropped) ->
    the sweep block (global settings, one instance)"""
    glob = collections.OrderedDict()
    if isinstance(obj.get("settings"), dict):
        glob.update((k, v) for k, v in obj["settings"].items() if not import_secret_key(k))
    for k, v in obj.items():
        if k in _H2_CAMEL:
            glob[_H2_CAMEL[k]] = v
        elif k != "settings" and not str(k).startswith("_"):
            res.miss(k, "not a Huntarr2 setting", v if not isinstance(v, (dict, list)) else None)
    _huntarr2(res, glob, [("settings", "radarr", {})])


def _huntarr2(res, glob, insts):
    """Huntarr2's own rules: an instance setting overrides the global one; search_limit is one hourly limit shared
    by every instance (only the global row is read); each cycle searches batch_size items drawn from missing and
    cutoff-unmet titles together (missing only when search_missing is on)"""
    acc = _SweepAcc()
    for k in glob:
        if k not in _H2_DEFAULTS:
            res.miss(k, "not a Huntarr2 setting this tool knows", import_safe_value(glob[k]))
    lim = _imp_num(glob.get("search_limit"), 0)
    if "search_limit" in glob and lim is not None:
        if lim == 0:
            res.miss("search_limit", "0 stops every search in Huntarr2; here 0 means no cap: set "
                     "sweep.max_searches_per_hour yourself", 0)
        else:
            res.put("sweep", "max_searches_per_hour", int(min(lim, SWEEP_HOURLY_MAX)), "search_limit",
                    f"their hourly search limit, shared by all instances as here (at most {SWEEP_HOURLY_MAX})")
    windows = {}                                    # their quiet hours -> the hours a day they searched
    searched = 0
    for name, app, own in insts:
        pre = f"instances.{name}."
        if app not in ("radarr", "sonarr"):
            res.miss(pre.rstrip("."), f"{app.split('-')[0].capitalize()} is never searched by Optimizearr's upgrade search "
                     "(only read)")
            continue
        c = dict(_H2_DEFAULTS)
        c.update({k: v for k, v in glob.items() if k in _H2_DEFAULTS})
        c.update(own)
        if _imp_bool(c["enabled"]) is False:
            res.miss(pre.rstrip("."), "this instance is off in Huntarr2: skipped")
            continue
        if "search_limit" in own:
            res.miss(pre + "search_limit", "Huntarr2 uses only the global hourly limit", import_safe_value(
                _imp_num(own["search_limit"])))
        for k in own:
            if k not in _H2_DEFAULTS:
                res.miss(pre + k, "not a Huntarr2 setting this tool knows", import_safe_value(own[k]))
        searched += 1
        interval = _imp_go_duration(c["search_interval"]) or 1800
        acc.pause.append(interval)
        n = _imp_num(c["batch_size"], 0)
        per = _per_day(n, interval) if n is not None else None
        a, b = str(c["search_window_start"] or "").strip(), str(c["search_window_end"] or "").strip()
        if a and b:
            hrs = _imp_window_hours(f"{a}-{b}")
            q = _imp_invert_window(f"{a}-{b}")
            if hrs and q:
                windows[q] = hrs
                if per:
                    per = int(round(per * hrs / 24))
            else:
                res.miss(pre + "search_window", "not an HH:MM-HH:MM window")
        if per is not None:
            missing = _imp_bool(c["search_missing"]) is not False
            m, u = (per // 2, per - per // 2) if missing else (0, per)
            acc.missing_set = acc.cutoff_set = True
            acc.missing += m
            acc.cutoff += u
        cd = _imp_go_duration(c["cooldown_period"])
        if cd:
            acc.recheck.append(max(1, int(math.ceil(cd / 86400 - 1e-9))))
    if not searched:
        res.miss("instances", "no Radarr or Sonarr instance is on in Huntarr2: nothing to map")
    if len(windows) == 1:
        q, hrs = windows.popitem()
        acc.quiet.append(q)
        acc.active = hrs / 24
    elif windows:
        res.miss("search_window", "the instances have different search windows; the upgrade search has one quiet_hours "
                 "for all: set it yourself")
    acc.emit(res, "")
    names = {"sweep.pause": "search_interval", "sweep.batch": "batch_size", "sweep.lanes": "batch_size",
             "sweep.recheck_days": "cooldown_period", "sweep.quiet_hours": "search_window_start / search_window_end"}
    for r in res.mapped:
        r["from"] = names.get(r.get("to"), r["from"])
        if r.get("to") == "sweep.lanes":
            r["note"] = ("searches per day: batch_size x cycles a day at their base search_interval, summed over "
                         "instances, half missing and half cutoff when search_missing is on (Huntarr2 draws one batch "
                         "from both, and speeds up or slows down with the backlog)")
        elif r.get("to") == "sweep.recheck_days":
            r["note"] = "their cooldown_period, rounded up to whole days (the longest one)"


def import_rangarr(res, obj, opts):
    if not isinstance(obj, dict) or not isinstance(obj.get("global", {}), dict):
        raise Abort("this is not a Rangarr config.yaml (no global: block)")
    g = obj.get("global") or {}
    pre, used = "global.", {"fetch_page_size", "fetch_timeout"}
    acc = _SweepAcc()
    interval = _imp_num(g.get("interval"), 1) or 3600
    if "interval" in g:
        used.add("interval")
        acc.pause.append(interval)
    for kind, k, ik, dflt in (("missing", "missing_batch_size", "interval_missing", 20),
                              ("cutoff", "upgrade_batch_size", "interval_upgrade", 10)):
        if k in g or ik in g:
            used |= {k, ik}
            n = _imp_num(g.get(k, dflt))
            per = 0 if n == 0 else _per_day(n, _imp_num(g.get(ik), 1) or interval)
            setattr(acc, kind, per)
            setattr(acc, kind + "_set", True)
    if _imp_num(g.get("max_queue_size"), 1):
        used.add("max_queue_size")
        acc.maxq.append(_imp_num(g["max_queue_size"], 1))
    rd = [g.get(k) for k in ("retry_interval_days_upgrade", "retry_interval_days", "retry_interval_days_missing")
          if _imp_num(g.get(k), 1)]
    used |= {"retry_interval_days", "retry_interval_days_missing", "retry_interval_days_upgrade"}
    if rd:
        acc.recheck.append(int(_imp_num(rd[0], 1)))
    for k, lst in (("include_tags", acc.incl), ("exclude_tags", acc.excl)):
        if isinstance(g.get(k), list):
            used.add(k)
            lst += [str(x) for x in g[k] if str(x).strip()]
    if g.get("active_hours"):
        used.add("active_hours")
        q = _imp_invert_window(g["active_hours"])
        if q:
            acc.quiet.append(q)
            # they ran only in these hours, so a day holds that share of their cycles
            hrs = _imp_window_hours(g["active_hours"])
            if hrs:
                acc.active = hrs / 24
                for kind in ("missing", "cutoff"):
                    v = getattr(acc, kind)
                    if getattr(acc, kind + "_set") and v:
                        setattr(acc, kind, int(round(v * acc.active)))
        else:
            res.miss(pre + "active_hours", "not an HH:MM-HH:MM window", g["active_hours"])
    if "season_packs" in g:
        used.add("season_packs")
        sp = g["season_packs"]
        if sp is True or (not isinstance(sp, bool) and _imp_num(sp, 0)):
            acc.season = (pre + "season_packs", "the cutoff lane only: Sonarr's cutoff-unmet episodes are searched "
                          "one season at a time; the missing lane picks season or episode searches itself"
                          + ("" if sp is True else " (their threshold is not copied)"))
        else:
            res.mapped.append({"from": pre + "season_packs", "to": "sweep.cutoff_season_search", "value": sp,
                               "note": "left off (the default)"})
    for k in ("interleave_instances", "interleave_types"):
        if k in g:
            used.add(k)
            res.miss(pre + k, "the upgrade search picks the order itself", g[k])
    if "dry_run" in g:
        used.add("dry_run")
        res.mapped.append({"from": pre + "dry_run", "to": "(the default)", "value": g["dry_run"],
                           "note": "the sweep stays off until you turn it on; sweep --preview shows what it would do"})
    _imp_left(res, g, used, pre)
    for n, ic in (obj.get("instances") or {}).items() if isinstance(obj.get("instances"), dict) else []:
        t = str((ic or {}).get("type") or "") if isinstance(ic, dict) else ""
        if t and t not in ("radarr", "sonarr"):
            res.miss(f"instances.{n}", f"{t}: never searched by Optimizearr's upgrade search")
        elif isinstance(ic, dict) and ic.get("enabled") is False:
            res.miss(f"instances.{n}", "this instance is off in the file: skipped (the searches come from global:, "
                     "and the upgrade search searches every library this tool manages)")
    acc.emit(res, "")


def import_upgradinatorr(res, text, opts):
    """upgradinatorr.conf: [Radarr*] / [Sonarr*] sections of Key=Value; ApiKey and Url are dropped unread"""
    acc, seen, count = _SweepAcc(), False, None
    sec = None
    for n, line in enumerate(text.replace("\r\n", "\n").split("\n")):
        s = line.strip()
        if not s or s.startswith((";", "#")):
            continue
        m = re.match(r"^\[([^\]]{1,60})\]\Z", s)
        if m:
            sec = m.group(1)
            continue
        if "=" not in s or sec is None:
            raise Abort(f"line {n + 1}: not an upgradinatorr.conf line (Key=Value under a [Section])")
        k, _, v = s.partition("=")
        k, v = k.strip(), v.strip()
        if import_secret_key(k) or _IMPORT_URLISH.match(v):
            if v:
                res.dropped.append(f"{sec}.{k}")
            continue
        pre = f"{sec}."
        app = "radarr" if sec.lower().startswith("radarr") else "sonarr" if sec.lower().startswith("sonarr") else None
        if sec == "General":
            continue
        if app is None:
            res.miss(pre + k, f"{sec}: never searched by Optimizearr's upgrade search", v)
            continue
        seen = True
        if k == "Count":
            c = _imp_num(v, 0)
            if c is not None:
                count = (count or 0) + int(c)
        elif k == "IgnoreTag":
            if v:
                acc.excl.append(v)
        elif k == "TagName":
            if v:
                res.miss(pre + k, "it tags searched titles in Radarr/Sonarr; Optimizearr's upgrade search writes no tags", v)
        elif k == "Monitored":
            if v.lower() != "true":
                res.miss(pre + k, "the upgrade search searches monitored titles only", v)
        elif k == "MovieStatus" and v.lower() == "released":
            res.mapped.append({"from": pre + k, "to": "(always)", "value": v,
                               "note": "the sweep never searches an unreleased title"})
        elif k == "SeriesStatus":
            if v:
                res.miss(pre + k, "the upgrade search searches series in every status; to leave ended or continuing ones out, "
                         "tag them and list the tag in sweep.exclude_tags", v)
        elif k == "MovieStatus":
            if v:
                res.miss(pre + k, "the upgrade search searches released movies in every status; to leave some out, tag them "
                         "and list the tag in sweep.exclude_tags", v)
        elif k == "Unattended":
            res.mapped.append({"from": pre + k, "to": "(the schedule)", "value": v,
                               "note": "the sweep runs on its own schedule once you turn it on (Settings → "
                                       "Schedule)"})
        elif k == "QualityProfileName":
            if v:
                res.miss(pre + k, "the upgrade search looks at every profile; leave titles out with sweep.exclude_tags", v)
        else:
            res.miss(pre + k, "no setting here does the same", v)
    if not seen:
        raise Abort("no [Radarr] or [Sonarr] section: this is not an upgradinatorr.conf")
    if count is not None:
        res.put("sweep", "lanes", collections.OrderedDict([("cf_score", count)]), "Count",
                "titles a day in the cf_score lane (custom-format upgrades, as Upgradinatorr's 'upgrade until the "
                "score' profile does; one run a day, summed over sections). The cutoff and missing lanes keep "
                "their defaults")
    acc.emit(res, "")


# ---- Decluttarr
_DECLUTTARR_JOBS = {"remove_stalled": "stalled", "remove_slow": "slow", "remove_failed_imports": "failed_import",
                    "remove_metadata_missing": "metadata_stuck", "remove_missing_files": "missing_files",
                    "remove_orphans": "orphan", "remove_unmonitored": "unmonitored",
                    "remove_bad_files": "low_availability", "remove_failed_downloads": "failed_import"}


# a Decluttarr download_clients key -> the Settings → Integrations card that takes it (only the name is read)
IMPORT_DL_CARD = {"qbittorrent": "qbit", "transmission": "transmission", "deluge": "deluge", "rtorrent": "rtorrent",
                  "sabnzbd": "sab", "nzbget": "nzbget"}


def _decluttarr_on(v):
    """is this job on, as Decluttarr reads it: an empty value, true or a map is on; false and any other value (no, off,
    a number) is off. Inside a map, enabled: takes YAML's other words for false too"""
    if isinstance(v, dict):
        return str(v.get("enabled", True)).strip().lower() not in ("false", "no", "off", "0")
    return v is None or v is True or v == ""


def import_decluttarr(res, obj, opts):
    if not isinstance(obj, dict) or not ({"general", "jobs", "job_defaults", "instances"} & set(obj)):
        raise Abort("this is not a Decluttarr config.yaml (no general:, jobs: or instances:)")
    g = obj.get("general") or {}
    jd = obj.get("job_defaults") or {}
    jobs = obj.get("jobs") or {}
    used_g = {"log_level", "ssl_verification", "request_timeout"}
    if "test_run" in g:
        used_g.add("test_run")
        res.mapped.append({"from": "general.test_run", "to": "(the default)", "value": g["test_run"],
                           "note": "Queue cleaning only reports until you tick its removals on Settings → Schedule"})
    if "timer" in g:
        used_g.add("timer")
        res.miss("general.timer", "the schedule is Settings → Schedule (Queue cleaning runs every 30 minutes)",
                 g["timer"])
    if g.get("ignored_download_clients"):
        used_g.add("ignored_download_clients")
        ic = g["ignored_download_clients"]
        res.put("queue_clean", "ignore_clients", [str(x) for x in (ic if isinstance(ic, list) else [ic])],
                "general.ignored_download_clients")
    if g.get("protected_tag") or g.get("protected_tag") is None:
        used_g.add("protected_tag")
        res.put("queue_clean.ignore", "tags", [str(g.get("protected_tag") or "Keep")], "general.protected_tag",
                "torrents with this qBittorrent tag are never removed"
                + ("" if g.get("protected_tag") else ". The file doesn't name one: Keep is Decluttarr's own default"))
    if g.get("obsolete_tag"):
        used_g.add("obsolete_tag")
        res.put("qbit_writes", "obsolete_tag", str(g["obsolete_tag"])[:64], "general.obsolete_tag",
                "the tag the page's Tag obsolete button sets")
    for k in ("private_tracker_handling", "public_tracker_handling"):
        if k in g:
            used_g.add(k)
            if str(g[k]) in ("skip", "remove_from_queue", "obsolete_tag"):
                res.miss(f"general.{k}", "list your private trackers on Settings → Rules → Queue cleaning rules → "
                         "Private trackers (as Radarr/Sonarr names them): their torrents keep seeding and leave only the "
                         "queue", g[k])
            elif k.startswith("private"):
                res.warn("Decluttarr removes private-tracker torrents from the client: Optimizearr keeps the ones in "
                         "queue_clean.keep_in_client_indexers seeding. Name your private indexers there.")
    _imp_left(res, g, used_g, "general.")
    strikes = collections.OrderedDict()
    if _imp_num(jd.get("max_strikes"), 0) is not None:
        strikes["default"] = int(_imp_num(jd["max_strikes"], 0))
    cats = collections.OrderedDict()
    used_j, jd_used = set(), set()
    for job, cat in _DECLUTTARR_JOBS.items():
        if job not in jobs:
            continue
        used_j.add(job)
        conf = jobs[job] if isinstance(jobs[job], dict) else {}
        if not _decluttarr_on(jobs[job]):
            cats[cat] = cats.get(cat, False)
            continue
        cats[cat] = True
        if _imp_num(conf.get("max_strikes"), 0) is not None:
            strikes[cat] = int(_imp_num(conf["max_strikes"], 0))
        if job == "remove_stalled" and _imp_num(conf.get("min_days_stalled"), 0) is not None:
            res.put("queue_clean", "stall_min_days", _imp_num(conf["min_days_stalled"], 0),
                    "jobs.remove_stalled.min_days_stalled")
        if job == "remove_slow" and conf.get("min_speed") is not None:
            kb = _imp_kbps(conf["min_speed"])
            if kb:
                res.put("queue_clean", "slow_min_kbps", kb, "jobs.remove_slow.min_speed", "KB/s")
        if job == "remove_slow":
            _imp_slow_blocklist(res, "jobs.remove_slow")
        if job == "remove_bad_files":
            if _imp_num(conf.get("min_days_low_availability"), 0):
                res.put("queue_clean", "low_availability_hours",
                        int(_imp_num(conf["min_days_low_availability"], 0) * 24),
                        "jobs.remove_bad_files.min_days_low_availability", "days x 24")
            if "keep_archives" in conf:
                res.miss("jobs.remove_bad_files.keep_archives", "unpacking is left to Unpackerr: an archive waiting "
                         "to be unpacked gets no strikes for unpack_wait_hours", conf["keep_archives"])
        if job == "remove_failed_imports" and conf.get("message_patterns"):
            res.miss("jobs.remove_failed_imports.message_patterns", "Queue cleaning sorts Radarr/Sonarr's own messages "
                     "itself (failed import, not an upgrade, malware, needs you). Patterns are not copied")
    for job in ("remove_done_seeding",):
        if job in jobs:
            used_j.add(job)
            res.miss(f"jobs.{job}", "Remove done seeding is a page button (qBittorrent page) you press, never a "
                     "schedule")
    for job in ("search_missing", "search_unmet_cutoff"):
        if job in jobs:
            used_j.add(job)
            conf = jobs[job] if isinstance(jobs[job], dict) else {}
            if not _decluttarr_on(jobs[job]):
                res.miss(f"jobs.{job}", "this job is off in the file: skipped")
                continue
            res.miss(f"jobs.{job}", "searching is the upgrade search: it looks for missing titles and cutoff upgrades "
                     "by default once you turn it on")
            own = "min_days_between_searches" in conf
            d = _imp_num(conf.get("min_days_between_searches", jd.get("min_days_between_searches")), 1)
            if d and job == "search_unmet_cutoff":
                if not own:
                    jd_used.add("min_days_between_searches")
                res.put("sweep", "recheck_days", int(d), f"jobs.{job}.min_days_between_searches" if own
                        else "job_defaults.min_days_between_searches",
                        "30 is the default. A shorter value searches the same titles more often")
    if "detect_deletions" in jobs:
        used_j.add("detect_deletions")
        res.miss("jobs.detect_deletions", "the detect-deletions job (Settings → Schedule) does this: turn it on "
                 "there")
    _imp_left(res, jobs, used_j, "jobs.")
    out = [job for job, cat in _DECLUTTARR_JOBS.items() if job not in jobs and cat not in cats]
    if jobs and out:
        res.miss("jobs", f"not in the file, so off in Decluttarr: {', '.join(out)}. Nothing is proposed for them: look at "
                 "those categories in Queue cleaning rules")
    if cats:
        for k, v in cats.items():
            res.put("queue_clean.categories", k, v, f"jobs ({k})")
    if strikes:
        if set(strikes) == {"default"}:
            res.put("queue_clean", "strikes", strikes["default"], "job_defaults.max_strikes")
        else:
            res.put("queue_clean", "strikes", strikes, "max_strikes", "per category")
    for k in ("min_days_between_searches", "max_concurrent_searches", "skip_unreleased", "max_strikes"):
        if k in jd and k != "max_strikes" and k not in jd_used:
            res.miss(f"job_defaults.{k}", "the upgrade search has its own pacing (batch, pause, recheck_days)",
                     jd[k])
    _imp_left(res, jd, {"min_days_between_searches", "max_concurrent_searches", "skip_unreleased", "max_strikes"},
              "job_defaults.")
    for k in ("instances", "download_clients"):
        if obj.get(k):
            cards = sorted({DL_CLIENT_LABELS[b] for n in (obj[k] if k == "download_clients" and isinstance(obj[k], dict)
                                                          else {})
                            for b in [IMPORT_DL_CARD.get(str(n).lower())] if b})
            res.mapped.append({"from": k, "to": "(not imported)", "value": None,
                               "note": "libraries and clients are set up on Settings → Libraries / Integrations. "
                                       "Their keys and addresses were dropped"
                                       + (f" (cards: {', '.join(cards)})" if cards else "")})
    _imp_left(res, obj, {"general", "job_defaults", "jobs", "instances", "download_clients"}, "")


# ---- Cleanuparr (its SQLite settings database, read-only)
# only these columns are ever selected; the tables holding keys, passwords and addresses (arr_instances,
# download_clients, the notification tables) are never read
_CLEANUPARR_COLUMNS = {
    "queue_cleaner_configs": ("enabled", "cron_expression", "downloading_metadata_max_strikes",
                              "failed_import_max_strikes", "failed_import_pattern_mode",
                              "failed_import_force_import", "failed_import_skip_if_not_found_in_client",
                              "failed_import_delete_private", "failed_import_ignore_private", "errored_max_strikes",
                              "errored_delete_private", "ignored_downloads"),
    "stall_rules": ("name", "enabled", "max_strikes", "privacy_type", "reset_strikes_on_progress",
                    "min_completion_percentage", "max_completion_percentage", "delete_private_torrents_from_client",
                    "minimum_progress"),
    "slow_rules": ("name", "enabled", "max_strikes", "privacy_type", "reset_strikes_on_progress", "min_speed",
                   "max_time_hours", "ignore_above_size", "ignore_while_alt_speed_active",
                   "max_completion_percentage", "delete_private_torrents_from_client"),
    "general_configs": ("dry_run", "ignored_downloads", "connectivity_check_enabled"),
    "content_blocker_configs": ("enabled", "delete_private", "ignore_private", "ignored_downloads"),
    "download_cleaner_configs": ("enabled", "ignored_downloads"),
    "q_bit_seeding_rules": ("name", "max_ratio", "min_seed_time", "max_seed_time", "min_seeders", "privacy_type",
                            "delete_source_files", "action"),
    "deluge_seeding_rules": ("name",),
    "transmission_seeding_rules": ("name",),
    "dead_torrent_configs": ("enabled", "max_strikes", "target_category", "use_tag"),
    "unlinked_configs": ("enabled", "target_category", "use_tag"),
    "orphaned_files_configs": ("enabled", "purge_after_hours", "min_file_age_hours", "exclude_patterns"),
    "seeker_configs": ("search_enabled", "proactive_search_enabled", "search_interval", "quiet_hours_enabled",
                       "quiet_hours_start", "quiet_hours_end", "post_release_grace_hours", "selection_strategy"),
    "seeker_instance_configs": ("enabled", "active_download_limit", "min_cycle_time_days", "use_cutoff",
                                "use_custom_format_score", "recent_grab_window_hours", "include_tags", "skip_tags",
                                "rest_units_enabled", "rest_max_days", "monitored_only"),
}
# Huntarr 9 keeps JSON in app_configs; Huntarr2 (huntarr2.db) keeps key/value rows in settings and its instances'
# names and app types in instances. base_url and api_key_enc are never selected
_HUNTARR_COLUMNS = {"app_configs": ("app_type", "config_data"), "instances": ("id", "name", "app_type"),
                    "settings": ("instance_id", "setting_key", "value")}
_SECRET_TABLES_NOTE = {"cleanuparr": "arr_instances, download_clients and the notification tables (keys, passwords, "
                                     "addresses) were not read",
                       "huntarr": "only app_configs was read; instance keys and addresses inside it were dropped",
                       "huntarr2": "only settings and the instances' names and app types were read; their addresses "
                                   "and encrypted keys were not"}


def import_db_wal(data, path):
    """a warning when a settings database may miss the app's newest values (they wait in a second file, NAME-wal,
    while the app runs), else None"""
    try:
        if data is None:
            wal = os.path.getsize(path + "-wal") > 0
        else:
            wal = data[18:20] == b"\x02\x02"
    except OSError:
        wal = False
    if not wal:
        return None
    return ("The app keeps its newest changes in a second file (the database's name with -wal) while it runs, and that file "
            "isn't read. Stop the app first, then import its database, or a setting you changed lately may be missing.")


def import_read_db(data, path, tables):
    """{table: [row dicts]} from a SQLite settings database, read-only, selecting only the listed columns that exist.
    data: the file's bytes (stdin, never written to disk; needs an SQLite with deserialize) or path (opened read-only)"""
    import sqlite3
    if data is not None:
        con = sqlite3.connect(":memory:")
        if not hasattr(con, "deserialize"):
            con.close()
            raise Abort("this Python's SQLite can't read a database sent from the page (the container's can); on the "
                        "command line give the file's path instead of -")
        if data[18:20] == b"\x02\x02":
            # write-ahead mode can't be opened in memory: SQLite says to set these two header bytes to 1 (in this copy)
            data = data[:18] + b"\x01\x01" + data[20:]
        try:
            con.deserialize(data)
        except sqlite3.DatabaseError as e:
            con.close()
            raise Abort(f"not a SQLite database this tool can read ({e})")
    else:
        con = sqlite3.connect("file:" + urllib.parse.quote(os.path.abspath(path)) + "?mode=ro&immutable=1",
                              uri=True)
    out = {}
    try:
        con.execute("PRAGMA query_only = ON")
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t, cols in tables.items():
            if t not in have:
                continue
            exist = {r[1] for r in con.execute(f'PRAGMA table_info("{t}")')}
            pick = [c for c in cols if c in exist]
            if not pick:
                continue
            cur = con.execute("SELECT " + ", ".join(f'"{c}"' for c in pick) + f' FROM "{t}" LIMIT 200')
            out[t] = [collections.OrderedDict(zip(pick, row)) for row in cur.fetchall()]
    except sqlite3.DatabaseError as e:
        raise Abort(f"the database can't be read ({e})")
    finally:
        con.close()
    return out


def _db_list(v):
    """an EF Core primitive collection (a JSON array in TEXT) -> list of strings"""
    if isinstance(v, list):
        return [str(x) for x in v]
    try:
        x = json.loads(v) if isinstance(v, str) and v.strip().startswith("[") else None
    except ValueError:
        x = None
    if isinstance(x, list):
        return [str(y) for y in x if str(y).strip()]
    return [s.strip() for s in str(v or "").split(",") if s.strip()]


def _imp_ignore(res, entries, frm):
    """Cleanuparr's ignored downloads (hash, tag, category or tracker, all in one list) -> queue_clean.ignore"""
    trackers, words = [], []
    for x in entries:
        if re.match(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\Z", x):
            res.miss(frm, "a torrent hash: queue_clean.ignore takes trackers, categories and tags", x)
        elif "." in x and " " not in x:
            trackers.append(x.lower())
        else:
            words.append(x)
    if trackers:
        res.put("queue_clean.ignore", "trackers", sorted(set(trackers)), frm, "entries that look like tracker hosts")
    if words:
        res.put("queue_clean.ignore", "tags", sorted(set(words), key=str.lower), frm,
                "the other entries, as qBittorrent tags; move any that are categories to ignore.categories")


_CL_PRIVACY = {"public": "public", "0": "public", "private": "private", "1": "private", "both": "any", "2": "any",
               "": "any"}


def _imp_slow_blocklist(res, frm):
    """Decluttarr and Cleanuparr blocklist a slow download they remove, and the app searches again: so does this tool
    unless its own switch is off. Said, never staged (IMPORT_NEVER): a switch the owner turned off stays off"""
    res.mapped.append({"from": frm, "to": "queue_clean.slow_blocklist", "value": True,
                       "note": "the default: a slow torrent it removes is blocklisted and searched again, as there. If you "
                               "turned that off here, it stays off"})


def _cleanuparr_strike_rules(res, stall, slow):
    """Cleanuparr's stall and slow rules, when they differ by privacy type or there are several -> queue_clean.
    strike_rules (first match wins: private ones first, then public, then the ones for both)"""
    rules = []
    for cat, rows in (("stalled", stall), ("slow", slow)):
        for r in rows:
            n = _imp_num(r.get("max_strikes"), 1, 100)
            pv = _CL_PRIVACY.get(str(r.get("privacy_type") if r.get("privacy_type") is not None else "").strip().lower())
            name = str(r.get("name") or "?")[:40]
            if n is None or pv is None:
                res.miss(f"{cat} rule {name}", "a privacy type or strike count this version can't read",
                         r.get("privacy_type") if pv is None else r.get("max_strikes"))
                continue
            rules.append({"name": f"{'stall' if cat == 'stalled' else 'slow'}: {name}", "privacy": pv,
                          "categories": [cat], "strikes": int(n)})
    per_cat = collections.Counter(r["categories"][0] for r in rules)
    if not rules or (all(r["privacy"] == "any" for r in rules) and max(per_cat.values()) < 2):
        return
    rules.sort(key=lambda r: ("private", "public", "any").index(r["privacy"]))
    if len(rules) > STRIKE_RULES_MAX:
        res.miss("stall and slow rules", f"more than {STRIKE_RULES_MAX} rules: the first {STRIKE_RULES_MAX} kept",
                 len(rules))
        rules = rules[:STRIKE_RULES_MAX]
    res.put("queue_clean", "strike_rules", rules, "stall and slow rules (privacy type, max strikes)",
            "first match wins; queue_clean.strikes stays the fallback. Private torrents still keep seeding through "
            "keep_in_client_indexers")


def import_cleanuparr(res, db, opts):
    if not db:
        raise Abort("no Cleanuparr settings table found: import cleanuparr.db from its config folder")
    res.dropped.append(_SECRET_TABLES_NOTE["cleanuparr"])
    used_strikes = collections.OrderedDict()
    cats = collections.OrderedDict()
    qc = (db.get("queue_cleaner_configs") or [{}])[0]
    if qc:
        if qc.get("enabled") is not None and not qc["enabled"]:
            res.warn("Cleanuparr's queue cleaner is off in this database: its numbers are imported anyway, and "
                     "Queue cleaning only reports until you tick its removals")
        if qc.get("cron_expression"):
            res.miss("queue_cleaner.cron_expression", "the schedule is Settings → Schedule (Queue cleaning every 30 "
                     "minutes)", qc["cron_expression"])
        n = _imp_num(qc.get("failed_import_max_strikes"), 0)
        if n is not None:
            cats["failed_import"] = n > 0
            if n > 0:
                used_strikes["failed_import"] = int(n)
        n = _imp_num(qc.get("downloading_metadata_max_strikes"), 0)
        if n is not None:
            cats["metadata_stuck"] = n > 0
            if n > 0:
                used_strikes["metadata_stuck"] = int(n)
        if qc.get("failed_import_force_import"):
            res.miss("queue_cleaner.failed_import.force_import", "nothing is force-imported by itself: those "
                     "downloads are listed as needs you, and Force import… on the Queue page is a button you press", True)
        if qc.get("failed_import_pattern_mode"):
            res.miss("queue_cleaner.failed_import.patterns", "Queue cleaning sorts Radarr/Sonarr's own messages itself; "
                     "patterns are not copied")
        if _imp_num(qc.get("errored_max_strikes"), 1):
            res.miss("queue_cleaner.errored.max_strikes", "errored downloads: no rule of their own here",
                     qc["errored_max_strikes"])
        for k in ("failed_import_delete_private", "errored_delete_private"):
            if qc.get(k):
                res.warn("Cleanuparr deletes private torrents from the client: Optimizearr keeps the ones in "
                         "queue_clean.keep_in_client_indexers seeding. Name your private indexers there.")
        ig = _db_list(qc.get("ignored_downloads"))
    else:
        ig = []
    ig += _db_list(((db.get("general_configs") or [{}])[0]).get("ignored_downloads"))
    ig += _db_list(((db.get("download_cleaner_configs") or [{}])[0]).get("ignored_downloads"))
    if ig:
        _imp_ignore(res, list(dict.fromkeys(ig)), "ignored downloads")
    st = [r for r in db.get("stall_rules") or [] if r.get("enabled")]
    if db.get("stall_rules") is not None:
        cats["stalled"] = bool(st)
    if st:
        s = [int(_imp_num(r.get("max_strikes"), 0)) for r in st if _imp_num(r.get("max_strikes"), 0)]
        if s:
            used_strikes["stalled"] = min(s)
        if any(r.get("reset_strikes_on_progress") is not None for r in st):
            res.put("queue_clean", "reset_on_progress", any(bool(r.get("reset_strikes_on_progress")) for r in st),
                    "stall rules: reset strikes on progress")
        mx = [_imp_num(r.get("max_completion_percentage"), 1, 99) for r in st]
        mx = [x for x in mx if x]
        if mx:
            res.put("queue_clean", "never_above_percent", max(mx), "stall rules: max completion %")
        if any(_imp_num(r.get("min_completion_percentage"), 1, 100) for r in st):
            res.miss("stall rules: min completion %", "completion ranges: one range here (never_above_percent); "
                     "a lower bound is not copied")
    sl = [r for r in db.get("slow_rules") or [] if r.get("enabled")]
    if db.get("slow_rules") is not None:
        cats["slow"] = bool(sl)
    if sl:
        _imp_slow_blocklist(res, "slow rules")
        if (db.get("seeker_configs") or [{}])[0].get("search_enabled") in (0, False):
            res.miss("seeker: search after a removal", "Cleanuparr's search is off, but a slow torrent queue cleaning "
                     "removes is searched again. To stop that: Settings → Rules → Queue cleaning rules, Blocklisting slow "
                     "torrents and searching again", False)
        s = [int(_imp_num(r.get("max_strikes"), 0)) for r in sl if _imp_num(r.get("max_strikes"), 0)]
        if s:
            used_strikes["slow"] = min(s)
        kb = [_imp_kbps(r.get("min_speed")) for r in sl]
        kb = [x for x in kb if x]
        if kb:
            res.put("queue_clean", "slow_min_kbps", max(kb), "slow rules: min speed", "KB/s")
        h = [_imp_num(r.get("max_time_hours"), 1) for r in sl]
        h = [x for x in h if x]
        if h:
            res.put("queue_clean", "slow_max_hours", min(h), "slow rules: max time (hours)")
        gb = [_imp_size_gb(r.get("ignore_above_size")) for r in sl]
        gb = [x for x in gb if x]
        if gb:
            res.put("queue_clean", "ignore_above_gb", min(gb), "slow rules: ignore above size")
        alt = [r.get("ignore_while_alt_speed_active") for r in sl if r.get("ignore_while_alt_speed_active") is not None]
        if alt:
            res.put("queue_clean", "slow_pause_on_limits", any(bool(x) for x in alt),
                    "slow rules: ignore while alternate speed is on")
        if len(sl) > 1:
            res.miss("slow rules: speed and time", "several slow rules: one speed and time here (the strictest "
                     "kept); their strikes become strike_rules", ", ".join(str(r.get("name") or "?") for r in sl))
    _cleanuparr_strike_rules(res, st, sl)
    for k, v in cats.items():
        res.put("queue_clean.categories", k, v, f"queue cleaner ({k})")
    if used_strikes:
        res.put("queue_clean", "strikes", used_strikes, "max strikes", "per category")
    if any(r.get("enabled") for r in db.get("content_blocker_configs") or []):
        res.mapped.append({"from": "malware blocker", "to": "queue_clean.content_blocker", "value": True,
                           "note": "built in and on by default (data/malware-patterns.json, pinned): blocklists "
                                   "from addresses are never fetched"})
    if any(_db_list(r.get("ignored_downloads")) for r in db.get("content_blocker_configs") or []):
        res.miss("malware blocker: ignored downloads", "not copied: a download it left alone is checked for malware here "
                 "like any other")
    if any(r.get("connectivity_check_enabled") for r in db.get("general_configs") or []):
        res.miss("general: internet check", "not copied: there is no test of the internet connection before a run here")
    for t, what in (("deluge_seeding_rules", "Deluge"), ("transmission_seeding_rules", "Transmission")):
        if db.get(t):
            res.miss(f"seeding rules for {what}", "not copied: seed goals here are for qBittorrent, as a button you press",
                     ", ".join(str(r.get("name") or "?") for r in db[t][:8]))
    for r in db.get("q_bit_seeding_rules") or []:
        res.miss(f"seeding rule {r.get('name') or '?'}", "seed goals: the page's Remove done seeding is a button "
                 "you press (qbit_writes.seed_goal_and for private trackers); rules by category or tracker and "
                 "scheduled deletes are not copied")
    for t, what in (("dead_torrent_configs", "dead torrents: Remove unregistered is a page button; no move step"),
                    ("unlinked_configs", "unlinked downloads: torrent-audit lists them; nothing moves them")):
        if any(r.get("enabled") for r in db.get(t) or []):
            res.miss(t.replace("_configs", "").replace("_", " "), what)
    for r in db.get("orphaned_files_configs") or []:
        if not r.get("enabled"):
            continue
        h = _imp_num(r.get("purge_after_hours"), 1)
        if h:
            days = max(QUARANTINE_EXPIRE_MIN, int(math.ceil(h / 24)))
            res.put("quarantine", "expire_days", days, "orphaned files: purge after (hours)",
                    f"at least {QUARANTINE_EXPIRE_MIN} days; nothing is deleted on a schedule here: Empty expired… "
                    "is a page button")
        if r.get("exclude_patterns") and _db_list(r["exclude_patterns"]):
            res.miss("orphaned files: exclude patterns", "no exclude list for untracked files")
    sk = (db.get("seeker_configs") or [{}])[0]
    acc = _SweepAcc()
    if sk:
        if sk.get("quiet_hours_enabled"):
            a, b = _imp_hhmm(sk.get("quiet_hours_start")), _imp_hhmm(sk.get("quiet_hours_end"))
            if a and b and a != b:
                res.put("sweep", "quiet_hours", f"{a}-{b}", "seeker: quiet hours")
        g = _imp_num(sk.get("post_release_grace_hours"), 1)
        if g:
            res.put("sweep", "release_grace_days", int(math.ceil(g / 24)), "seeker: post-release grace (hours)",
                    "rounded up to days")
        iv = _imp_num(sk.get("search_interval"), 1)
        if iv:
            acc.pause.append(int(iv) * 60)
        if sk.get("selection_strategy"):
            res.miss("seeker: selection strategy", "the upgrade search ranks by watched titles and the largest gain (its "
                     "custom-format score search is that strategy)", sk["selection_strategy"])
    for r in db.get("seeker_instance_configs") or []:
        if not r.get("enabled"):
            continue
        if _imp_num(r.get("active_download_limit"), 1):
            acc.maxq.append(int(_imp_num(r["active_download_limit"], 1)))
        if _imp_num(r.get("min_cycle_time_days"), 1):
            acc.recheck.append(int(_imp_num(r["min_cycle_time_days"], 1)))
        if _imp_num(r.get("recent_grab_window_hours"), 1):
            res.put("sweep", "skip_recent_grab_days", int(math.ceil(_imp_num(r["recent_grab_window_hours"], 1) / 24)),
                    "seeker: recent grab window (hours)", "rounded up to days")
        acc.incl += _db_list(r.get("include_tags"))
        acc.excl += _db_list(r.get("skip_tags"))
        if r.get("rest_units_enabled"):
            res.mapped.append({"from": "seeker: rest units", "to": "sweep.snooze_after / snooze_days", "value": None,
                               "note": "the sweep snoozes titles that keep failing (defaults kept)"})
    acc.emit(res, "seeker: ")
    if (db.get("general_configs") or [{}])[0].get("dry_run"):
        res.mapped.append({"from": "general: dry run", "to": "(the default)", "value": True,
                           "note": "Queue cleaning only reports until you tick its removals"})


def import_qbit_manage(res, obj, opts):
    if not isinstance(obj, dict) or not ({"commands", "qbt", "settings", "share_limits", "tracker"} & set(obj)):
        raise Abort("this is not a qbit_manage config.yml (no commands:, qbt:, settings: or share_limits:)")
    s = obj.get("settings") or {}
    used = set()
    if _imp_num(s.get("rem_unregistered_grace_minutes"), 0) is not None:
        used.add("rem_unregistered_grace_minutes")
        h = int(math.ceil(_imp_num(s["rem_unregistered_grace_minutes"], 0) / 60))
        res.put("qbit_writes", "unregistered_wait_hours", max(0, min(720, h)),
                "settings.rem_unregistered_grace_minutes", "minutes rounded up to hours")
    if "rem_unregistered_max_torrents" in s:
        used.add("rem_unregistered_max_torrents")
        res.miss("settings.rem_unregistered_max_torrents", "Remove unregistered stops itself when a large share "
                 "of a tracker's torrents look unregistered at once (qbit_writes.unregistered_outage_share)",
                 s["rem_unregistered_max_torrents"])
    if s.get("rem_unregistered_ignore_list"):
        used.add("rem_unregistered_ignore_list")
        res.miss("settings.rem_unregistered_ignore_list", "no ignore list for tracker messages")
    for k, sig in (("tracker_error_tag", "tracker_error_tag"), ("nohardlinks_tag", "nohl_tag")):
        if k in s:
            used.add(k)
            if isinstance(s[k], str) and _QB_TAG.match(s[k]):
                res.put("qbit_writes.signals", sig, s[k], f"settings.{k}",
                        "the tag the qbit-signals job sets (report only until you turn it on)")
            elif s[k]:
                res.miss(f"settings.{k}", "not a qBittorrent tag name this version takes", s[k])
    for k in ("stalled_tag", "private_tag", "share_limits_tag"):
        if k in s:
            used.add(k)
            if s[k]:
                res.miss(f"settings.{k}", "no signal tag of this kind here (qbit-signals tags dead, noHL and tracker "
                         "error torrents)", s[k])
    _imp_left(res, s, used, "settings.", "a qbit_manage behavior with no counterpart here")
    c = obj.get("commands") or {}
    if "dry_run" in c:
        res.mapped.append({"from": "commands.dry_run", "to": "(the default)", "value": c["dry_run"],
                           "note": "every qBittorrent write here is a page button behind a confirm page"})
    for k in ("rem_unregistered", "rem_orphaned", "share_limits", "tag_update", "recheck"):
        if c.get(k):
            res.miss(f"commands.{k}", "scheduled qBittorrent changes: here each is a page button you press (the "
                     "tag jobs and category moves are the scheduled writers, each off until you turn it on)")
    for k, job in (("tag_tracker_error", "qbit-signals"), ("tag_nohardlinks", "qbit-signals"),
                   ("cat_update", "qbit-category")):
        if c.get(k):
            res.miss(f"commands.{k}", f"a writer: turn the {job} job on yourself on Settings → Schedule (it only "
                     "reports until then)")
    tr = obj.get("tracker")
    if isinstance(tr, dict) and tr:
        res.miss("tracker", "per-tracker tag names: Tag by tracker uses each tracker's host (qbit_writes."
                 "tracker_tag_prefix in front); categories per tracker are not copied",
                 ", ".join(str(k) for k in list(tr)[:8]))
    _qbm_nohardlinks(res, obj.get("nohardlinks"))
    _qbm_cat_change(res, obj.get("cat_change"))
    for k, why in (("cat", "category paths: Radarr and Sonarr's download clients set these"),
                   ("share_limits", "share limits: never lowered here; seed goals are the page's Remove done "
                                    "seeding button"),
                   ("directory", "folders: set qbit.path_map on Settings → Integrations to map qBittorrent's "
                                 "paths")):
        if obj.get(k):
            res.miss(k, why)
    rb = obj.get("recyclebin") or {}
    if isinstance(rb, dict) and _imp_num(rb.get("empty_after_x_days"), 1):
        d = max(QUARANTINE_EXPIRE_MIN, min(QUARANTINE_EXPIRE_MAX, int(_imp_num(rb["empty_after_x_days"], 1))))
        res.put("quarantine", "expire_days", d, "recyclebin.empty_after_x_days",
                "days a quarantined file waits before Empty expired… (a page button) may delete it")
        if rb.get("save_torrents"):
            res.miss("recyclebin.save_torrents", "saving .torrent files (they hold your passkeys) is never done")
    orp = obj.get("orphaned") or {}
    if isinstance(orp, dict) and orp.get("exclude_patterns"):
        res.miss("orphaned.exclude_patterns", "no exclude list for untracked files")
    _imp_left(res, obj, {"commands", "qbt", "settings", "tracker", "cat", "cat_change", "nohardlinks",
                         "share_limits", "recyclebin", "orphaned", "directory", "apprise", "notifiarr", "webhooks"},
              "")
    for k in ("apprise", "notifiarr", "webhooks"):
        if obj.get(k):
            res.miss(k, "notifications: Settings → Notifications (addresses are saved as keys)")


def _qbm_nohardlinks(res, nh):
    """qbit_manage's nohardlinks (a list of categories, or {category: {exclude_tags}} with global_options) ->
    qbit_writes.signals nohl_categories / nohl_exclude_tags"""
    if not nh:
        return
    if isinstance(nh, list):
        nh = collections.OrderedDict((str(x), None) for x in nh)
    if not isinstance(nh, dict):
        res.miss("nohardlinks", "not a list or map of categories")
        return
    cats, tags = [], []
    for k, v in nh.items():
        conf = v if isinstance(v, dict) else {}
        if isinstance(conf.get("exclude_tags"), list):
            tags += [str(t) for t in conf["exclude_tags"] if isinstance(t, str) and 0 < len(t) <= 64]
        if k == "global_options":
            continue
        if _QB_CATEGORY.match(str(k)):
            cats.append(str(k))
        else:
            res.miss(f"nohardlinks.{k}", "not a qBittorrent category name this version takes")
    if cats:
        res.put("qbit_writes.signals", "nohl_categories", list(dict.fromkeys(cats))[:100], "nohardlinks",
                "the categories qbit-signals checks for a missing library hardlink")
    if tags:
        res.put("qbit_writes.signals", "nohl_exclude_tags", list(dict.fromkeys(tags))[:100],
                "nohardlinks exclude_tags", "every category's and global_options' together")


def _qbm_cat_change(res, cc):
    """qbit_manage's cat_change ({old: new} or {old: {new_cat, delay_minutes}}) -> qbit_writes.category_moves.rules
    (the rules only: category_moves.enabled stays yours)"""
    if not cc:
        return
    if not isinstance(cc, dict):
        res.miss("cat_change", "not a map of old to new categories")
        return
    rules = []
    for old, v in cc.items():
        new, delay = (v.get("new_cat"), v.get("delay_minutes")) if isinstance(v, dict) else (v, None)
        old, new = str(old), str(new) if new is not None else ""
        ok = lambda x: _QB_CATEGORY.match(x) and ".." not in x      # noqa: E731
        if not (ok(old) and ok(new)) or old == new:
            res.miss(f"cat_change.{old}", "not two different qBittorrent category names this version takes", new)
            continue
        r = collections.OrderedDict([("from", old), ("to", new)])
        d = _imp_num(delay, 0)
        if d:
            r["min_hours"] = min(8760, int(math.ceil(d / 60)))
        rules.append(r)
    circle = category_moves_circle_words(rules[:50])
    if circle:
        res.miss("cat_change", circle.partition(". Take")[0])
    elif rules:
        res.put("qbit_writes.category_moves", "rules", rules[:50], "cat_change",
                "here only finished torrents no app still queues move, never a cross-seed's shared files; delay "
                "minutes rounded up to hours. Turn category_moves on yourself")


# ---- Maintainerr (one rule group's YAML export)
_MAINT_SERVERS = ("plex", "jellyfin", "emby", "tautulli")


def _maint_value(rule):
    cv = rule.get("customValue") if isinstance(rule.get("customValue"), dict) else {}
    t, v = str(cv.get("type") or "").lower().replace(" ", "_"), cv.get("value")
    if t == "custom_days":
        return "days", _imp_num(v, 0)
    if t == "number":
        return "number", _imp_num(v)
    if t == "bool":
        return "bool", str(v).lower() == "true"
    return t or None, v


# Maintainerr's rules are positive filters (a title matching them is a candidate); Leaving Soon's fixed properties keep
# a title out unless it matches, which is the same thing. Only the arr's ratings are read here: a Plex IMDb or TMDb
# rating maps onto Radarr's copy of the same rating (the same 0-10 scale); other media-server ratings don't map
_MAINT_ARR_RATINGS = {"rating": None, "imdbRating": "imdb", "tmdbRating": "tmdb", "traktRating": "trakt",
                      "metacriticRating": "metacritic", "rottenTomatoesRating": "rottenTomatoes"}
_MAINT_PLEX_RATINGS = {"rating_imdb": "imdb", "rating_tmdb": "tmdb"}
_MAINT_RES = {"4k": "2160p", "uhd": "2160p", "2160": "2160p", "1440": "1440p", "1080": "1080p", "720": "720p",
              "576": "576p", "480": "480p", "sd": "480p", "360": "360p"}
_MAINT_PROP_NOTE = {"genres_in": "compared with Radarr/Sonarr's genres", "genres_not_in": "compared with Radarr/Sonarr's genres",
                    "labels_in": "Plex labels (Jellyfin and Emby: tags)",
                    "labels_not_in": "Plex labels (Jellyfin and Emby: tags)",
                    "skip_in_playlists": "on no playlist of the media server's",
                    "skip_in_collections": "in no other collection of the media server's",
                    "resolution_in": "every file is one of these", "video_codec_in": "every file is one of these",
                    "rating_below": "Radarr/Sonarr's copy of the rating (rating_source), not the media server's",
                    "rating_above": "Radarr/Sonarr's copy of the rating (rating_source), not the media server's"}


def _maint_prop(res, props, srv, prop, act, kind, val, frm, app):
    """one Maintainerr rule onto a Leaving Soon property (props, in place) -> True when it maps"""
    contains, excludes = act in ("CONTAINS", "CONTAINS_PARTIAL", "EQUALS"), act in ("NOT_CONTAINS",
                                                                                    "NOT_CONTAINS_PARTIAL", "NOT_EQUALS")

    def add(k, v):
        lst = props.setdefault(k, [])
        if v not in lst and len(lst) < 100:
            lst.append(v)
    ratings = _MAINT_ARR_RATINGS if srv in ("radarr", "sonarr") else _MAINT_PLEX_RATINGS if srv == "plex" else {}
    if prop in ratings and kind == "number" and act in ("SMALLER", "BIGGER"):
        src = ratings[prop]
        if not val or val <= 0 or (src and app != "radarr"):
            return False
        if src and props.get("rating_source", src) != src:
            res.miss(frm, "one rating source per library: the first one is kept", src)
            return True
        k = "rating_below" if act == "SMALLER" else "rating_above"
        props[k] = val if k not in props else (min if k == "rating_below" else max)(props[k], val)   # both must hold
        if src:
            props["rating_source"] = src
        return True
    if prop in ("genre", "genres") and isinstance(val, str) and val.strip() and (contains or excludes):
        add("genres_in" if contains else "genres_not_in", val.strip()[:100])
        return True
    if srv == "plex" and prop in ("labels", "label") and isinstance(val, str) and val.strip() and (contains or excludes):
        add("labels_in" if contains else "labels_not_in", val.strip()[:100])
        return True
    none_of = (act == "EQUALS" and kind == "number" and val == 0) or (act == "SMALLER" and kind == "number" and val == 1)
    if srv == "plex" and prop in ("playlists", "sw_playlists") and none_of:
        props["skip_in_playlists"] = True
        return True
    if srv == "plex" and prop in ("collections", "sw_collections") and none_of:
        props["skip_in_collections"] = True
        return True
    if prop in ("fileVideoResolution", "videoResolution", "resolution") and contains and val is not None:
        r = str(val).strip().lower()
        r = _MAINT_RES.get(r.rstrip("p"), r if r in LS_RESOLUTIONS else None)
        if r:
            add("resolution_in", r)
            return True
        return False
    if prop in ("fileVideoCodec", "videoCodec") and contains and isinstance(val, str) and ls_codec(val):
        add("video_codec_in", ls_codec(val))
        return True
    return False


def _maint_op(r):
    return str(r.get("operator") or "").upper() if isinstance(r, dict) else ""


def _maint_and_joined(sections, si):
    """would leaving one rule of rule group si out widen what Maintainerr picked? Yes when the rule is joined with
    AND to another rule of its group, or a one-rule group is joined with AND to the group before or after it. A
    missing operator counts as AND; only OR on every side is safe (leaving out an OR branch picks fewer titles)."""
    rs = [r for r in sections[si] if isinstance(r, dict)]
    if len(rs) > 1:
        return any(_maint_op(r) != "OR" for r in rs[1:])
    joins = []
    if si > 0 and rs:
        joins.append(_maint_op(rs[0]))
    nxt = [r for r in sections[si + 1] if isinstance(r, dict)] if si + 1 < len(sections) else []
    if nxt:
        joins.append(_maint_op(nxt[0]))
    return any(j != "OR" for j in joins)


def _maint_miss_why(prop, app):
    """why a Maintainerr rule maps onto nothing, in words that point at the nearest setting"""
    if "rating" in prop.lower():
        if app == "radarr":
            return ("the media server's rating isn't read; Radarr/Sonarr's rating is the nearest match (rating_below or "
                    "rating_above with rating_source imdb, tmdb, trakt, metacritic or rottenTomatoes)")
        return "the media server's rating isn't read; Sonarr's one rating (rating_below or rating_above) is the nearest"
    return "no Leaving Soon rule does this (studios, bitrate, languages, release dates and the like are not rules here)"


def _ls_section(model, lib, given):
    if given:
        return given
    cur = ((model.c.get("leaving_soon") or {}).get("libraries") or {}).get(lib)
    return cur.get("section") if isinstance(cur, dict) and cur.get("section") else None


def import_maintainerr(res, obj, opts):
    if not isinstance(obj, dict) or not isinstance(obj.get("rules"), list):
        raise Abort("this is not a Maintainerr rule export (no mediaType: and rules:)")
    mt = str(obj.get("mediaType") or "").upper()
    app = "radarr" if mt in ("MOVIES", "MOVIE") else "sonarr" if mt in ("SHOWS", "SHOW", "SEASONS", "EPISODES") \
        else None
    if app is None:
        raise Abort(f"Maintainerr mediaType {mt or '?'}: only MOVIES and SHOWS can be imported")
    lib, why = import_target(res.model, app, getattr(opts, f"{app}_library", None))
    if not lib:
        res.miss("mediaType", why, mt)
        return
    where = f"leaving_soon.libraries.{lib}"
    rules = collections.OrderedDict()
    props = collections.OrderedDict()            # the fixed title properties (LS_PROP_KEYS)
    tags = []
    sections = []
    for sec in obj["rules"]:
        items = []
        if isinstance(sec, dict):
            for v in sec.values():
                items += v if isinstance(v, list) else []
        sections.append(items)
    for si, items in enumerate(sections):
        # a rule group whose AND condition can't be mapped is left out whole: the rest alone would pick more titles
        snap = (copy.deepcopy(res.blocks), copy.deepcopy(rules), copy.deepcopy(props), list(tags), len(res.mapped),
                len(res.unmapped))
        later = []
        for ri, r in enumerate(items):
            if not isinstance(r, dict):
                continue
            frm = f"rules.{si}.{ri} {r.get('firstValue')} {r.get('action')}"
            if str(r.get("operator") or "").upper() == "OR":
                res.warn("the rule group joins rules with OR. Here watched_more_than_days and "
                         "never_played_added_more_than_days each pick titles on their own; the other rules are "
                         "exclusions that every title must pass.")
            fv = str(r.get("firstValue") or "")
            srv, _, prop = fv.partition(".")
            srv, act = srv.lower(), str(r.get("action") or "").upper()
            kind, val = _maint_value(r)
            if r.get("lastValue"):
                res.miss(frm, "rules that compare two properties are not supported", r.get("lastValue"))
            elif srv in _MAINT_SERVERS and prop in ("lastViewedAt", "lastViewedAtByUser") and act == "BEFORE" \
                    and kind == "days" and val:
                rules["watched_more_than_days"] = val
                res.put(where, "watched_more_than_days", val, frm)
            elif srv in _MAINT_SERVERS and prop in ("lastViewedAt",) and act == "IN_LAST" and kind == "days" and val:
                rules["exclude_played_within_days"] = val
                res.put(where, "exclude_played_within_days", val, frm)
            elif srv in _MAINT_SERVERS and prop == "viewCount" and ((act == "EQUALS" and val == 0) or
                                                                     (act == "SMALLER" and val == 1)):
                rules["_never_played"] = True
                res.mapped.append({"from": frm, "to": f"{where}.never_played_added_more_than_days", "value": None,
                                   "note": "never played: joined with the added date rule"})
            elif prop in ("addDate", "date added") and act == "BEFORE" and kind == "days" and val:
                if srv in _MAINT_SERVERS:
                    rules["_added"] = val
                    res.mapped.append({"from": frm, "to": f"{where}.never_played_added_more_than_days",
                                       "value": val, "note": "added date: joined with the never played rule"})
                else:
                    res.put(where, "min_age_days", val, frm)
            elif srv in ("seerr", "overseerr", "jellyseerr") and prop == "requestDate" and act == "BEFORE" \
                    and kind == "days" and val:
                res.put(where, "not_requested_within_days", val, frm)
            elif srv in ("seerr", "overseerr", "jellyseerr") and prop == "isRequested" and kind == "bool" \
                    and act == "EQUALS" and val is False:
                res.mapped.append({"from": frm, "to": f"{where}.not_requested_within_days", "value": None,
                                   "note": "set not_requested_within_days to the days a request keeps a title"})
            elif prop == "watchlist_isWatchlisted" and kind == "bool" and act in ("EQUALS", "NOT_EQUALS"):
                if (act == "EQUALS") != bool(val):
                    res.put(where, "skip_watchlisted", True, frm)
                else:
                    res.miss(frm, "only titles on a watchlist: the opposite of skip_watchlisted")
            elif srv in ("radarr", "sonarr") and prop == "tags" and act in ("NOT_CONTAINS", "NOT_CONTAINS_PARTIAL"):
                if val:
                    tags.append(str(val))
                    later.append((frm, val))
            elif srv == "sonarr" and prop == "status" and act == "EQUALS" and str(val or "").lower() in \
                    ("ended", "continuing"):
                res.put(where, "sonarr_status", str(val).lower(), frm)
            elif srv in ("radarr", "sonarr") and prop in ("fileSize", "diskSizeEntireShow") and act == "BIGGER" \
                    and kind == "number" and val:
                res.put(where, "min_size_gb", round(val / 1024, 2), frm, "MB to GB")
            elif _maint_prop(res, props, srv, prop, act, kind, val, frm, app):
                later.append((frm, val))            # its row comes with the property, after every group
            else:
                res.miss(frm, _maint_miss_why(prop, app), val if not isinstance(val, dict) else None)
        if rules.get("_never_played") and not snap[1].get("_never_played") and not rules.get("_added"):
            rules.pop("_never_played")
            res.miss(f"rules.{si} never played", "Leaving Soon's never-played rule needs an added-date rule "
                     "(addDate BEFORE) in the same group: set never_played_added_more_than_days yourself")
        bad = [u["from"] for u in res.unmapped[snap[5]:]]
        if bad and _maint_and_joined(sections, si):
            left = [(m["from"], m["value"]) for m in res.mapped[snap[4]:]] + later
            res.blocks, rules, props, tags = snap[0], snap[1], snap[2], snap[3]
            del res.mapped[snap[4]:]
            names = ", ".join(" ".join(b.split(" ")[:2]) for b in bad[:3]) + (" ..." if len(bad) > 3 else "")
            for frm, val in left:
                if frm not in bad:
                    res.miss(frm, f"left out with rule group {si}: {names} couldn't be mapped and was joined with "
                             "AND, so the rest alone would pick more titles than Maintainerr did",
                             val if not isinstance(val, (dict, list)) else None)
            res.warn(f"Rule group {si} was left out: {names} couldn't be mapped, and its other rules without it "
                     "would make Leaving Soon pick more titles than Maintainerr did. Add a matching property by hand, "
                     "or leave this rule group out.")
    for k, v in props.items():
        res.put(where, k, v, "rules (" + k + ")", _MAINT_PROP_NOTE.get(k, ""))
    if rules.get("_never_played") and rules.get("_added"):
        res.put(where, "never_played_added_more_than_days", rules["_added"], "never played + added date")
    elif rules.get("_added"):
        res.put(where, "min_age_days", rules["_added"], "added date", "added more than this long ago")
    if tags:
        res.put(where, "keep_tags", sorted(set(tags), key=str.lower), "tags not containing",
                "titles with these arr tags are kept")
    _ls_finish(res, lib, getattr(opts, "movies_section" if app == "radarr" else "tv_section", None))
    res.warn("Maintainerr's export holds the rules only: its grace period, action and collection are not in the "
             "file. Leaving Soon stays off until you turn it on (grace_days 14, unmonitor only, never a delete).")


def _ls_finish(res, lib, section):
    """a leaving_soon library needs its media-server library name and a rule"""
    where = f"leaving_soon.libraries.{lib}"
    blk = ((res.blocks.get("leaving_soon") or {}).get("libraries") or {}).get(lib)
    if blk is None:
        return
    sec = _ls_section(res.model, lib, section)
    if sec:
        res.put(where, "section", sec, "(the library name)" if not section else "--section",
                "the media-server library this library's titles are in")
    else:
        res.blockers.append(f"{where}.section: the media-server library's name (Movies, TV Shows, ...)")
    cur = ((res.model.c.get("leaving_soon") or {}).get("libraries") or {}).get(lib)
    if not blk.get("server") and not (isinstance(cur, dict) and cur.get("server")):
        # written down, so the library never follows a default that moves when a media server is added or removed
        res.put(where, "server", ls_default_server(res.model.c), "(the default)",
                "the media server its collection is in")
    rule = ("watched_more_than_days", "never_played_added_more_than_days", "tag_schedules")
    if all(blk.get(k) is None for k in rule):
        cur = ((res.model.c.get("leaving_soon") or {}).get("libraries") or {}).get(lib) or {}
        if not any(cur.get(k) for k in rule):
            res.blockers.append(f"{where}: a watched_more_than_days, never_played_added_more_than_days or "
                                "tag_schedules rule")


# ---- Janitorr (application.yml)
def import_janitorr(res, obj, opts):
    if not isinstance(obj, dict) or not isinstance(obj.get("application"), dict):
        raise Abort("this is not a Janitorr application.yml (no application: block)")
    a = obj["application"]
    used = {"run-once", "leaving-soon-threshold-offset-percent"}
    if "dry-run" in a:
        used.add("dry-run")
        res.mapped.append({"from": "application.dry-run", "to": "(the default)", "value": a["dry-run"],
                           "note": "Leaving Soon is off until you turn it on, and deleting is a page button"})
    gd = _imp_days(a.get("leaving-soon"))
    if gd:
        used.add("leaving-soon")
        res.put("leaving_soon", "grace_days", gd, "application.leaving-soon",
                "here the grace runs from the day a title enters the collection")
    libs = {}
    for app in ("radarr", "sonarr"):
        lib, why = import_target(res.model, app, getattr(opts, f"{app}_library", None))
        if lib:
            libs[app] = lib
        else:
            res.miss(f"({APP_LABEL[app]} library)", why)
    md = a.get("media-deletion") if isinstance(a.get("media-deletion"), dict) else {}
    if md:
        used.add("media-deletion")
        for app, k in (("radarr", "movie-expiration"), ("sonarr", "season-expiration")):
            ex = md.get(k)
            if app not in libs or not isinstance(ex, dict) or not ex:
                continue
            tiers = []
            for pct, dur in ex.items():
                p, d = _imp_num(pct, 0, 100), _imp_days(dur)
                if p is not None and d:
                    tiers.append([p, d])
            if not tiers:
                continue
            tiers.sort()
            # Janitorr deletes nothing above its highest free-space step. Leaving Soon's disk_tiers only shorten a
            # day rule that already applies at any free space (ls_disk_tier_lib), so there is no "nothing above X %"
            # to map onto: proposing the steps would pick titles at free space where Janitorr picks none
            res.miss(f"application.media-deletion.{k}", "Janitorr acts only while free space is below "
                     f"{max(p for p, _ in tiers):g}%; Leaving Soon's disk_tiers only shorten day rules that apply at "
                     "any free space, so above that its rules would still pick titles Janitorr leaves alone. Set "
                     "watched_more_than_days and disk_tiers by hand if you want it",
                     ", ".join(f"{p:g}%: {d:g} d" for p, d in tiers))
    tb = a.get("tag-based-deletion") if isinstance(a.get("tag-based-deletion"), dict) else {}
    if tb and tb.get("enabled") is False:
        used.add("tag-based-deletion")
        res.miss("application.tag-based-deletion", "off in the file: its schedules are not copied")
        tb = {}
    mf = _imp_num(tb.get("minimum-free-disk-percent"), 0) if tb else None
    if tb and mf is not None and mf < 100:
        # like the expiry tables: Janitorr acts only while free space is below this; Leaving Soon's tag_schedules
        # apply at any free space (disk_tiers shortens only the watched and never-played day rules)
        used.add("tag-based-deletion")
        res.miss("application.tag-based-deletion", f"Janitorr acts only while free space is below {mf:g}%; Leaving "
                 "Soon's tag_schedules apply at any free space (disk_tiers shortens only the watched and "
                 "never-played day rules), so these schedules would pick more titles. Set tag_schedules by hand if "
                 "you want them", mf)
        tb = {}
    if tb:
        used.add("tag-based-deletion")
        sch = collections.OrderedDict()            # {"tag": days}, as Leaving Soon's tag_schedules reads it
        for x in tb.get("schedules") or []:
            d = _imp_days(x.get("expiration")) if isinstance(x, dict) and x.get("tag") else None
            if d is not None:
                sch[str(x["tag"]).strip().lower()] = d
        for app, lib in libs.items():
            if sch:
                res.put(f"leaving_soon.libraries.{lib}", "tag_schedules", sch, "application.tag-based-deletion")
    ed = a.get("episode-deletion") if isinstance(a.get("episode-deletion"), dict) else {}
    if ed:
        used.add("episode-deletion")
        n = _imp_num(ed.get("max-episodes"), 1, 100000)
        if "sonarr" in libs and ed.get("enabled", True) and n:
            where = f"leaving_soon.libraries.{libs['sonarr']}"
            res.put(where, "keep_latest_episodes", int(n), "application.episode-deletion.max-episodes",
                    "the seasons holding the newest episodes never leave")
            res.put(where, "per_season", True, "application.episode-deletion",
                    "keep_latest_episodes needs it: seasons are what leave")
            if ed.get("tag") or ed.get("max-age"):
                res.miss("application.episode-deletion (tag, max-age)", "the latest episodes are kept on every "
                         "series of the library, not only tagged ones, and without an age limit",
                         {"tag": ed.get("tag"), "max-age": ed.get("max-age")})
        if ed.get("clean-older-seasons"):
            res.miss("application.episode-deletion.clean-older-seasons", "whole older seasons are not removed by "
                     "tag")
    ex_tags = [str(x) for x in a.get("exclusion-tags") or [] if str(x).strip()] \
        if isinstance(a.get("exclusion-tags"), list) else []
    if ex_tags:
        used.add("exclusion-tags")
        for app, lib in libs.items():
            if lib in ((res.blocks.get("leaving_soon") or {}).get("libraries") or {}):
                res.put(f"leaving_soon.libraries.{lib}", "keep_tags", ex_tags, "application.exclusion-tags")
    if "whole-tv-show" in a:
        used.add("whole-tv-show")
        if "sonarr" in libs and a["whole-tv-show"] is False and \
                libs["sonarr"] in ((res.blocks.get("leaving_soon") or {}).get("libraries") or {}):
            res.put(f"leaving_soon.libraries.{libs['sonarr']}", "per_season", True, "application.whole-tv-show false",
                    "judge each season on its own")
    _imp_left(res, a, used, "application.")
    cl = obj.get("clients") if isinstance(obj.get("clients"), dict) else {}
    for ms in ("jellyfin", "emby"):
        c = cl.get(ms) if isinstance(cl.get(ms), dict) else {}
        if not c or not c.get("enabled", True):
            continue
        allow = [str(x).strip()[:100] for x in c.get("exclude-favorited-allowlist") or []
                 if isinstance(x, (str, int)) and not isinstance(x, bool) and str(x).strip()] \
            if isinstance(c.get("exclude-favorited-allowlist"), list) else []
        if c.get("exclude-favorited"):
            for app, lib in libs.items():
                if lib in ((res.blocks.get("leaving_soon") or {}).get("libraries") or {}):
                    res.put(f"leaving_soon.libraries.{lib}", "skip_favorites", True,
                            f"clients.{ms}.exclude-favorited")
                    if allow:
                        res.put(f"leaving_soon.libraries.{lib}", "favorites_users", allow[:100],
                                f"clients.{ms}.exclude-favorited-allowlist",
                                "only these users' favorites keep a title (names compared in memory)")
        elif allow:
            res.miss(f"clients.{ms}.exclude-favorited-allowlist", "exclude-favorited is off in the file: the "
                     "allowlist only counts with it")
        name = c.get("leaving-soon-movies") or c.get("leaving-soon-tv")
        if name and isinstance(name, str):
            res.put("leaving_soon", "collection", name[:100], f"clients.{ms}.leaving-soon-movies",
                    "one collection name for every library")
    for app in ("radarr", "sonarr"):
        c = cl.get(app) if isinstance(cl.get(app), dict) else {}
        if c.get("import-exclusions"):
            res.miss(f"clients.{app}.import-exclusions", "a writer setting (leaving_soon.delete.add_import_exclusion): "
                     "set it yourself with Leaving Soon's delete settings", True)
        for k in ("only-delete-files", "delete-empty-shows", "determine-age-by"):
            if k in c:
                res.miss(f"clients.{app}.{k}", "no setting here does the same", c[k])
    if (cl.get("jellyseerr") or {}).get("enabled") if isinstance(cl.get("jellyseerr"), dict) else False:
        res.miss("clients.jellyseerr", "Seerr is set up on Settings → Integrations (the seerr block); its address "
                 "and key were dropped")
    for app, lib in libs.items():
        _ls_finish(res, lib, getattr(opts, "movies_section" if app == "radarr" else "tv_section", None))
    for k in ("file-system", "logging"):
        if obj.get(k):
            res.miss(k, "Janitorr's own files and logs: nothing to import (Leaving Soon uses a media-server "
                        "collection, no symlinks)")


IMPORT_FORMATS = {"recyclarr": "yaml", "configarr": "yaml", "huntarr": "json-or-db", "newtarr": "json",
                  "neutarr": "json", "rangarr": "yaml", "upgradinatorr": "conf", "decluttarr": "yaml",
                  "cleanuparr": "db", "qbit_manage": "yaml", "maintainerr": "yaml", "janitorr": "yaml"}
IMPORT_LABEL = {"recyclarr": "Recyclarr", "configarr": "Configarr", "huntarr": "Huntarr", "newtarr": "NewtArr",
                "neutarr": "NeutArr", "rangarr": "Rangarr", "upgradinatorr": "Upgradinatorr",
                "decluttarr": "Decluttarr", "cleanuparr": "Cleanuparr", "qbit_manage": "qbit_manage",
                "maintainerr": "Maintainerr", "janitorr": "Janitorr"}


# the blocks an importer reads as maps: anything else in one is refused by name, before it is read
IMPORT_MAPS = {"decluttarr": ("general", "job_defaults", "jobs"), "qbit_manage": ("settings", "commands")}


def import_run(model, source, data, path=None, opts=None):
    """bytes of the other tool's file (or path, for a database on the command line) -> ImportResult"""
    if source not in IMPORT_SOURCES:
        raise Abort(f"--from is one of {', '.join(IMPORT_SOURCES)}")
    opts = opts or argparse.Namespace()
    res = ImportResult(source, model)
    fmt = IMPORT_FORMATS[source]
    is_db = (data is not None and data[:16] == SQLITE_MAGIC) or (data is None and path is not None)
    if is_db:
        if "db" not in fmt:
            raise Abort(f"this is a database: {IMPORT_LABEL[source]} is imported from its "
                        f"{'config file' if fmt != 'json' else 'JSON settings file'}")
        cols = _CLEANUPARR_COLUMNS if source == "cleanuparr" else _HUNTARR_COLUMNS
        db = import_read_db(data, path, cols)
        wal = import_db_wal(data, path)
        if wal:
            res.warn(wal)
        if source == "cleanuparr":
            import_cleanuparr(res, db, opts)
        else:
            rows = db.get("app_configs") or []
            if not rows and db.get("settings") is not None and "app_configs" not in db:
                res.dropped.append(_SECRET_TABLES_NOTE["huntarr2"])
                import_huntarr2_db(res, db)
                return res
            res.dropped.append(_SECRET_TABLES_NOTE["huntarr"])
            if not rows:
                raise Abort("no app_configs table (Huntarr 9) or settings table (Huntarr2): this is not a Huntarr "
                            "database")
            obj = collections.OrderedDict()
            for r in rows:
                try:
                    conf = json.loads(r.get("config_data") or "{}")
                except ValueError:
                    res.miss(f"app_configs {r.get('app_type')}", "its settings are not JSON")
                    continue
                obj[str(r.get("app_type") or "?")] = import_drop_walk(conf, res.dropped, (str(r.get("app_type")),))
            import_huntarr(res, obj, opts)
        return res
    if fmt == "db":
        raise Abort(f"{IMPORT_LABEL[source]} keeps its settings in a database: import cleanuparr.db (its config "
                    "folder), not a text file")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Abort("the file is not UTF-8 text")
    if source == "upgradinatorr":
        import_upgradinatorr(res, text, opts)
        return res
    if fmt in ("json", "json-or-db"):
        try:
            obj = json.loads(text, object_pairs_hook=collections.OrderedDict)
        except ValueError as e:
            raise Abort(f"not a JSON settings file ({e})")
        if source == "huntarr" and isinstance(obj, dict) and isinstance(obj.get("settings"), list):
            # Huntarr2's [{"key": name, "value": v}] rows -> {name: v}, so the secret rule sees each setting's name
            obj["settings"] = collections.OrderedDict(
                (str(e["key"]), e.get("value")) for e in obj["settings"]
                if isinstance(e, dict) and isinstance(e.get("key"), (str, int)))
        obj = import_drop_walk(obj, res.dropped)
        import_huntarr(res, obj, opts)
        return res
    try:
        obj = yaml_load(text, res.dropped)
    except YamlError as e:
        raise Abort(f"can't read the YAML: {e}")
    for k in IMPORT_MAPS.get(source, ()) if isinstance(obj, dict) else ():
        if obj.get(k) is not None and not isinstance(obj[k], dict):
            raise Abort(f"{k}: is not a map of settings (name: value lines), as {IMPORT_LABEL[source]}'s file has it")
    {"recyclarr": import_recyclarr, "configarr": import_recyclarr, "rangarr": import_rangarr,
     "decluttarr": import_decluttarr, "qbit_manage": import_qbit_manage, "maintainerr": import_maintainerr,
     "janitorr": import_janitorr}[source](res, obj, opts)
    return res


def cmd_import(model, args):
    """read-only: another tool's settings file -> the matching Optimizearr settings (a proposal). Nothing is written"""
    src = args.source
    if args.file == "-":
        lim = IMPORT_MAX_DB_BYTES
        data = sys.stdin.buffer.read(lim + 1)
        if len(data) > lim:
            raise Abort(f"the file is larger than {lim // (1024 * 1024)} MiB: not a settings file")
        if data[:16] != SQLITE_MAGIC and len(data) > IMPORT_MAX_BYTES:
            raise Abort(f"the file is larger than {IMPORT_MAX_BYTES // 1024} KiB: not a settings file")
        res = import_run(model, src, data, None, args)
    else:
        try:
            with open(args.file, "rb") as fh:
                head = fh.read(16)
                if head == SQLITE_MAGIC:
                    if os.path.getsize(args.file) > IMPORT_MAX_DB_BYTES:
                        raise Abort(f"the database is larger than {IMPORT_MAX_DB_BYTES // (1024 * 1024)} MiB")
                    res = import_run(model, src, None, args.file, args)
                else:
                    rest = fh.read(IMPORT_MAX_BYTES + 1 - 16)
                    if len(head) + len(rest) > IMPORT_MAX_BYTES:
                        raise Abort(f"the file is larger than {IMPORT_MAX_BYTES // 1024} KiB: not a settings file")
                    res = import_run(model, src, head + rest, None, args)
        except OSError as e:
            raise Abort(f"can't read {args.file}: {e.strerror or e}")
    out = res.as_json()
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
        return 0
    print(f"IMPORT from {IMPORT_LABEL[src]} (it only reads: nothing was written)\n")
    prop = out["proposal"]
    if prop["blocks"] or prop["instances"]:
        print("PROPOSED SETTINGS (stage them on Settings → Import, or add them to config/instances.json yourself):")
        shown = collections.OrderedDict(prop["blocks"])
        if prop["instances"]:
            shown["instances"] = prop["instances"]
        print(json.dumps(shown, indent=1, ensure_ascii=False))
        if any(import_joins(tuple(str(r["to"]).split("."))) for r in out["mapped"]):
            print("The lists of what to leave alone (tags, trackers, clients) are added to yours when you stage them. By "
                  "hand: add these names to your list, don't replace it.")
    else:
        print("PROPOSED SETTINGS: none (nothing in the file maps onto a setting this version has)")
    sections = (("MAPPED", out["mapped"], lambda r: f"  {r['from']} -> {r['to']}"
                 + (f" = {json.dumps(r['value'], ensure_ascii=False)}" if r["value"] is not None else "")
                 + (f"   ({r['note']})" if r["note"] else "")),
                ("COULDN'T MAP", out["unmapped"], lambda r: f"  {r['from']}"
                 + (f" = {json.dumps(r['value'], ensure_ascii=False)[:80]}" if r["value"] is not None else "")
                 + f": {r['why']}"),
                ("DROPPED (keys, passwords, user names and addresses: never read into the proposal)",
                 out["dropped"], lambda r: f"  {r}"),
                ("BEFORE YOU STAGE", out["blockers"], lambda r: f"  set {r}"),
                ("WARNINGS", out["warnings"], lambda r: f"  ! {r}"))
    for title, rows, fmt in sections:
        if rows:
            print(f"\n{title}:")
            for r in rows:
                print(fmt(r))
    return 0


