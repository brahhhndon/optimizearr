"""Small checks for the page's CSS and numbers, for tests that need to know what a browser would show.

    from _csscheck import css_has_rule, css_winner, first_number

    css_winner("div.sortp", "div.qf", "display")   # the selector whose rule sets display when both match one element
    first_number(html, "{n} missing")               # 2, from "... 2 missing ..." in the page's text

css_winner reads service.CSS: the rules outside any @media block (rules inside @supports count; a browser that runs
the page supports them), or, with media="(max-width:47.5em)", the rules inside that @media block as well. It returns
the selector that wins the cascade for the property: the one whose rule says !important, else the more specific one,
else the one written later. None when either selector has no rule for the property (css_has_rule says which). It
does not check that both selectors match the same element: the test names two that do.

first_number reads a page's text as a person does (tags out, entities read) and returns the number a phrase holds:
"{n}" in the phrase marks where it sits ("{n} missing", "Problems ({n})"); without "{n}" it is the first number after
the phrase. Commas in numbers are read ("1,234" is 1234). None when the phrase isn't on the page."""
import html as _html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))


def sentence(html):
    """a counts line of Tasks without its styling (bold numbers and words, 1.2.12): the links and lists stay"""
    return re.sub(r"</?(?:b|span)\b[^>]*>", "", html)


# ---------------------------------------------------------------- CSS
def _strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _rules(css, media=None):
    """[(selector list, {property: (value, important)}, order)] for the rules a browser at `media` applies, in
    source order. Rules under @supports count; under @media only when the prelude equals `media`; other at-rules
    (@keyframes, @font-face) are skipped"""
    css = _strip_comments(css)
    out = []
    norm_media = re.sub(r"\s+", "", media or "")

    def walk(i, end, active):
        while i < end:
            j = css.find("{", i, end)
            if j < 0:
                return
            prelude = css[i:j].strip()
            # the block's end: its matching brace
            depth, k = 1, j + 1
            while k < end and depth:
                if css[k] == "{":
                    depth += 1
                elif css[k] == "}":
                    depth -= 1
                k += 1
            body = css[j + 1:k - 1]
            # a prelude may carry a semicolon statement (@import, @charset) before it: only what follows counts
            prelude = prelude.rsplit(";", 1)[-1].strip()
            if prelude.startswith("@"):
                name = prelude.split(None, 1)[0].lower()
                cond = re.sub(r"\s+", "", prelude[len(name):])
                if name == "@supports":
                    walk(j + 1, k - 1, active)
                elif name == "@media":
                    walk(j + 1, k - 1, active and bool(norm_media) and cond == norm_media)
            elif active and prelude:
                decls = {}
                for d in body.split(";"):
                    if ":" not in d:
                        continue
                    p, v = d.split(":", 1)
                    v = v.strip()
                    imp = bool(re.search(r"!\s*important\s*\Z", v))
                    decls[p.strip().lower()] = (re.sub(r"\s*!\s*important\s*\Z", "", v), imp)
                out.append((_split_list(prelude), decls, len(out)))
            i = k

    walk(0, len(css), True)
    return out


def _split_list(sel):
    """a selector list split on its top-level commas (not those inside :is(), :has(), :not())"""
    parts, depth, cur = [], 0, ""
    for ch in sel:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [_norm(p) for p in parts if p.strip()]


def _norm(sel):
    s = re.sub(r"\s+", " ", sel.strip())
    return re.sub(r"\s*([>+~])\s*", r"\1", s)


