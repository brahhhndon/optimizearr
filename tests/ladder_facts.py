"""What a rendered Ladder says, as facts a test can check: its rows in order, the lines where upgrades stop, and the
forms each of them holds with what they post. It reads the data hooks the page keeps (the contract at the top of
service_parts/24_ladder_editor.py), names, ids and form fields: never a CSS class, a tag, the order of the cells or a
sentence. So a redraw breaks a test only when a fact changed.

    from ladder_facts import Ladder, read

    L = Ladder(S.render_ladder(S.ladder_view(svc, "sonarr")))
    L.keys("rank")                       # the x265 ranks, best first
    L.row("qxr").score, .now, .staged    # its score with the staged changes, its score today (None: the same), ...
    L.row("qxr").move("up").sends()      # the fields its ▲ posts
    L.lines[0].at, .profiles             # where upgrades stop, for which profiles
    L.section("lmove").forms             # a tool of the page, by its id
    read(S._ladder_controls(r, v)).forms # a part of the page on its own"""
import html.parser
import re

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
KINDS = ("rank", "x264", "large", "legacy", "own", "none", "lq")       # every data-kind the contract names


def squash(words):
    """the words as a reader sees them: runs of spaces (a no-break one too) are one"""
    return re.sub(r"\s+", " ", words).strip()


def lacks(words, *things):
    """which of these names and numbers the words leave out: what a sentence must tell, in whatever words it does"""
    return [str(x) for x in things if (f"{x:,}" if isinstance(x, int) else str(x)) not in words]


def number(v):
    return int(v) if re.fullmatch(r"-?\d+", v or "") else None


class Node:
    """one element: its attributes and what is in it"""
    def __init__(self, tag, attrs, up=None):
        self.tag, self.attrs, self.up, self.kids = tag, attrs, up, []

    def __contains__(self, name):
        return name in self.attrs

    def get(self, name, default=None):
        return self.attrs.get(name, default)

    def walk(self):
        """every element in it, in the page's order (not itself)"""
        for k in self.kids:
            if isinstance(k, Node):
                yield k
                yield from k.walk()

    def all(self, tag=None, **attrs):
        """the elements in it with this tag and these attributes (data_key="qxr" is data-key; True: any value)"""
        want = {k.rstrip("_").replace("_", "-"): v for k, v in attrs.items()}
        return [n for n in self.walk() if (tag is None or n.tag == tag)
                and all(k in n.attrs and (v is True or n.attrs[k] == v) for k, v in want.items())]

    def over(self):
        """the elements it is in, nearest first"""
        n = self.up
        while n is not None:
            yield n
            n = n.up

    @property
    def raw(self):
        return "".join(k if isinstance(k, str) else k.raw for k in self.kids)

    @property
    def text(self):
        return squash(self.raw)

    @property
    def spoken(self):
        """its words and every title and aria-label in it: what the page tells about it, wherever it puts it"""
        return squash(" ".join([self.raw] + [n.attrs[a] for n in [self, *self.walk()] for a in ("title", "aria-label")
                                             if a in n.attrs]))

    @property
    def forms(self):
        return [Form(n) for n in self.all("form")]

    @property
    def links(self):
        return [Link(n) for n in self.all("a", href=True)]

    @property
    def hrefs(self):
        return [a.href for a in self.links]

    def form(self, action, **fields):
        """its one form that posts to `action` with these hidden fields"""
        got = self.forms_to(action, **fields)
        if len(got) != 1:
            raise AssertionError(f"{len(got)} forms post {fields} to {action}, not one: {[f.hidden for f in got]}")
        return got[0]

    def forms_to(self, action, **fields):
        want = {k.rstrip("_"): v for k, v in fields.items()}
        return [f for f in self.forms if f.action == action and all(f.hidden.get(k) == v for k, v in want.items())]


class Link:
    def __init__(self, node):
        self.node, self.href, self.text = node, node.get("href"), node.text
        self.current = node.get("aria-current") == "page"


class Form:
    """a form and what a press of it sends"""
    def __init__(self, node):
        self.node = node
        self.action, self.method = node.get("action", ""), (node.get("method") or "get").lower()
        self.inplace = "data-inplace" in node                  # the page script may send it
        self.hidden, self.typed, self.ticks, self.places, self.picked, self.labels = {}, {}, {}, {}, {}, {}
        self.buttons = []
        mine = list(node.walk())
        if node.get("id"):                                     # a control elsewhere that belongs to it (form=)
            top = [node, *node.over()][-1]
            mine += [n for n in top.walk() if n.get("form") == node.get("id")]
        for n in mine:
            name = n.get("name")
            if n.tag == "input" and name:
                kind = (n.get("type") or "text").lower()
                if kind == "hidden":
                    self.hidden[name] = n.get("value", "")
                elif kind == "checkbox":
                    self.ticks.setdefault(name, {})[n.get("value", "on")] = "checked" in n
                else:
                    self.typed[name] = n.get("value", "")
                    self.labels[name] = n
            elif n.tag == "select" and name:
                opts = n.all("option")
                self.places[name] = [(o.get("value", o.text), o.text, number(o.get("data-score"))) for o in opts
                                     if not (o.get("value") == "" and "disabled" in o)]
                self.picked[name] = next((o.get("value", o.text) for o in opts if "selected" in o), None)
                self.labels[name] = n
            elif n.tag == "button":
                self.buttons.append(n)

    def offers(self, name="place"):
        """the values its list offers (never the "move to…" line, which can't be sent)"""
        return [v for v, _, _ in self.places.get(name, ())]

    def choice(self, value, name="place"):
        """the words of one of its list's choices"""
        return next(w for v, w, _ in self.places[name] if v == value)

    def sends(self, **typed):
        """the body a press posts: its hidden fields, what is typed and picked, each changed by `typed`"""
        out = dict(self.typed)
        out.update({k: v for k, v in self.picked.items() if v})
        for k, vals in self.ticks.items():
            on = [v for v, checked in vals.items() if checked]
            if on:
                out[k] = on[0] if len(on) == 1 else on
        return dict(out, **dict(self.hidden, **typed))


class Row:
    """one rank, label or format of the ladder"""
    def __init__(self, node):
        self.node = node
        self.key, self.kind, self.name = node.get("data-key"), node.get("data-kind"), node.get("data-name")
        self.id = node.get("id")
        self.score = number(node.get("data-score"))            # with the staged changes
        self.now = number(node.get("data-now"))                # today, where a staged change gives it another score
        self.level = node.get("data-lvl")                      # an x265 rank's level: the key of its first rank
        self.source = node.get("data-src")
        self.staged = "data-staged" in node
        self.change = node.get("data-staged") or None          # "new" or "gone": the staged side only has or lacks it
        self.files = number(node.get("data-files"))
        self.files_after = number(node.get("data-files-after"))
        self.counting = node.get("data-files-wait")            # "now" or "after": the count still being worked out

    def _mine(self, n):
        return next((x for x in n.over() if "data-kind" in x), None) is self.node

    @property
    def forms(self):
        return [Form(n) for n in self.node.all("form") if self._mine(n)]

    @property
    def hrefs(self):
        return [n.get("href") for n in self.node.all("a", href=True) if self._mine(n)]

    @property
    def text(self):
        return self.node.text

    @property
    def spoken(self):
        return self.node.spoken

    @property
    def tick(self):
        """whether it is ticked for a group move; None: it has no tick box"""
        got = [n for n in self.node.all("input", name="k") if self._mine(n)]
        return "checked" in got[0] if got else None

    def move(self, do):
        """its ▲ ("up"), ▼ ("down") or Set ("score") form, or the form of its Move list ("place"); None without one"""
        for f in self.forms:
            what = f.hidden.get("do") if f.hidden.get("do") in ("up", "down") else "place" if "place" in f.places \
                else "score" if "value" in f.typed else None
            if what == do and f.method == "post":
                return f
        return None

    def moves(self):
        """which of them it has"""
        return [d for d in ("up", "down", "place", "score") if self.move(d)]


class Line:
    """one line where upgrades stop"""
    def __init__(self, node, above):
        self.node, self.above = node, above                    # above: the keys of the rows drawn over it
        self.at = number(node.get("data-cut"))
        self.after = "data-count-after" in node                # the line the next Apply draws, else today's
        self.profiles = [p for p in (node.get("data-profiles") or "").split(" | ") if p]
        self.below = number(node.get("data-below"))
        self.below_after = number(node.get("data-below-after"))
        self.under = number(node.get("data-under"))
        self.counting = node.get("data-below-wait")
        self.text = node.text