def specificity(sel):
    """(ids, classes/attributes/pseudo-classes, types/pseudo-elements) of one selector. :is(), :not() and :has()
    count their most specific argument; :where() counts nothing"""
    a = b = c = 0
    s = sel
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "#":
            a += 1
            i = _skip_ident(s, i + 1)
        elif ch == ".":
            b += 1
            i = _skip_ident(s, i + 1)
        elif ch == "[":
            b += 1
            i = s.index("]", i) + 1
        elif s.startswith("::", i):
            c += 1
            i = _skip_ident(s, i + 2)
        elif ch == ":":
            j = _skip_ident(s, i + 1)
            name = s[i + 1:j].lower()
            if j < len(s) and s[j] == "(":
                depth, k = 1, j + 1
                while depth:
                    depth += {"(": 1, ")": -1}.get(s[k], 0)
                    k += 1
                arg = s[j + 1:k - 1]
                if name in ("is", "not", "has", "matches"):
                    best = max((specificity(x.lstrip(">+~ ")) for x in _split_list(arg)), default=(0, 0, 0))
                    a, b, c = a + best[0], b + best[1], c + best[2]
                elif name != "where":
                    b += 1                      # :nth-child(...) and the like
                i = k
            else:
                if name in ("before", "after", "first-line", "first-letter"):
                    c += 1                      # the old one-colon pseudo-elements
                else:
                    b += 1
                i = j
        elif ch.isalpha():
            c += 1
            i = _skip_ident(s, i)
        else:
            i += 1                              # a combinator, a space or *
    return (a, b, c)


def _skip_ident(s, i):
    while i < len(s) and (s[i].isalnum() or s[i] in "-_\\"):
        i += 1
    return i


def css_has_rule(selector, prop, css=None, media=None):
    """True when the CSS has a rule for this exact selector (as css_winner reads it) that sets prop. A test that
    expects css_winner to fail (expectedFailure) asserts this first, outside that test, so a renamed selector fails
    loudly instead of staying an expected failure that checks nothing"""
    if css is None:
        import service as S
        css = S.CSS
    sel, prop = _norm(selector), prop.lower()
    return any(sel in sels and prop in decls for sels, decls, _o in _rules(css, media))


def css_winner(selector_a, selector_b, prop=None, css=None, media=None):
    """the selector (selector_a or selector_b, as given) whose declaration of prop wins when both match one
    element; prop None: the first property both set. None when either has no rule for it. css: service.CSS by
    default"""
    if css is None:
        import service as S
        css = S.CSS
    rules = _rules(css, media)
    na, nb = _norm(selector_a), _norm(selector_b)

    def last(sel, p):
        hit = None
        for sels, decls, order in rules:
            if sel in sels and (p is None or p in decls):
                hit = (decls, order)
        return hit

    if prop is None:
        ra, rb = last(na, None), last(nb, None)
        if not ra or not rb:
            return None
        common = [p for p in ra[0] if p in rb[0]]
        if not common:
            return None
        prop = common[0]
    prop = prop.lower()
    ra, rb = last(na, prop), last(nb, prop)
    if not ra or not rb:
        return None
    ka = (ra[0][prop][1], specificity(na), ra[1])
    kb = (rb[0][prop][1], specificity(nb), rb[1])
    return selector_a if ka > kb else selector_b


# ---------------------------------------------------------------- numbers on a page
def page_text(page):
    t = re.sub(r"<(style|script)\b.*?</\1>", " ", page or "", flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()


_NUM = r"(\d{1,3}(?:,\d{3})+|\d+)"


def first_number(page, phrase):
    """the number a phrase holds on a page (see the module docstring), as an int; None when it isn't there"""
    t = page_text(page)
    if "{n}" in phrase:
        before, after = phrase.split("{n}", 1)
        rx = re.escape(re.sub(r"\s+", " ", before)) + _NUM + re.escape(re.sub(r"\s+", " ", after))
        m = re.search(rx, t, re.I)
        return int(m.group(1).replace(",", "")) if m else None
    want = re.sub(r"\s+", " ", phrase).lower()          # the page text is normalized the same way
    i = t.lower().find(want)
    if i < 0:
        return None
    m = re.search(_NUM, t[i + len(want):])
    return int(m.group(1).replace(",", "")) if m else None