class Reader(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.top = self.cur = Node("", {})

    def handle_starttag(self, tag, attrs):
        got = {}
        for k, v in attrs:
            got.setdefault(k, "" if v is None else v)          # the browser keeps an attribute's first copy
        n = Node(tag, got, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.cur = self.cur.up

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.up
        if n is not None and n.up is not None:                 # an end tag nothing opened is left out
            self.cur = n.up

    def handle_data(self, data):
        self.cur.kids.append(data)


def read(page):
    """a page, or a part of one, as a Node"""
    r = Reader()
    r.feed(page)
    r.close()
    return r.top


class Ladder(Node):
    """a rendered Ladder"""
    def __init__(self, page):
        top = read(page)
        super().__init__("", {}, None)
        self.kids = top.kids
        for k in self.kids:
            if isinstance(k, Node):
                k.up = self
        self.tables = self.all(data_oa="ladder")
        self.rows, self.lines = [], []
        for t in self.tables:
            for n in t.walk():
                if "data-kind" in n:
                    self.rows.append(Row(n))
                elif "data-cut" in n:
                    self.lines.append(Line(n, [r.key for r in self.rows]))

    def row(self, key):
        got = [r for r in self.rows if r.key == key]
        if len(got) != 1:
            raise AssertionError(f"{len(got)} rows for {key}, not one, in {self.keys()}")
        return got[0]

    def keys(self, *kinds):
        """the rows' keys in the page's order, of these kinds only (none named: all)"""
        return [r.key for r in self.rows if not kinds or r.kind in kinds]

    def staged_keys(self):
        return sorted(r.key for r in self.rows if r.staged)

    def section(self, sid):
        """a tool of the page by its id (lmove, own, lband…), or by its data-ladder name ("staged", "files")"""
        got = self.all(id=sid) or self.all(data_ladder=sid)
        if len(got) != 1:
            raise AssertionError(f"{len(got)} sections named {sid}, not one")
        return got[0]

    def shown(self, sid):
        """whether a tool is in view as the page opens: no closed fold is, or holds, it"""
        n = self.section(sid)
        return all("open" in x for x in [n, *n.over()] if x.tag == "details")

    def has(self, sid):
        return bool(self.all(id=sid) or self.all(data_ladder=sid))

    @property
    def main(self):
        """the page without its head, its header and its side menu"""
        return self.all("main")[0]

    @property
    def library(self):
        """the library whose ladder it is, from its own forms"""
        got = {f.hidden["instance"] for r in self.rows for f in r.forms if "instance" in f.hidden}
        if len(got) != 1:
            raise AssertionError(f"the rows' forms are for {sorted(got)}, not one library")
        return got.pop()

    @property
    def profiles(self):
        """the profiles it scores: {name: {until, until-now, min, step (numbers), copy, never, staged}}, from their
        hooks"""
        out = {}
        for n in self.all(data_profile=True):
            out[n.get("data-profile")] = dict(
                {k: number(n.get("data-" + k)) for k in ("until", "until-now", "min", "step")}, copy=n.get("data-copy"),
                never="data-never" in n, staged="data-staged" in n)
        return out

    @property
    def libraries(self):
        """the library switch: {library's link: whether it is the one shown}"""
        navs = self.all(role="navigation", aria_label="Library")
        return {a.href: a.current for n in navs for a in n.links}

    @property
    def said(self):
        """the result of the press that led here: (its words, where it is: a row's id, a section's id, or "top");
        None when there is none"""
        got = self.all(id="msg")
        if not got:
            return None
        for n in got[0].over():
            if "data-flash" in n:
                return got[0].text, n.get("data-flash")
            if n.get("id") and n.tag == "section" or n.get("id") == "convert":
                return got[0].text, n.get("id")
        return got[0].text, "top"

    @property
    def staged_list(self):
        """the Staged list: [(library or "", the change in words, its Unstage form)]"""
        out = []
        for n in self.section("staged").all(data_change=True):
            f = n.form("/changes/remove")
            words = n.text
            for b in f.node.all("button"):                     # the change's words, without its button's
                words = words.replace(b.text, "", 1) if words.startswith(b.text) else words[::-1].replace(
                    b.text[::-1], "", 1)[::-1]
            out.append((n.get("data-change"), squash(words), f))
        return out
