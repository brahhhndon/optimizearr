# ================================================================= history, summary, metrics, activity


def load_history(state_dir, days=90, now=None):
    """the audit job's per-library lines (state/history/YYYY-MM.jsonl) from the last `days`, oldest first. A month that
    ended before them isn't opened; one page request reads each month once"""
    d = os.path.join(state_dir, "history")
    start = (now or datetime.datetime.now()) - datetime.timedelta(days=days)
    cut, low = start.isoformat(timespec="seconds"), (start - datetime.timedelta(days=2)).isoformat()[:7]    # 2 days: a zone
    try:
        names = sorted(f for f in os.listdir(d) if re.match(r"^\d{4}-\d{2}\.jsonl\Z", f) and f[:7] >= low)
    except OSError:
        return []
    memo = getattr(_PAGE_REQ, "memo", None)
    kept = {} if memo is None else memo.setdefault("history", {})
    out = []
    for f in names:
        k = (state_dir, f)
        if k not in kept:
            kept[k] = _history_month(state_dir, f)
        out += [dict(r) for r in kept[k] if r["at"] >= cut]
    return sorted(out, key=lambda r: r["at"])


def _history_month(state_dir, f):
    """every good line of one month's file, its "at" and numbers made plain"""
    out = []
    try:
        with open(os.path.join(state_dir, "history", f), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not (isinstance(r, dict) and isinstance(r.get("instance"), str)):
                    continue
                # a hand edit or another version: "at" with a Z, an offset or as a number reads as local time;
                # a number field that isn't a number reads as missing, never a page error
                t = parse_iso(r.get("at"))
                if t is None:
                    continue
                r["at"] = iso(t)
                for k in HISTORY_NUMBERS:
                    if k in r and (isinstance(r[k], bool) or not isinstance(r[k], (int, float))):
                        r[k] = None
                if "codec" in r:
                    r["codec"] = {str(k): v for k, v in r["codec"].items() if isinstance(v, (int, float))
                                  and not isinstance(v, bool)} if isinstance(r["codec"], dict) else {}
                out.append(r)
    except OSError:
        pass
    return out


HISTORY_NUMBERS = ("files", "misscored", "cutoff_unmet", "missing", "free_bytes", "total_bytes", "bytes")


def x265_share(line):
    if not isinstance(line, dict):
        return None
    c = line.get("codec") if isinstance(line.get("codec"), dict) else {}
    num = {k: v for k, v in c.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    tot = sum(num.values())
    return round(100.0 * (num.get("x265") or 0) / tot, 1) if tot else None


def spark_svg(vals, label, w=140, h=26, fmt=None, days=None, key=None, least=0):
    """inline SVG, no JS: a polyline in currentColor with a <title> (fmt: how its first and last value read).
    days: each value's day (YYYY-MM-DD): the line has one point a day (that day's last value), placed by its date, and
    a gap where a day has none. least: the smallest span its height stands for, so a small move stays small (1.3.0:
    a count starts at 0 and free space spans a tenth of the most free, as in the large chart). key: the
    series' name (x265, misscored, cutoff, free): with both the SVG carries its numbers
    as data-* for the page script's hover values and the Trends chart (power-trends.mjs)"""
    dd = list(days) if isinstance(days, (list, tuple)) and len(days) == len(vals) else None
    pairs = [(x, dd[i] if dd else "") for i, x in enumerate(vals)
             if isinstance(x, (int, float)) and not isinstance(x, bool)]
    at = None                                  # each point's day number, when every value has a day
    if dd:
        try:
            nums = [datetime.date.fromisoformat(str(d_)).toordinal() for _, d_ in pairs]
        except ValueError:
            nums = None
        if nums is not None:
            by_day = dict(zip(nums, pairs))    # the day's last value
            at = sorted(by_day)
            pairs = [by_day[k] for k in at]
    v = [x for x, _ in pairs]
    if len(v) < 2:
        return "<span class=mut>-</span>"
    lo, hi = min(v), max(v)
    if key in ("misscored", "cutoff"):
        lo = min(0, lo)
    least = max(least, hi / 10) if key == "free" else least
    if least > hi - lo:
        lo, hi = (lo + hi - least) / 2, (lo + hi + least) / 2
    steps = [k - at[0] for k in at] if at else list(range(len(v)))
    xy = [(f"{s * (w - 2) / steps[-1] + 1:.1f}", f"{h - 2 - ((x - lo) / (hi - lo) if hi > lo else 0.5) * (h - 4):.1f}")
          for s, x in zip(steps, v)]
    y0 = xy[0][1]
    runs = [[xy[0]]]                           # the days in a row: each run is a line of its own
    for i in range(1, len(xy)):
        if steps[i] - steps[i - 1] > 1:
            runs.append([])
        runs[-1].append(xy[i])
    line = area = ""
    for run in runs:
        pts = " ".join(f"{x},{y}" for x, y in run)
        line += (f"<polyline fill=none stroke=currentColor stroke-width=1.5 stroke-linejoin=round stroke-linecap=round "
                 f"points='{pts}'/>")
        if len(run) == 1:                      # one day on its own has no line: a dot
            line += f"<circle cx={run[0][0]} cy={run[0][1]} r=1 fill=currentColor />"
        else:
            area += f"<polygon class=area points='{run[0][0]},{h} {pts} {run[-1][0]},{h}' fill='url(#@GID)'/>"
    # 1.0.6 (data viz 2): the area fades down (a gradient of currentColor, no color here), round line ends, no dashed
    # baseline under a flat line (it would sit on it), and the end dot ringed in the card's color
    gid = f"spk{next(_GAUGE_IDS)}"
    data = ""
    if key and re.match(r"^[a-z0-9]{1,20}\Z", str(key)):
        days_ok = at and all(re.match(r"^\d{4}-\d\d-\d\d\Z", str(d_)) for _, d_ in pairs)
        data = (f" data-series={key} data-label='{_e(label)}' data-vals='"
                + ",".join(f"{x:g}" if isinstance(x, float) else str(x) for x in v) + "'"
                + (f" data-days='{','.join(d_ for _, d_ in pairs)}'" if days_ok else ""))
    return (f"<svg class=spark width={w} height={h} viewBox='0 0 {w} {h}' role=img{data}><title>{_e(label)}: "
            f"{_e((fmt or num_text)(v[0]))} → {_e((fmt or num_text)(v[-1]))}</title>"
            f"<defs><linearGradient id={gid} x1=0 y1=0 x2=0 y2=1><stop offset=0 class=sg0 /><stop offset=1 class=sg1 />"
            f"</linearGradient></defs>{area.replace('@GID', gid)}"
            + (f"<line class=base x1=1 y1={y0} x2={w - 1} y2={y0} />" if hi > lo else "") +
            f"{line}<circle class=end cx={xy[-1][0]} cy={xy[-1][1]} r=2.2 /></svg>")


def forecast_days(points, free=None):
    """least squares over (unix time, free bytes) -> days until 0 at the current rate, or None (not shrinking).
    free: the free space to use up at that rate, when it isn't the last point's"""
    pts = [(t, y) for t, y in points if isinstance(y, (int, float))]
    if len(pts) < 3 or pts[-1][0] - pts[0][0] < 2 * 86400:
        return None
    n = len(pts)
    mx, my = sum(t for t, _ in pts) / n, sum(y for _, y in pts) / n
    den = sum((t - mx) ** 2 for t, _ in pts)
    if not den:
        return None
    slope = sum((t - mx) * (y - my) for t, y in pts) / den          # bytes per second
    if slope >= 0:
        return None
    return round((pts[-1][1] if free is None else free) / -slope / 86400, 1)


FORECAST_DAYS = 30                  # every forecast reads the last 30 days, however long the page's history is
# 1.1.8: shared with the upgrade-report command, which says the same words
free_jumps, disk_breaks, same_disk_groups = arrtool.free_jumps, arrtool.disk_breaks, arrtool.same_disk_groups
SPACE_WHY, FREE_JUMP_WORDS, free_change = arrtool.SPACE_WHY, arrtool.FREE_JUMP_WORDS, arrtool.free_change
free_change_words, recycle_bins_words = arrtool.free_change_words, arrtool.recycle_bins_words
recycle_bins_total, space_beside_words = arrtool.recycle_bins_total, arrtool.space_beside_words
SAME_DISK_BYTES, SAME_DISK_SHARE = arrtool.SAME_DISK_BYTES, arrtool.SAME_DISK_SHARE


def disk_forecast(points):
    """1.1.3 (OPS-1): forecast_days with the line started again after a jump in free space or a change of the disk's size
    (disk_breaks), so a disk added or removed never reads as a trend -> {"days", "pace", "jump", "kind"}, or None with
    no forecast. points: (unix time, free bytes) with the total bytes as a third value when it is known.
    pace: "recent" (no jump in these points), "after" (the line since the jump) or "before" (too few nights since the
    jump, or a first week in which nothing was used yet: the pace from before it, with today's free space).
    days None: free space isn't shrinking. jump: the jump's unix time, kind: disk_breaks' word for it"""
    full = [p for p in points if isinstance(p[1], (int, float)) and not isinstance(p[1], bool)]
    pts, breaks = [(p[0], p[1]) for p in full], disk_breaks(full)
    jumps = [i for i, _k in breaks]
    if not jumps:
        return {"days": forecast_days(pts), "pace": "recent", "jump": None} if _forecast_ok(pts) else None
    kind = breaks[-1][1]
    new, at = pts[jumps[-1]:], pts[jumps[-1]][0]
    ok = _forecast_ok(new)
    days = forecast_days(new) if ok else None
    if days is None and (not ok or new[-1][0] - at < 7 * 86400):
        starts = [0] + jumps
        for a, b in reversed(list(zip(starts, starts[1:]))):
            if _forecast_ok(pts[a:b]):                               # the newest stretch long enough to have a pace
                old = forecast_days(pts[a:b], new[-1][1])
                if old is not None:
                    return {"days": old, "pace": "before", "jump": at, "kind": kind}
                break
    return {"days": days, "pace": "after", "jump": at, "kind": kind} if ok else None


FORECAST_NIGHTS = 7                 # a forecast needs this many nightly readings...
FORECAST_SPARSE_DAYS = 14           # ...or, where the audit runs less often, 3 readings over this many days


def _forecast_ok(pts):
    """1.1.8: enough readings for a forecast, one bar for the pages, the numbers and the alert. The first few nights
    swing too much (one big download is most of the line). Readings within half a day of each other are one night"""
    nights = _nights(pts)
    span = pts[-1][0] - pts[0][0] if pts else 0                      # half a day's slack: a job starts late
    return nights >= FORECAST_NIGHTS and span >= (FORECAST_NIGHTS - 1.5) * 86400 or \
        nights >= 3 and span >= (FORECAST_SPARSE_DAYS - 0.5) * 86400


DISK_SOON = 14                      # notify.disk_days' own default: the alert's days
DISK_LOW_BYTES = 50 * 10 ** 9       # under this much free (and DISK_LOW_SHARE of a known total) a disk is nearly full
DISK_LOW_SHARE = 0.05
DISK_LOW_NO_TOTAL = 10 * 10 ** 9    # the line when the total isn't known (the Apps check's own margin)


def _nights(pts):
    """how many nights these readings are from (within half a day of each other: one night)"""
    n, last = 0, None
    for p in pts:
        if last is None or p[0] - last >= 43200:
            n, last = n + 1, p[0]
    return n


def _early_rule(pts):
    """1.1.7's forecast, kept for the alert: 3 readings over 2 days are enough, and only a jump up in free space starts
    the line again -> {"days", "pace", "jump", "nights"} or None. pts: [(unix time, free bytes)]"""
    enough = lambda x: len(x) >= 3 and x[-1][0] - x[0][0] >= 2 * 86400                             # noqa: E731
    jumps = free_jumps(pts)
    if not jumps:
        return {"days": forecast_days(pts), "pace": "recent", "jump": None, "nights": _nights(pts)} if enough(pts) else None
    new, at = pts[jumps[-1]:], pts[jumps[-1]][0]
    days = forecast_days(new)
    if days is None and new[-1][0] - at < 7 * 86400:
        starts = [0] + jumps
        for a, b in reversed(list(zip(starts, starts[1:]))):
            if enough(pts[a:b]):
                old = forecast_days(pts[a:b], new[-1][1])
                if old is not None:
                    return {"days": old, "pace": "before", "jump": at, "nights": _nights(pts[a:b])}
                break
    return {"days": days, "pace": "after", "jump": at, "nights": _nights(new)} if enough(new) else None


def _without_removed(full, sizes):
    """the readings as 1.1.7's rule gets them -> [(unix time, free bytes)]: as they are, but for a disk that was really
    removed (a size_steps step down): what free space fell by across it is taken off the nights before it"""
    pts = [(p[0], p[1], p[2] if len(p) > 2 and isinstance(p[2], (int, float)) and p[2] > 0 else None) for p in full]
    cut, gone = {}, set()
    for i in sizes:
        k = next((k for k in range(i - 1, -1, -1) if pts[k][2] is not None), None)      # the last night with a total
        if k is not None and pts[i][2] < pts[k][2] and pts[i][1] < pts[k][1]:
            cut[k] = pts[i][1] - pts[k][1]
            gone.update(range(k + 1, i))
    out, off = [], 0
    for k in range(len(pts) - 1, -1, -1):
        off += cut.get(k, 0)
        if k not in gone:
            out.append((pts[k][0], pts[k][1] + off))
    return out[::-1]


def early_forecast(points):
    """1.1.8 (R3-1, RCB-1): the forecast the alert goes by beside disk_forecast's. The first is 1.1.7's own rule on the
    readings as they are, so the alert comes on every night it came in 1.1.7; only a disk that was really removed is taken
    out (_without_removed). The second is the same rule from the last disk added or removed. The shorter one counts,
    so this can only add alerts. -> _early_rule's dict (with "kind" after a change of size), or None"""
    full = [p for p in points if isinstance(p[1], (int, float)) and not isinstance(p[1], bool)]
    pts, sizes = [(p[0], p[1]) for p in full], [i for i, k in disk_breaks(full) if k == "size"]
    got = [_early_rule(_without_removed(full, sizes))]
    if sizes:
        i, start = sizes[-1], ([0] + sizes)[-2]
        # the pace from before ends at the last night with the old total: one without a total may be from after it
        k = next((k for k in range(i - 1, start - 1, -1) if full[k][2]), i - 1)
        at, new, old = pts[i][0], _early_rule(pts[i:]), _early_rule(pts[start:k + 1])
        if (new is None or new["days"] is None) and pts[-1][0] - at < 7 * 86400 and old and old["days"] and pts[k][1] > 0:
            new = dict(old, days=round(old["days"] * pts[-1][1] / pts[k][1], 1), pace="before")
        elif new and new["pace"] == "recent":
            new = dict(new, pace="after")
        if new:
            got.append(new if new["jump"] and new["jump"] > at else dict(new, jump=at, kind="size"))
    got = [g for g in got if g]
    return min(got, key=lambda g: float("inf") if g["days"] is None else g["days"]) if got else None


def disk_low_line(total=None, seen=None, lent=False):
    """under how much free space a disk is nearly full: DISK_LOW_BYTES, or DISK_LOW_SHARE of its size when that is less.
    Without its total the size isn't guessed (RCB-3: 45 GB is a lot of a small disk): DISK_LOW_NO_TOTAL, or the same
    share of the most free space seen on it, when that is more: the disk is at least that big. lent: the total is another
    library's (borrow_totals): it can raise the line, never lower it"""
    ok = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0               # noqa: E731
    if ok(total):
        line = min(DISK_LOW_BYTES, DISK_LOW_SHARE * total)
        return max(line, disk_low_line(None, seen)) if lent else line
    return max(DISK_LOW_NO_TOTAL, min(DISK_LOW_BYTES, DISK_LOW_SHARE * seen) if ok(seen) else 0)


STEADY_CLEANUPS = 2                 # clean-ups the readings must show...
STEADY_NIGHTS = 14                  # ...over at least so many nights...
STEADY_GAP = 1.5 * 86400            # ...none of them missing (a job may start late)...
STEADY_MISSED = 2.5 * 86400         # ...but one, when no more was used over it than two nights like the worst could
STEADY_HOLD = 0.95                  # a low point holds at this share of the highest one before it
STEADY_LATE = 1.5                   # a clean-up this many times later than the longest wait before it is missing
STEADY_ROOM = 3                     # nights like the worst one that must fit above nearly full: days to act when clean-ups stop


def disk_steady(points, now):
    """1.2.7 (M5-1): do regular clean-ups keep this disk where it is? -> {"n": clean-ups seen, "low": the least free space
    before one of them}, or None. The forecast starts again after each clean-up, so it sees all of the use and none of the
    space that comes back. points: disk_forecast's, with this disk's own totals; now: a unix time. Any doubt is None, and
    None is the loud alert: a second night missing (or the last one), one without free space or total, another size, too few nights or clean-ups, a
    lower low point than before (tonight's too, so a clean-up that stops), one that is late, or less room at the lowest
    point than STEADY_ROOM more nights like the worst could use before the disk is nearly full"""
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)                        # noqa: E731
    pts = [(p[0], p[1]) for p in points if len(p) > 2 and num(p[1]) and num(p[2]) and p[2] > 0]
    if len(pts) < len(points) or _nights(pts) < STEADY_NIGHTS:
        return None
    totals = [p[2] for p in points]
    if max(totals) - min(totals) >= min(arrtool.RESIZE_BYTES, arrtool.RESIZE_SHARE * min(totals)):
        return None
    pairs = list(zip(pts, pts[1:]))
    gaps = [(a, b) for a, b in pairs if b[0] - a[0] > STEADY_GAP]
    worst = max((a[1] - b[1] for a, b in pairs if (a, b) not in gaps), default=0)
    if now - pts[-1][0] > STEADY_GAP or len(gaps) > 1 or \
            any(b[0] - a[0] > STEADY_MISSED or a[1] - b[1] > 2 * max(0, worst) for a, b in gaps):
        return None
    worst = max([worst] + [a[1] - b[1] for a, b in gaps])            # it may all have gone in one of the two nights
    ups = []                                                         # each clean-up's first and last jump
    for i in free_jumps(pts):
        if ups and pts[i][0] - pts[ups[-1][1]][0] <= STEADY_GAP:     # one that took two nights
            ups[-1][1] = i
        else:
            ups.append([i, i])
    if len(ups) < STEADY_CLEANUPS:
        return None
    begins = [pts[a][0] for a, _b in ups]
    if now - begins[-1] > STEADY_LATE * max(b - a for a, b in zip(begins, begins[1:])):
        return None
    starts, ends = [0] + [b for _a, b in ups], [a for a, _b in ups] + [len(pts)]
    lows = [min(y for _t, y in pts[a:b]) for a, b in zip(starts, ends)]                      # the last one: since then
    if any(y < STEADY_HOLD * max(lows[:k]) for k, y in enumerate(lows) if k):
        return None
    if min(lows) < disk_low_line(min(totals)) + STEADY_ROOM * max(0, worst):
        return None
    return {"n": len(ups), "low": min(lows[:-1])}


def disk_low(free, total=None, seen=None, lent=False):
    """is a disk nearly full by its free space alone? seen: the most free space its readings show"""
    return isinstance(free, (int, float)) and not isinstance(free, bool) and free < disk_low_line(total, seen, lent)


def disk_room(free, total=None, seen=None, lent=False):
    """does this one reading show enough room to end a "nearly full"? Half as much again as its line, so it doesn't go
    back and forth"""
    return isinstance(free, (int, float)) and not isinstance(free, bool) and free >= 1.5 * disk_low_line(total, seen, lent)


def forecast_shown(v):
    """a trends() (or weekly_numbers()) row with the forecast a page says: the early estimate in place of the careful one
    while that one is what the alert goes by, so the two never disagree. pace_words then says it is early"""
    e = v.get("early") if isinstance(v, dict) else None
    return dict(v, days_left=e["days"], pace=e["pace"], jump=e.get("jump"), kind=e.get("kind"),
                nights=e["nights"]) if e else v


FORECAST_WAIT_DISK = "The disk forecast appears after a week of nightly audits (counted again after a jump in free space)."
FORECAST_WAIT_BACKLOG = "The pace of the titles below your quality appears after about 2 weeks."


def forecast_wait_words(libs, burn="burn"):
    """1.1.8: which forecasts are still to come and when, for Trends' and the weekly report's foot. "" when none is.
    libs: trends() or weekly_numbers() rows; burn: the row's field with the backlog's pace"""
    rows = list((libs or {}).values())
    out = []
    if any(v.get("days_left") is None and v.get("pace") is None and not v.get("early") and
           isinstance(v.get("free_now") if "free_now" in v else v.get("free"), (int, float)) for v in rows):
        out.append(FORECAST_WAIT_DISK)           # never for a library whose root folder reports no free space
    if all(v.get(burn) is None for v in rows):
        out.append(FORECAST_WAIT_BACKLOG)
    return " ".join(out)


def space_beside_html(sb, days=None):
    """space_beside_words as lines under a "space saved" number, with why the numbers can differ"""
    ws = space_beside_words(sb, days)
    return "".join(f"<span class=ln>{_e(w)}</span> " for w in ws) + f"<span class='ln mut'>{_e(SPACE_WHY)}</span> " if ws else ""


def pace_words(v):
    """which pace a forecast (a library's trends() row, or disk_left's) uses, as the words after "about 8 weeks left" """
    p = v.get("pace") if isinstance(v, dict) else None
    n = v.get("nights") if isinstance(v, dict) else None
    return ("without your next clean-up" if isinstance(v, dict) and v.get("steady") else
            "at the pace before free space jumped" if p == "before" else
            "at the pace since free space jumped" if p == "after" else "at this rate") + (
                f" (early estimate, from {plural(n, 'night')})" if n and n < FORECAST_NIGHTS else "")


def pace_long(v):
    """pace_words with the day and the reason, for a tooltip or a line of its own ("" when there was no jump)"""
    j = v.get("jump") if isinstance(v, dict) else None
    if not j:
        return ""
    st = v.get("steady")
    if st:
        return (f"Your clean-ups keep this disk steady: before each of the last {st['n']} it still had at least "
                f"{size_text(st['low'])} free.")
    d = day_label(f"{datetime.datetime.fromtimestamp(j):%Y-%m-%d}")
    k = v.get("kind")
    why = (f"The disk's total size changed on {d}: a disk was added, removed or replaced." if k == "size" else
           f"Free space dropped at once on {d}: a disk was removed, or a lot was copied in." if k == "down" else
           f"Free space jumped up on {d}: a disk was added, or a lot was cleaned up.")
    if v.get("pace") == "before":
        return why + " Until there are enough nights after it, this is the pace from before, with today's free space."
    return why + " The forecast uses only the days since."


OLD_READING = datetime.timedelta(days=2)      # a library's last audit this much older than the newest one isn't today's


def mark_old_readings(libs, now=None, monday=None):
    """1.2.7 (F1-3): mark each library whose last reading ("at") is over two days older than the newest one, or with monday
    (the shown week's) from before that week: "old" is its day, and the pages leave it out of the totals and of "vs last
    week" and say "last read Dec 15". -> libs"""
    ats = {n: parse_iso(v.get("at")) for n, v in libs.items()}
    end = now or datetime.datetime.now()                 # one from a night the clock was ahead isn't the newest
    newest = max((t for t in ats.values() if t is not None and t <= end), default=None)
    for n, t in ats.items():
        libs[n]["old"] = str(libs[n].get("at"))[:10] if t is not None and newest is not None and (
            newest - t > OLD_READING or monday is not None and t < monday and now - t > OLD_READING) else None
    return libs


def old_readings_words(libs, now=None):
    """"Left out of the totals: radarr (last read Dec 15)." for the libraries that aren't read any more, or "" """
    old = old_readings(libs, now)
    return f"Left out of the totals: {', '.join(old[:20])}{f' and {len(old) - 20} more' if len(old) > 20 else ''}." if old else ""


def trends(state_dir, days=90, now=None, only=None, soon=DISK_SOON):
    """per library series for /trends, /api/summary and /metrics. only: the libraries to read (Service.trends: the
    config's own, so a removed one is left out). soon: the alert's days (notify.disk_days). "early": the early
    estimate, only while it is under soon and shorter than the careful forecast (forecast_shown); "judged": there are
    enough readings to say something about the disk; "low": nearly full by itself (disk_low); "steady": disk_steady's"""
    hist = [r for r in load_history(state_dir, days, now) if only is None or r["instance"] in only]
    by = collections.OrderedDict()
    for r in hist:
        if now is not None and r["at"] > iso(now):       # a past week's report: nothing after its end
            continue
        by.setdefault(r["instance"], []).append(r)
    libs, points = {}, {}
    # one window for every page, alert and number (Trends itself shows up to 90 days)
    since = (now or datetime.datetime.now()).timestamp() - FORECAST_DAYS * 86400
    for n, rows in by.items():
        ats = [(parse_iso(r.get("at")), r) for r in rows]
        points[n] = [(t.timestamp(), r.get("free_bytes"), r.get("total_bytes")) for t, r in ats if t and
                     t.timestamp() >= since]
    own, points = points, arrtool.borrow_totals(points)
    for n, rows in by.items():
        last, pts, lent = rows[-1], points[n], points[n] is not own[n]
        fc, ea = disk_forecast(pts), early_forecast(pts)
        judged, fc = bool(fc or ea), fc or {}
        size = next((p[2] for p in reversed(pts) if isinstance(p[2], (int, float)) and p[2] > 0), None)    # the last known
        seen = max((p[1] for p in pts if isinstance(p[1], (int, float)) and not isinstance(p[1], bool)), default=None)
        if not (ea and ea["days"] is not None and ea["days"] < soon and
                (fc.get("days") is None or ea["days"] < fc["days"])):
            ea = None
        b0 = _nearest(rows, (now or datetime.datetime.now()) - datetime.timedelta(days=14), 5)
        burn = None
        c0, c1 = (b0 or {}).get("cutoff_unmet"), last.get("cutoff_unmet")
        if b0 is not None and b0 is not last and isinstance(c0, int) and isinstance(c1, int):
            span = max(1.0, (parse_iso(last["at"]) - parse_iso(b0["at"])).total_seconds() / 86400)
            burn = {"from": c0, "to": c1, "days": round(span),
                    "eta_days": round(c1 / ((c0 - c1) / span)) if c0 > c1 else None}
            # 1.2.10 (M2-2): some of these files have nothing better, so the count never reaches 0 and a time from a fall
            # that slows only grows. Under 90% of the 14 days before: no time
            b1 = _nearest(rows, (now or datetime.datetime.now()) - datetime.timedelta(days=28), 5)
            if burn["eta_days"] and b1 is not None and b1 is not b0 and isinstance(b1.get("cutoff_unmet"), int):
                before = (b1["cutoff_unmet"] - c0) / max(1.0, (parse_iso(b0["at"]) - parse_iso(b1["at"])).total_seconds() / 86400)
                if (c0 - c1) / span < 0.9 * before:
                    burn.update(eta_days=None, slowing=True)
        steady = None if lent else disk_steady(pts, (now or datetime.datetime.now()).timestamp())
        libs[n] = {"x265": [x265_share(r) for r in rows], "misscored": [r.get("misscored") for r in rows],
                   "codec": last.get("codec") if isinstance(last.get("codec"), dict) else {}, "burn": burn,
                   "cutoff_unmet": [r.get("cutoff_unmet") for r in rows], "free": [r.get("free_bytes") for r in rows],
                   "files": last.get("files"), "x265_now": x265_share(last), "misscored_now": last.get("misscored"),
                   "cutoff_now": last.get("cutoff_unmet"), "missing_now": last.get("missing"),
                   "free_now": last.get("free_bytes"), "at": last.get("at"), "first": rows[0].get("at"),
                   # each point's day, for the page script's hover values (spark_svg days=)
                   "days": [str(r.get("at") or "")[:10] for r in rows],
                   "days_left": fc.get("days"), "pace": fc.get("pace"), "jump": fc.get("jump"), "kind": fc.get("kind"),
                   "early": ea, "judged": judged, "steady": steady,
                   "low": disk_low(last.get("free_bytes"), size, seen, lent), "total_now": size, "free_seen": seen,
                   "lent": lent,
                   "bytes": last.get("bytes")}
    mark_old_readings(libs, now)
    # several libraries on one share report the same free space (within same_disk_groups' tolerance): forecast it once
    return libs, [ns for _f, ns in same_disk_groups({n: v["free_now"] for n, v in read_lately(libs).items()}) if len(ns) > 1]


def _nearest(rows, when, slack_days):
    """the history row closest to `when`, if within slack_days of it, else None"""
    best = None
    for r in rows:
        t = parse_iso(r.get("at"))
        if t is None:
            continue
        gap = abs((t - when).total_seconds())
        if gap <= slack_days * 86400 and (best is None or gap < best[0]):
            best = (gap, r)
    return best[1] if best else None


def fold_night_runs(night):
    """R03-12: the Last night list with each job's routine successful runs folded to one row ("Pause torrents for
    the mover: 7 runs worked · last 00:14"); failures, findings, changes, searches and imports stay rows of their own.
    night: overnight_events' (entries, start, end); the same shape back"""
    rows, start, end = night if isinstance(night, tuple) and len(night) == 3 else (night or [], None, None)
    ok_runs = collections.defaultdict(list)
    for e in rows:
        if isinstance(e, dict) and e.get("kind") == "job" and not e.get("bad") and e.get("result") == RUN_DOT_WORDS["ok"]:
            ok_runs[str(e.get("log") or "")].append(e)
    folded = {n: es for n, es in ok_runs.items() if len(es) > 1}
    if not folded:
        return rows, start, end
    others = collections.Counter(str(e.get("log") or "") for e in rows if isinstance(e, dict) and
                                 e.get("kind") == "job" and e not in ok_runs.get(str(e.get("log") or ""), ()))
    out, done = [], set()
    for e in rows:
        n = str(e.get("log") or "") if isinstance(e, dict) and e.get("kind") == "job" else None
        if n is None or n not in folded or e not in folded[n]:
            out.append(e)
            continue
        if n in done:
            continue
        done.add(n)
        es = folded[n]
        newest = max(es, key=lambda x: str(local_dt(x.get("at")) or ""))
        t = local_dt(newest.get("at"))
        out.append(dict(newest, what=f"{job_label(n)[0]}: {len(es)} runs" + (" worked" if others.get(n) else
                                                                           ", all worked"),
                        result=f"last {t:%H:%M}" if t else RUN_DOT_WORDS["ok"], folded=len(es)))
    return out, start, end


def activity_all_events(ev, night, failed=()):
    """R19-10: the All entries list holds last night's job runs, searches and imports too (the Last night list's
    rows that aren't Activity log entries), so All can never count less than Last night. failed: failed_runs_beside's"""
    rows = night[0] if isinstance(night, tuple) and night else []
    have = {id(e) for e in ev or ()}
    extra = [e for e in rows if isinstance(e, dict) and id(e) not in have and e.get("kind") in
             ("job", "import", "upgrade search")] + list(failed)
    if not extra:
        return ev
    every = list(ev or ()) + extra
    every.sort(key=lambda x: str(local_dt(x.get("at")) or ""), reverse=True)
    return every


def backup_changed_first(bs, details):
    """R13-F8 (display only): each pre-apply backup with "changed", the libraries its Apply changed (its journal, as
    the Activity row says them: details is {name: backup_run_detail}), and those libraries listed first. No undo is
    added: Restore… stays one library at a time"""
    out = []
    for x in bs or ():
        d = (details or {}).get(x.get("name")) if isinstance(x, dict) else None
        ch = [str(n) for n in (d or {}).get("libraries") or ()] if isinstance(d, dict) and \
            x.get("label") == "pre-apply" else []
        if not ch:
            out.append(x)
            continue
        insts = list(x.get("instances") or ())
        out.append(dict(x, changed=ch, instances=[i for i in insts if i in ch] + [i for i in insts if i not in ch]))
    return out


def weekly_numbers(state_dir, now, only=None, soon=DISK_SOON):
    """per library, now vs the end of the week before (its last audit, the number that week's own page shows: 1.1.3,
    STATUS-3) and vs 28 days ago, from the audit history alone"""
    monday = datetime.datetime.combine(now.date() - datetime.timedelta(days=now.weekday()), datetime.time())
    by = collections.OrderedDict()
    for r in load_history(state_dir, 35, now):
        t = parse_iso(r.get("at"))
        if t is not None and t > now:                # a past week: nothing after its end
            continue
        if only is not None and r["instance"] not in only:
            continue
        by.setdefault(r["instance"], []).append(r)
    libs, _ = trends(state_dir, 30, now, only, soon)
    out = {}
    for n, rows in by.items():
        last = rows[-1]
        w4 = _nearest(rows, now - datetime.timedelta(days=28), 7)
        closed = [r for r in rows if monday - datetime.timedelta(days=7) <= (parse_iso(r.get("at")) or monday) < monday]
        closing = closed[-1].get("cutoff_unmet") if closed else None
        cut_now = last.get("cutoff_unmet")
        tr = libs.get(n) or {}
        # 1.1.3 (OPS-12): Trends' own pace (about the last 14 days), so the two pages say one number; said only when
        # the week itself went down too, never beside a "+3"
        eta = (tr.get("burn") or {}).get("eta_days") if isinstance(closing, int) and isinstance(cut_now, int) \
            and closing > cut_now else None
        out[n] = {"at": last.get("at"), "x265_now": x265_share(last), "x265_4w": x265_share(w4) if w4 is not None and w4 is not last else None,
                  "files_4w": w4.get("files") if w4 is not None and w4 is not last else None,
                  "cutoff_now": cut_now, "cutoff_7d": closing, "cutoff_eta_days": eta,
                  "misscored": last.get("misscored"), "files": last.get("files"),
                  "days_left": tr.get("days_left"), "pace": tr.get("pace"), "jump": tr.get("jump"), "kind": tr.get("kind"),
                  "early": tr.get("early"), "low": tr.get("low"), "steady": tr.get("steady"), "free": last.get("free_bytes"),
                  # disk_forecast's own bar (a week of nights, since the last jump in free space)
                  "history_ok": tr.get("pace") is not None}
    for v in mark_old_readings(out, now, monday).values():
        if v["old"]:
            v.update(x265_4w=None, cutoff_7d=None, cutoff_eta_days=None)       # an old number has no "since last week"
    return out


WEEKS_AGO_MAX = 12


def history_weeks_back(state_dir, now=None, skip=(), only=None):
    """how many Monday-to-Sunday weeks before this one the audit history starts (0: it starts this week), or None
    with no history: the weekly report's "‹" stops at that week, not at an empty page (weekly_past reads each past
    week to its Sunday, so a week counted here has a history point). skip: library names left out (Read only)"""
    now = now or datetime.datetime.now()
    skip = set(skip or ())
    ats = [parse_iso(r.get("at")) for r in load_history(state_dir, 7 * (WEEKS_AGO_MAX + 2), now)
           if r.get("instance") not in skip and (only is None or r.get("instance") in only)]
    ats = [t for t in ats if t is not None]
    if not ats:
        return None
    first = min(ats).date()
    mon = lambda d: d - datetime.timedelta(days=d.weekday())        # noqa: E731
    return max(0, (mon(now.date()) - mon(first)).days // 7)
def week_name(t):
    """"2026-W50": the Monday-to-Sunday week of a moment"""
    y, w, _ = t.isocalendar()
    return f"{y}-W{w:02d}"


def week_end(t):
    """the last second (Sunday 23:59:59) of a moment's Monday-to-Sunday week"""
    return datetime.datetime.combine(t.date() + datetime.timedelta(days=6 - t.weekday()), datetime.time(23, 59, 59))


def weeks_since(week, now):
    """how many weeks before now's the week "2026-W50" is; 0 when it is this one, can't be read, or the report has no page
    for it (over WEEKS_AGO_MAX)"""
    m = re.match(r"^(\d{4})-W(\d{2})\Z", str(week or ""))
    try:
        mon = datetime.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1) if m else now.date()
    except ValueError:
        return 0
    n = (now.date() - datetime.timedelta(days=now.weekday()) - mon).days // 7
    return n if 0 < n <= WEEKS_AGO_MAX else 0


WEEKS_AGO_RX = re.compile(r"^(?:[1-9]|1[0-2])\Z")       # 1..WEEKS_AGO_MAX


UPGRADE_KIND_WORDS = (("up", "better"), ("same", "at the same score"), ("new", "new"), ("down", "scored lower"))


def week_label(week):
    """"2026-W50" -> "Dec 7–13" (Monday to Sunday; across a month "Nov 30 – Dec 6"); other text stays as it is"""
    m = re.match(r"^(\d{4})-W(\d{2})\Z", str(week or ""))
    if not m:
        return str(week or "")
    try:
        mon = datetime.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
    except ValueError:
        return str(week)
    sun = mon + datetime.timedelta(days=6)
    if mon.month == sun.month:
        return f"{mon:%b} {mon.day}–{sun.day}"
    return f"{mon:%b} {mon.day} – {sun:%b} {sun.day}"


def weekly_pager(ago, week=None, back=None):
    """‹ Nov 30 – Dec 6 · Dec 14–20 › as a tab row (back to this week at 0); week: the shown week ("2026-W50");
    back: how many weeks the audit history goes back (history_weeks_back): no "‹" past its first week"""
    ago = max(0, min(WEEKS_AGO_MAX, _int(ago)))
    oldest = WEEKS_AGO_MAX if back is None else max(0, min(WEEKS_AGO_MAX, _int(back)))
    m = re.match(r"^(\d{4})-W(\d{2})\Z", str(week or ""))

    def near(k):
        if not m:
            return None
        try:
            mon = datetime.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1) + datetime.timedelta(weeks=k)
        except ValueError:
            return None
        y, w, _ = mon.isocalendar()
        return week_label(f"{y}-W{w:02d}")
    links = []
    if ago < oldest:
        links.append(f"<a href='/report/weekly?weeks_ago={ago + 1}'>‹ {_e(near(-1) or 'the week before')}</a>")
    links.append(f"<a aria-current=page href='/report/weekly{f'?weeks_ago={ago}' if ago else ''}'>"
                 f"{_e(week_label(week) if week else 'This week')}</a>")
    if ago == 1:
        links.append(f"<a href='/report/weekly'>{_e(near(1) or 'this week')} ›</a>")
    elif ago > 1:
        links.append(f"<a href='/report/weekly?weeks_ago={ago - 1}'>{_e(near(1) or 'the week after')} ›</a>")
    return "<div class='qf sub' role=navigation aria-label='Weeks'>" + "".join(links) + "</div>"


def _weekly_count_delta(a, b):
    """a count's change as a whole number ("+3", "-2", "0"); None when either side is unknown"""
    if not (isinstance(a, (int, float)) and isinstance(b, (int, float))) or isinstance(a, bool) or isinstance(b, bool):
        return None
    n = int(round(a - b))
    # I22: a true minus sign (U+2212), not a hyphen that reads as a spaced dash
    return f"{n:+,d}".replace("-", "\u2212") if n else "0"


def _weekly_disk(v):
    """a library's "Disk full in" cell: the forecast, or why there is none"""
    v = forecast_shown(v)
    if v.get("days_left") is not None:
        return ("nearly full now, " if disk_low_shown(v) else "") + disk_time(v["days_left"]) + (f", {pace_words(v)}" if v.get("jump") or v.get("nights") else "")
    if v.get("low"):
        return "nearly full now"
    if "free" in v and not isinstance(v.get("free"), (int, float)):
        return "no free-space reading"          # no root folder reported free space in the last audit
    if not v.get("history_ok"):
        return "not enough history yet"
    return "not filling up"


def render_weekly(d, ago=0):
    if not d:
        return page("Weekly report", empty_state("Nothing to report yet", "A week-over-week summary of your "
                                                 "libraries. It needs at least one nightly audit.", "audit",
                                                 "/report/weekly"))
    back = ((d["weeks_back"] if d["weeks_back"] is not None else 0) if "weeks_back" in d else None)
    # one heading (the page's own: "Week of …"); the headline line only where the tiles don't already say it
    out = [weekly_pager(ago, d.get("week"), back), zone_note("The week and its days")]
    kept = d.get("past") and d.get("kept")          # 1.3.0 (F1-6): what that week's own report said besides
    if kept:
        out.append("<p class=mut>The library numbers are from the end of this week. The rest is what this week's report said"
                   + (f" on {_e(when_plain(d['kept_at']))}" if d.get("kept_at") else "") + ".</p>")
    elif d.get("past"):
        out.append("<p class=mut>These are the library numbers from the audit history. This week's report wasn't kept, or can't be read, so "
                   "what needed you and what the jobs did isn't here. It is kept when a weekly report is sent.</p>")
    elif d.get("headline") and not d["libraries"]:
        out.append(f"<section><p>{_e(d['headline'])}</p></section>")
    fresh = read_lately(d["libraries"])
    if fresh or d["libraries"] and not d.get("past"):       # an earlier week the audit never ran in has no numbers
        lv = d["libraries"]
        # one x265 share on the page: the gauge, to one decimal, the number the headline and the push carry
        # 1.2.7 (F1-3): only the libraries read this week are in the totals; the others keep their row, with its day
        share = d.get("x265_pct") if isinstance(d.get("x265_pct"), (int, float)) else libs_x265_share(fresh)
        moved = x265_share_change(fresh)[1]
        cut = sum(_int(v.get("cutoff_now")) for v in fresh.values())
        cut7 = [v.get("cutoff_7d") for v in fresh.values() if isinstance(v.get("cutoff_7d"), (int, float))]
        dcut = cut - sum(cut7) if len(cut7) == len(fresh) else None
        under = (f"{moved:+.1f} pts in 4 weeks".replace("-", "\u2212") if share is not None and moved is not None else
                 "no 4-week point yet" if fresh else "no library read this week")
        tiles = [("Below your quality", f"{cut:,}", f"{_weekly_count_delta(dcut, 0)} since last week" if dcut is not None
                  else "titles to upgrade") if fresh else ("Below your quality", "-", "no library read this week")]
        if not d.get("past") or kept:
            # things, not areas (the headline counts things too); Robots counted lines of text, so it goes
            oldp = set(d.get("old_problem_areas") or ())             # from before the update: not counted
            ftc = tab_counts({a: n for a, n in d["to_fix"].items() if a not in oldp}
                             if isinstance(d.get("to_fix"), dict) else {})
            ups = _int((d.get("upgrades") or {}).get("up")) if isinstance(d.get("upgrades"), dict) else 0
            # 1.3.0 (F1-5): the last 7 days, with the report's own 30 days as the small print; a report from before 1.1.3
            # has no week's count: then the one tile that isn't this week, and its label says its span
            ups7 = d.get("upgrades_7d") if isinstance(d.get("upgrades_7d"), dict) else None
            # I22: short enough for one line on a phone tile ("Upgrades, last 30 days" left "days" alone)
            # R19-04: Status' own split (broken now, more problems, to decide), so both pages say one number
            sp = d.get("needs_split") if isinstance(d.get("needs_split"), dict) else None
            if sp:
                n_b, n_m, n_d = _int(sp.get("broken")), _int(sp.get("problems")), _int(sp.get("decide"))
                sub = ", ".join(([f"{n_b:,} broken now"] if n_b else []) + (
                    [plural(n_m, "more problem") if n_b else plural(n_m, "problem")] if n_m or not n_b else [])
                    + [decide_words(n_d)])
                need_n = n_b + n_m + n_d
            else:
                # R2-E (S10-07): the lists from before the update left out of To decide, as Status does
                # 1.1.2 (decision 6): each list counts once (a report from before it has no split: its lists)
                old_ = d.get("old_decide_areas") if isinstance(d.get("old_decide_areas"), list) else ()
                dec_ = decide_count(d.get("to_fix") if isinstance(d.get("to_fix"), dict) else {}, old_)
                need_n = ftc["problems"] + dec_
                sub = f"{plural(ftc['problems'], 'problem')}, {decide_words(dec_)}"
            span = _int(d.get("upgrades_days")) or 30
            tiles += [("Upgrades, 7 days", "not known", "couldn't be counted") if d.get("upgrades", 0) is None else
                      (f"Upgrades, {span} days", f"{ups:,}", "better copies imported") if ups7 is None else
                      ("Upgrades, 7 days", f"{_int(ups7.get('up')):,}", f"better copies imported; {ups:,} in {span} days"),
                      ("Needed you" if kept else "Needs you", f"{need_n:,}", sub)]
        out.append("<div class='wtop wkly'>" + arc_gauge(share, "x265 share", f"{share}%" if share is not None else None,
                                                  cls="share", under=under)
                   + "<div class=wtiles>" + "".join(
            f"<div><span>{_e(a)}</span><b>{_e(b)}</b><small>{_e(c)}</small></div>" for a, b, c in tiles)
            + "</div></div>" + (f"<p class=mut>{_e(old_readings_words(lv, local_dt(d.get('at'))))}</p>"
                                if len(fresh) < len(lv) else ""))
        # every library on one share: its forecast once, above the table, not the same line on every row
        # R19-01: readings minutes apart differ by megabytes: same_disk_groups' tolerance, as Storage and Trends
        disks = same_disk_groups({n: v.get("free") for n, v in fresh.items()})       # an old reading says nothing of today's
        one_share = len(fresh) > 1 and len(disks) == 1 and all(v.get("free") is not None for v in fresh.values())
        same_as = {n_: ns[0] for _f, ns in disks for n_ in ns[1:]} if not one_share else {}
        first = next(iter((fresh or lv).values()))
        # the shared forecast is the Libraries card's own first line, not a line floating between the cards
        # "Disk full in" only before a time: "Disk full in not enough history yet" is no sentence (F1-8)
        full_in = "Disk full in" if forecast_shown(first).get("days_left") is not None and not disk_low_shown(first) else "Disk:"
        disk1 = (f"<p class=mut>{full_in} <b>{_e(_weekly_disk(first))}</b> (one share for every library).</p>"
                 if one_share else "")
        out.append(f"<section><h2>Libraries</h2>{disk1}<table><tr><th>library</th><th>x265 share</th><th>vs 4 weeks ago</th>"
                   "<th>below your quality</th><th>vs last week</th>" + ("" if one_share else "<th>Disk full in</th>")
                   + "</tr>")
        too_new = "<span class=mut>not enough history yet</span>"
        for n, v in lv.items():
            x4 = (f"{v['x265_now'] - v['x265_4w']:+.1f} pts".replace("-", "\u2212") if isinstance(v.get("x265_now"), (int, float))
                  and isinstance(v.get("x265_4w"), (int, float)) else None)
            c7 = _weekly_count_delta(v.get("cutoff_now"), v.get("cutoff_7d"))
            eta = f" · {weeks_text(v['cutoff_eta_days'])} to clear at this pace" if v.get("cutoff_eta_days") else ""
            xs = f"{v['x265_now']}%" if v.get("x265_now") is not None else "-"
            cn = f"{_int(v['cutoff_now']):,}" if isinstance(v.get("cutoff_now"), int) else "-"
            old = f"<div class=mut>last read {_e(day_label(v['old'], local_dt(d.get('at'))))}</div>" if v.get("old") else ""
            no7 = "-" if old else too_new
            out.append(f"<tr><td>{_e(n)}{old}</td><td>{_e(xs)}</td><td>{_e(x4) if x4 else no7}</td><td>{_e(cn)}</td>"
                       f"<td>{(_e(c7) + _e(eta)) if c7 else no7}</td>"
                       + ("" if one_share else f"<td><span class=mut>same disk as {_e(same_as[n])}</span></td>"
                          if n in same_as else f"<td>{'-' if old else _e(_weekly_disk(v))}</td>") + "</tr>")
        # the libraries the report skips: the card's footer
        out.append("</table>" + (f"<p class=mut>Not checked: {_e(', '.join(str(n) for n in d['not_checked'][:20]))} "
                                 f"(Read only). {RO_NOT_SCORED_HTML}</p>" if d.get("not_checked") else "")
                   + "</section>")
    elif d.get("past") and not d.get("only_read_only"):
        out.append("<section class=empty><h2>No audit history for this week yet</h2><p>The weekly numbers come from "
                   "the nightly audit. It hadn't run in this week. Newer weeks are behind <b>›</b>.</p></section>")
    if d.get("not_checked") and not d["libraries"]:
        out.append("<section><h2>Libraries</h2><p class=mut>Not checked: "
                   f"{_e(', '.join(str(n) for n in d['not_checked'][:20]))} (Read only). {RO_NOT_SCORED_HTML}</p>"
                   "</section>")
    if kept:                                   # no links: they lead to what stands there today
        out += [f"<section><h2>{t}</h2><ul>" + ("".join(f"<li>{_e(sentence_case(x))}</li>" for x in d[k]) or "<li class=ok>nothing</li>")
                + "</ul></section>" for t, k in (("Needed you", "needs_you"), ("What the jobs did", "robots"))]
    if not d.get("past"):
        areas = d.get("needs_areas") or []

        def need(i, x):
            a = areas[i] if i < len(areas) else None
            if a in FIX_AREAS:
                return f"<li><a href='{_e('/fix?tab=' + FIX_TAB_OF[a] + '#' + a)}'>{_e(x)}</a></li>"
            return f"<li>{_e(x)}</li>"
        # M29 (1.0.6): a plain link to To fix, not a gray bracket that reads as a glossary word
        out.append("<section><h2>Needs you <a class=h2link href='/fix'>To fix →</a></h2><ul>" +
                   "".join(need(i, x) for i, x in enumerate(d["needs_you"])) +
                   ("" if d["needs_you"] else "<li class=ok>nothing</li>") + "</ul></section>")
        links = d.get("robot_links") or []

        def did(i, x):
            h = links[i] if i < len(links) else ""
            # a fixed page of this tool, or a job's log (page_url): never from a request
            x = sentence_case(x)
            if isinstance(h, str) and h.startswith("/"):
                bad = x.lower().startswith("failed last time")
                # plain words, only the count (after the last ": ") a link
                words, sep, num = x.rpartition(": ")
                body = (f"{_e(words)}: <a href='{_e(h)}'>{_e(num)}</a>" if sep and num else
                        f"<a href='{_e(h)}'>{_e(x)}</a>")
                return f"<li{' class=bad' if bad else ''}>{body}</li>"
            return f"<li>{_e(x)}</li>"
        out.append("<section><h2>What the jobs did</h2><ul>" + "".join(did(i, x) for i, x in enumerate(d["robots"]))
                   + "</ul>" + (f"<p class=mut>{_e(SPACE_WHY)}</p>"
                                if d.get("saved_7d") is not None else "") + "</section>")
    lr = fresh
    fc = any(v.get("days_left") is not None or v.get("early") or v.get("cutoff_eta_days") for v in lr.values())
    # the backlog's pace is left out of a week that didn't go down: that isn't "too little history"
    wait = forecast_wait_words(lr, "cutoff_7d") if lr else ""
    out.append("<section class=mut><p>Built from the files the jobs already saved (audit history, upgrade, queue and "
               "search reports). No app was called."
               + (" Forecasts are straight lines." if fc else "") + "</p>" + (f"<p>{wait}</p>" if wait else "")
               + "</section>")
    # the title stays "Weekly report" so the Trends tab row shows; the heading and the browser tab name the week.
    # R19-12: the current week says it is still running and how far in, so an hour-old week isn't read as a week
    h1 = f"Week of {week_label(d['week'])}"
    so_far = weekly_so_far(d) if not d.get("past") and not ago else ""
    if so_far:
        h1 = f"This week so far ({so_far}) · {week_label(d['week'])}"
    # R2-E (S07-10): the browser tab says what the heading says
    return page("Weekly report", "".join(out), h1=h1, doc_title=h1)


def weekly_so_far(d):
    """how far into its Monday-to-Sunday week the report's time is: "1 h", "2 days" ("" when unknown or the week
    is over)"""
    t = local_dt(d.get("at")) if isinstance(d, dict) else None
    if t is None:
        return ""
    mon = datetime.datetime.combine(t.date() - datetime.timedelta(days=t.weekday()), datetime.time())
    h = (t.replace(tzinfo=None) - mon).total_seconds() / 3600
    if h < 0 or h >= 7 * 24:
        return ""
    return f"{max(1, int(h))} h" if h < 24 else plural(int(h // 24), "day")


# 1.3.0: how much of a journal one page view reads: a step at a time from its end, at most so much of one file and of all
TAIL_STEP, TAIL_MOST, JOURNALS_MOST = 1 << 20, 8 << 20, 32 << 20


def tail_read(path, limit, max_bytes=TAIL_MOST, step=TAIL_STEP):
    """(the last `limit` whole lines of a file, oldest first; whether it holds more before them; the bytes read): a journal
    that grew for years is not read whole on every page view"""
    parts, found = [], 0
    with open(path, "rb") as fh:
        pos = size = fh.seek(0, os.SEEK_END)
        floor = max(0, size - max_bytes)
        while pos > floor and found <= limit:             # one line end more than asked: then the first line is whole
            n = min(step, pos - floor)
            pos -= n
            fh.seek(pos)
            b = fh.read(n)
            found += b.count(b"\n")
            parts.append(b)
    lines = b"".join(reversed(parts)).splitlines(True)    # bytes: text would also split at U+2028 and the like
    if pos > 0 and lines:
        lines = lines[1:]                      # the first one is cut in two
    return [x.decode("utf-8", errors="replace") for x in lines[-limit:]], pos > 0 or len(lines) > limit, size - pos


def tail_lines(path, limit, max_bytes=1 << 20):
    """the last `limit` lines of a file, reading at most its last max_bytes"""
    return tail_read(path, limit, max_bytes)[0]


# the same word list as the settings diff's mask (arrtool.SECRET_FIELD_WORDS), never a narrower one (N4)
JOURNAL_SECRET_KEY_RX = arrtool._SETTINGS_SECRET_RX


def journal_row_title(r):
    """a journal row's title: the one a writer named (title=), else the record's own name the summary journal keeps
    (a profile's, a format's); '' when it names none"""
    t = r.get("title") if isinstance(r.get("title"), str) else ""
    if not t and str(r.get("path") or "").split("?")[0].endswith("/command"):
        return ""                              # its name is the command's ("SeasonSearch"), never a title
    if not t and isinstance(r.get("body"), dict) and isinstance(r["body"].get("name"), str):
        t = r["body"]["name"]
    return arrtool.redact(t.strip())[:200]


JOURNAL_TARGET_RX = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]{0,100}):(\d{1,9}):(\d{0,4})(?::missing)?\Z")


def journal_target(r):
    """a journal row's (arr id, season or None) from the "library:id:season" the upgrade search notes with each send, when
    the library is the row's own; else (None, None)"""
    m = JOURNAL_TARGET_RX.match(str(r.get("target") or ""))
    if not m or m.group(1) != r.get("instance") or not int(m.group(2)):
        return None, None
    return int(m.group(2)), int(m.group(3)) if m.group(3) else None


def _journal_value_words(v):
    """one journaled value as a few words: a quality by its name, a switch on/off, a list by its length"""
    if isinstance(v, dict):
        q = v.get("quality") if isinstance(v.get("quality"), dict) else v
        name = q.get("name") if isinstance(q, dict) else None
        return str(name)[:40] if isinstance(name, (str, int)) and not isinstance(name, bool) else "…"
    if isinstance(v, bool):
        return "on" if v else "off"
    if v is None or v == "":
        return "not set"
    if isinstance(v, list):
        return plural(len(v), "item")
    return str(v)[:40]


def journal_change_words(body, old):
    """what a journaled write changed, in words: "quality: WEBDL-1080p → Bluray-1080p" (each field the row keeps
    both sides of, at most three); '' when the row doesn't keep both. Never a key-like field, and redacted"""
    if not isinstance(body, dict) or not isinstance(old, dict):
        return ""
    parts = []
    for k, was in old.items():
        if not isinstance(k, str) or k.startswith("_") or k not in body or arrtool.secret_field_name(
                k, body[k] if isinstance(body[k], bool) and isinstance(was, bool) else None):
            continue
        a, b = _journal_value_words(was), _journal_value_words(body[k])
        if a == b:
            continue
        label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", k).lower()
        parts.append(f"{label}: {a} → {b}")
    return arrtool.redact("; ".join(parts[:3]))[:200]


QC_WHY_WORDS = {"malware": "malware", "fake": "a fake", "failed_import": "it failed to import",
                "not_upgrade": "not an upgrade", "missing_files": "its files are missing", "slow": "too slow",
                "stalled": "stalled", "metadata_stuck": "it never got its file list", "low_availability":
                "not enough of it is shared"}
QC_EP_RX = re.compile(r"(?<![A-Za-z0-9])S\d{1,4}(?:E\d{1,4}(?:-?E?\d{1,4})?)?(?![A-Za-z0-9])", re.I)


def queue_removal_row(name, r):
    """1.1.3 (OPS-5): a queue cleaning journal row's {title, item, change, alarm} from the names and reason it keeps
    ("Quiet Pines S04E06", "Queue cleaning's removal: malware, …"): never only an entry number. {} for any other row,
    or one that names no title"""
    o, left = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("old", "qbit"))
    if str(name).startswith("queue-clean-") and left.get("do") == "left-behind" and isinstance(left.get("title"), str):
        # 1.3.0: a torrent it had to leave in qBittorrent, removed there by a later run
        return {"title": arrtool.redact(left["title"])[:200], "instance": str(left.get("instance") or ""),
                "change": arrtool.app_words(f"Queue cleaning's removal: {left.get('why') or 'left behind'}; deleted with its data")[:400]}
    if str(name).startswith("queue-clean-") and str(r.get("path") or "").startswith("/history/failed/"):
        return {"change": "Queue cleaning's failed mark for the torrent it just deleted: blocklisted and searched again"}
    if not str(name).startswith("queue-clean-") or r.get("method") != "DELETE" or not isinstance(o.get("title"), str):
        return {}
    ep = QC_EP_RX.search(str(o.get("release") or "")) if o.get("seriesId") else None
    cat, detail = str(o.get("category") or ""), str(o.get("detail") or "").strip()
    why = QC_WHY_WORDS.get(cat, cat.replace("_", " ") or "no reason kept")
    ix = re.sub(r" \(Prowlarr\)\Z", "", str(o.get("indexer") or ""))
    item = next((o[k] for k in ("movieId", "seriesId") if isinstance(o.get(k), int) and not isinstance(o[k], bool)
                 and o[k] > 0), None)
    return {"title": arrtool.redact(o["title"] + (f" {ep.group(0).upper()}" if ep else ""))[:200], "item": item,
            "change": arrtool.app_words(f"Queue cleaning's removal: {why}" + (f" ({detail})" if detail else "")
                                     + (f", from {ix}" if ix else "")
                                     + ("; left in the download client" if "removeFromClient=false" in
                                        str(r.get("path") or "") else "")
                                     # Radarr/Sonarr search again only for a release they blocklist
                                     + ("; blocklisted" + (" and searched again" if "&skipRedownload=false" in str(r["path"])
                                                           else "") if "&blocklist=true" in str(r.get("path") or "") else "")
                                     )[:400],
            "alarm": cat in ("malware", "fake")}


def journal_titles(rows, index):
    """C1 (1.0.8): a journal row that names a title by its arr id only gets the title the last audit read for it
    (index: Service.find_index, called only when a row needs it). Changes rows in place"""
    need = {(r.get("instance"), r.get("item")) for r in rows if r.get("item") and not r.get("title")}
    if not need:
        return rows
    names = {(t["lib"], t["item"]): t["title"] + (f" ({t['year']})" if t.get("year") else "")
             for t in index() if (t.get("lib"), t.get("item")) in need}
    for r in rows:
        if not r.get("title") and (r.get("instance"), r.get("item")) in names:
            r["title"] = names[(r["instance"], r["item"])][:200] + season_suffix(r.get("season"))
    return rows


def journal_rows(state_dir, limit=200):
    """the newest rows across every journal, newest first, plus the list of journals, each read from its own file (1.3.0;
    never the database's copy). A journal's "more": the file holds earlier rows that weren't read, so its numbers are "at
    least"; "from": the time of the first row read"""
    d = os.path.join(state_dir, "journals")
    rows, files, left = [], [], JOURNALS_MOST
    try:
        names = sorted(os.listdir(d), key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True)
    except OSError:
        names = []
    for f in [x for x in names if x.endswith(".jsonl")][:40]:
        path = os.path.join(d, f)
        try:
            # newest file first, so the newest get the room; an older one still gets one step
            lines, more, used = tail_read(path, limit, max(TAIL_STEP, min(TAIL_MOST, left)))
        except OSError:
            continue
        left -= used
        kinds, first = collections.Counter(), ""
        for seq, line in enumerate(lines):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if not isinstance(r, dict):
                continue
            kinds[r.get("phase") or "write"] += 1
            first = first or str(r.get("at") or "")
            rows.append({"journal": f, "seq": seq, "at": str(r.get("at") or ""), "instance": str(r.get("instance") or ""),
                         "method": str(r.get("method") or ""), "path": str(r.get("path") or "")[:120],
                         "phase": str(r.get("phase") or ""), "error": arrtool.redact(str(r.get("error") or ""))[:200],
                         "what": str(r.get("what") or "")[:200],
                         "item": r.get("item") if isinstance(r.get("item"), int) and
                         not isinstance(r.get("item"), bool) else None,
                         # 1.0.8 (C1): the title a writer named, else the record's own name; what the write changed
                         "title": journal_row_title(r), "change": journal_change_words(r.get("body"), r.get("old"))})
            if rows[-1]["item"] is None:
                rows[-1]["item"], rows[-1]["season"] = journal_target(r)       # 1.1.9 (G6-3)
            rows[-1].update(queue_removal_row(f, r))
        # an "attempt" row with no ok/error/unknown row after it: the process died mid-write
        done = kinds.get("ok", 0) + kinds.get("error", 0) + kinds.get("unknown", 0)
        files.append({"journal": f, "path": path, "rows": sum(kinds.values()), "more": more, "from": first,
                      "unknown": kinds.get("unknown", 0) + max(0, kinds.get("attempt", 0) - done),
                      # C1 (1.0.8): the writes it made, an attempt and its outcome counted once
                      "writes": sum(kinds.values()) - kinds.get("attempt", 0) + max(0, kinds.get("attempt", 0) - done)})
    rows.sort(key=lambda r: r["at"], reverse=True)
    return rows[:limit], files


def backup_dirs(state_dir):
    try:
        return sorted((f for f in os.listdir(state_dir) if re.match(r"^[a-z][a-z-]*-\d{8}-\d{6}\Z", f)
                       and os.path.isdir(os.path.join(state_dir, f))), reverse=True)[:30]
    except OSError:
        return []


def prom_value(v):
    """a sample value at full precision: {:g} kept 6 digits, so a Unix time was off by up to an hour and a half"""
    f = float(v)
    return str(int(f)) if f.is_integer() and abs(f) < 1e16 else repr(f)


def prom_label(v):
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def known_grabs(results):
    """how many of these searches grabbed a release, or None when that can't be known (A11): Radarr/Sonarr's own search
    ("searched") grabs later and the log never hears of it, so with one of those no grab seen is not "0 grabbed" """
    results = list(results)
    n = sum(1 for r in results if r == "grabbed")
    return n if n or "searched" not in results else None


def sweep_hold_words(h):
    """1.1.3 (OPS-13): what held the upgrade search, from its history row: the stored check, or for a check on one
    library ("guard" is then only its name) the reason after it: "radarr: 4 of 7 indexers unavailable after failures".
    A row without that reason says it was a check on the library"""
    g, w = str(h.get("guard") or ""), str(h.get("wait") or "")
    if " " in g or g in GUARD_WAIT_NAMES:
        return g
    why = w[len(g) + 1:].strip() if w.startswith(g + ":") else ""
    why = why.split(" (")[0]                          # not the names in brackets after it
    return arrtool.redact(f"{g}: {why}")[:160] if why else f"a check on {g}"


def sweep_activity(state_dir, days=30, now=None, recheck_days=30):
    """from state/sweep-history.jsonl and sweep-targets.csv: per library searches and grabs in `days` and
    targets still to search; and the days a guard held the upgrade search, with which guards"""
    at = now.astimezone(datetime.timezone.utc).replace(tzinfo=None) if now is not None and now.tzinfo \
        else (now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))                     # the history is in UTC
    hist = arrtool.load_sweep_history(os.path.join(state_dir, "sweep-history.jsonl"), days, at)
    libs = collections.defaultdict(lambda: {"searches": 0, "grabbed": 0, "remaining": None})
    results = collections.defaultdict(list)
    held = collections.defaultdict(set)
    for h in hist:
        if h.get("instance"):
            v = libs[str(h["instance"])]
            v["searches"] += 1
            results[str(h["instance"])].append(h.get("result"))
        elif h.get("guard"):
            held[str(h.get("at") or "")[:10]].add(sweep_hold_words(h))
    for n, got in results.items():
        libs[n]["grabbed"] = known_grabs(got)
    try:   # searched within recheck_days counts as done, as on sweep_progress's "remaining"
        with open(os.path.join(state_dir, "sweep-state.json")) as fh:
            st = json.load(fh)
        st = st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        st = {}
    cutoff = time.time() - (recheck_days if isinstance(recheck_days, (int, float)) else 30) * 86400

    def _left(r):
        k = f"{r.get('instance')}:{r.get('id')}:{r.get('season')}"
        v = (st.get(k + arrtool.SWEEP_MISSING_KEY) if r.get("lane") == "missing" else 0) or st.get(k) or 0
        return not r.get("skip") and not (isinstance(v, (int, float)) and v >= cutoff)
    try:
        with open(os.path.join(state_dir, "sweep-targets.csv"), newline="") as fh:
            rem = collections.Counter(r.get("instance") for r in csv.DictReader(fh) if _left(r))
        for n, k in rem.items():
            if n:
                libs[n]["remaining"] = k
    except (OSError, csv.Error):
        pass
    return {"libraries": dict(libs), "held": {d: sorted(g) for d, g in sorted(held.items())}, "days": days}


def codec_bar(codec):
    """x265 / x264 / other as a small stacked bar with the numbers in its title"""
    c = {k: v for k, v in (codec or {}).items() if isinstance(v, int) and v > 0}
    tot = sum(c.values())
    if not tot:
        return ""
    parts = [("x265", c.get("x265", 0)), ("x264", c.get("x264", 0)),
             ("other", tot - c.get("x265", 0) - c.get("x264", 0))]
    label = " · ".join(f"{k} {v * 100 / tot:.0f}%" for k, v in parts if v)
    # 1.0.6 (data viz 4): the caption's words each after a dot in its bar color, so the bar needs no legend
    # V9: the dots separate the entries; no middot between them
    cap = " ".join(f"<span class=nw><i class='cdot c-{k}' aria-hidden=true></i>{_e(k)} {v * 100 / tot:.0f}%</span>"
                     for k, v in parts if v)
    return (f"<div class=bar role=img aria-label='{_e(label)}' title='{_e(label)}'>" +
            "".join(f"<span class=c-{k} style='--w:{v * 100 / tot:.2f}'></span>" for k, v in parts if v) +
            f"</div><div class=mut>{cap}</div>")


# what "cutoff unmet" means, said once under Trends' table (round 2)
CUTOFF_UNMET_LINE = ("<p class=mut>Below your quality: files still below the quality cutoff (Cutoff unmet in "
                     "Radarr and Sonarr). The Ladder counts something else: files below their upgrade until score.</p>")


def burn_text(b):
    if not b:
        return ""
    if not b["to"]:
        return "<div class=ok>nothing below your quality ✓</div>"     # the column's name (review 4, A6)
    if b["to"] < b["from"]:
        eta = f", {weeks_text(b['eta_days'])} at this pace" if b.get("eta_days") else \
            ": the fall is slowing, so no time is given" if b.get("slowing") else ""
        return f"<div class=mut>{_e(b['from'])} → {_e(b['to'])} in {_e(b['days'])} days{_e(eta)}</div>"
    return f"<div class=mut>{_e(b['from'])} → {_e(b['to'])} in {_e(b['days'])} days: not shrinking</div>"


def libs_x265_share(libs):
    """the x265 share across libraries: weighted by each library's file count when every one has it, else the mean;
    None when no library has a share"""
    vals = [(v.get("x265_now"), v.get("files")) for v in (libs or {}).values() if isinstance(v, dict)]
    vals = [(x, f) for x, f in vals if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if not vals:
        return None
    if all(isinstance(f, int) and not isinstance(f, bool) and f > 0 for _, f in vals):
        tot = sum(f for _, f in vals)
        return round(sum(x * f for x, f in vals) / tot, 1)
    return round(sum(x for x, _ in vals) / len(vals), 1)


def x265_share_change(libs):
    """(the x265 share four weeks ago, how many points it moved since) over the libraries with a point back then, on both
    sides: a library added since is no drop. Then is weighed by the files of then (1.3.0, F1-8), so a library that grew
    moves the share as it did. (None, None) with none"""
    lv = {n: v for n, v in (libs or {}).items() if isinstance(v, dict) and isinstance(v.get("x265_4w"), (int, float))
          and isinstance(v.get("x265_now"), (int, float))}
    by_then = all(isinstance(v.get("files_4w"), int) and v["files_4w"] > 0 for v in lv.values())
    then = libs_x265_share({n: dict(v, x265_now=v["x265_4w"], files=v["files_4w"] if by_then else v.get("files"))
                            for n, v in lv.items()})
    return (then, round(libs_x265_share(lv) - then, 1)) if then is not None else (None, None)


def trends_span(libs, now=None):
    """the Trends history's real length -> (tile line, heading words): ("history since Dec 9, 5 days", "since Dec 9")
    or, with 90 days and more, ("90 days of history", "last 90 days")"""
    firsts = [t for t in (parse_iso((v or {}).get("first")) for v in (libs or {}).values()) if t is not None]
    if not firsts:
        return "no history yet", "no history yet"
    first = min(firsts)
    now = now or datetime.datetime.now()
    days = max(0, (now.date() - first.date()).days)
    if days >= 89:
        return "90 days of history", "last 90 days"
    since = day_label(f"{first:%Y-%m-%d}", now)
    return (f"history since {since}, {plural(days, 'day')}" if days else "history since today"), f"since {since}"


def finish_line(est):
    """1.2.10 (M2-2): {library: {"files", "gained", "can", "alone", "noup", "unmon"}} from the kept estimate
    (Service.simulate): nothing left to gain in score, can still get better, left alone; the three add up to its files.
    {} with no estimate. "why" (1.2.11): the Estimate's own groups (arrtool.FINISH_GROUPS), None when it has none"""
    out = {}
    for n, v in ((est or {}).get("instances") or {}).items():
        lanes = v.get("lanes") if isinstance(v.get("lanes"), dict) else {}
        nums = [v.get("files"), *((lanes.get(k) or {}).get("files") for k in ("x264", "cf_score")), v.get("noup_files"), v.get("unmon_files")]
        if any(not isinstance(x, int) or isinstance(x, bool) for x in nums) or nums[0] < sum(nums[1:]):
            continue
        files, x264, low, noup, unmon = nums
        out[n] = {"files": files, "can": x264 + low, "alone": noup + unmon, "noup": noup, "unmon": unmon,
                  "gained": files - x264 - low - noup - unmon, "why": None}
        why = v.get("finish") if isinstance(v.get("finish"), dict) else {}
        why = [why.get(g) for g in arrtool.FINISH_GROUPS]
        if all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in why) and sum(why) == files:
            out[n]["why"] = dict(zip(arrtool.FINISH_GROUPS, why))
    return out


def what_is_left_why(est, rows):
    """what_is_left_html's table and its sentences when every library has its groups: also why the rest waits"""
    out = ["<table><tr><th>library</th><th class=num>files</th><th class=num>done</th><th class=num>can still get better</th>"
           "<th class=num>asked 3 times or more</th><th class=num>waits</th><th class=num>left alone</th></tr>"]
    small = lambda k, w: f"<div class=mut>{k:,} {w}</div>" if k else ""            # noqa: E731
    for n, v in rows.items():
        w = v["why"]
        out.append(f"<tr><td>{_e(n)}</td><td class=num>{v['files']:,}</td><td class=num>{w['done'] + w['close']:,}"
                   + small(w["close"], "too close to its best to search for") + f"</td><td class=num><a href='/search'>{w['can']:,}</a></td>"
                   f"<td class=num>{w['asked']:,}</td><td class=num><a href='/search'>{w['waits']:,}</a></td>"
                   f"<td class=num><a href='/profiles'>{w['profile'] + w['you']:,}</a>" + small(w["profile"], "on profiles with upgrades off")
                   + small(w["you"], "not monitored, specials, skipped or picked by you") + "</td></tr>")
    blind = [n for n in rows if rows[n]["files"] and est["instances"][n].get("finish_quality") is not True]
    out.append("</table><p class=mut>Asked 3 times or more: the last three searches or more found nothing better. The search asks "
               "again, with longer rests.</p><p class=mut>Waits: a safety check holds the file, its kind of search is off, or it "
               "isn't in the search's list yet.</p>")
    if blind:
        out.append(f"<p class=mut>{_e(', '.join(blind[:20]))}: not counting the files Radarr or Sonarr want in a better quality. "
                   "The last audit didn't say which.</p>")
    return "".join(out)


def what_is_left_html(est, libs):
    """Trends' "What is left": finish_line's numbers, a row a library"""
    rows = finish_line(est)
    if not rows:
        return ("<section><h2>What is left</h2><p class=mut>How many files can still get better shows here after a plan: "
                "<a href='/changes#plan'>Changes to apply</a>.</p></section>" if est is None else "")
    if all(v["why"] for v in rows.values()):
        table, by_score = what_is_left_why(est, rows), ""
    else:
        table, by_score = what_is_left_table(rows), (
            "<p class=mut>By score only: a file with nothing left to gain can still be below the "
            "quality cutoff, or have a gain smaller than the least the search goes for.</p>")
    at, rest = day_label(est.get("files_at")), [n for n in libs or {} if n not in rows]
    return ("<section><h2>What is left</h2>" + table + "<p class=mut>Files" + (f" in the audit of {_e(at)}" if at else " in the last audit")
            + ", with the scores of the last plan. Upgrade search counts titles and seasons, not files.</p>" + by_score
            + "".join(f"<p class=mut>{_e(n)}: scored without {_e(own_missing_words([x[0] for x in miss]))}.</p>" for n in rows
                      if (miss := [x for x in est["instances"][n].get("own_missing") or [] if isinstance(x, (list, tuple)) and x]))
            + (f"<p class=mut>Not in this table: {_e(', '.join(rest[:20]))} (not Managed, or not in that audit).</p>" if rest else "")
            + "</section>")


def what_is_left_table(rows):
    """the three numbers of 1.2.10, for an Estimate with no groups"""
    out = ["<table><tr><th>library</th><th class=num>files</th><th class=num>nothing left to gain</th>"
           "<th class=num>can still get better</th><th class=num>left alone</th></tr>"]
    for n, v in rows.items():
        why = [w for k, w in ((v["noup"], f"{v['noup']:,} on profiles with upgrades off"),
                              (v["unmon"], f"{v['unmon']:,} not monitored, or specials")) if k]
        out.append(f"<tr><td>{_e(n)}</td><td class=num>{v['files']:,}</td><td class=num>{v['gained']:,}</td>"
                   f"<td class=num><a href='/search'>{v['can']:,}</a></td><td class=num><a href='/profiles'>{v['alone']:,}</a>"
                   + "".join(f"<div class=mut>{w}</div>" for w in why) + "</td></tr>")
    return "".join(out) + "</table>"


def render_trends(libs, shared, sweep=None, audit="", read_only=(), none_managed=False, not_audited=(), estimate=False, players=None):
    """/trends: the last audit (audit: render_status_audit's section), then each library over 90 days. sweep is no
    longer shown here: the upgrade search's days are on Upgrade search. read_only: the Read only libraries the audit
    skips (named as not checked, never counted as 0); none_managed: every library is Read only. estimate:
    Service.simulate()'s answer, for What is left (False: not asked)"""
    # a Read only library is "not checked" even when it has history from before it was made Read only: it
    # leaves the tiles, the table and the share, and is named with the others
    ro = list(read_only or ())
    libs = {n: v for n, v in (libs or {}).items() if n not in set(ro)}
    # review 5 (A6): what the table leaves out, in those words (the audit card's "not checked" also counts a library
    # the last audit missed, which the table does list)
    ro_p = (f"<p class=mut>Not in the table: {_e(', '.join(ro[:20]))} (Read only). {RO_NOT_SCORED_HTML}</p>"
            if ro else "")
    if not libs and none_managed:
        return page("Trends", audit + empty_state(
            "Not checked", "Every library is Read only, and the audit doesn't score Read only libraries, so there is "
            "no x265 share or mis-scored count to chart. Make a library Managed (Setup wizard, step 3) and the audit "
            "adds one point for it each night.", None, "/trends",
            f"<p>{RO_NOT_SCORED_HTML}</p>"))
    if not libs:
        return page("Trends", audit + empty_state("No history yet", "Your x265 share, mis-scored files and free space "
                                                  "over 90 days. The audit adds one point per library each night.",
                                                  "audit", "/trends", ro_p))
    def left_html(v):
        # the forecast always shows: amber when under about six months, gray further out
        v = forecast_shown(v)
        if v["days_left"] is None:
            return "<div class=warn>nearly full</div>" if v.get("low") else ""
        low = disk_low_shown(v)
        return (f"<div class={'warn' if low or v['days_left'] < 180 else 'mut'}>{'nearly full, ' if low else ''}"
                f"{disk_time(v['days_left'])} left "
                f"{pace_words(v)}</div>" + (f"<div class=mut>{_e(pace_long(v))}</div>" if v.get("jump") else ""))

    def free_html(v):
        gb = "-" if v["free_now"] is None else f"{v['free_now'] / 1e12:.1f} TB" if v["free_now"] >= 1e12 else size_text(v["free_now"])
        return f"{gb}<br>{spark_svg(v['free'], 'Free space', fmt=size_text, days=v.get('days'), key='free')}{left_html(v)}"
    # every library on one share: its free space once, above the table, not once a row
    # 1.2.7 (F1-3): a library that isn't read any more keeps its row, with its day; its old numbers are in no total
    fresh = read_lately(libs)
    one_share = len(fresh) > 1 and any(set(ns) >= set(fresh) for ns in shared)
    # B12: every library with the very same free space and history is one share too, said once above the table
    same_free = (len(fresh) > 1 and not one_share and any(v.get("free_now") is not None for v in fresh.values())
                 and len({json.dumps([v.get("free_now"), v.get("free")], sort_keys=True, default=str)
                          for v in fresh.values()}) == 1)
    one_share = one_share or same_free
    # B29: no mis-scored file in any library, now or in the history: one line instead of a column of flat zeros
    audited = [v for n_, v in libs.items() if n_ not in set(not_audited or ())]
    no_mis = bool(audited) and not any(_int(v.get("misscored_now")) for v in audited) and not any(
        _num_or_none(p[1] if isinstance(p, (list, tuple)) and len(p) > 1 else p)
        for v in audited for p in (v.get("misscored") if isinstance(v.get("misscored"), list) else []))
    left_out = old_readings_words(libs)
    share = libs_x265_share(fresh)
    tot = lambda k: sum(_int(v.get(k)) for v in fresh.values())         # noqa: E731
    # the tiles and the table are the history's last point, which can lag the audit card above: say which
    ats = sorted(str(v.get("at")) for v in libs.values() if v.get("at"))
    point = f"as of {day_label(ats[-1])}" if ats and day_label(ats[-1]) else "as of the last trend point"
    # the history there really is: "since Dec 9, 5 days", never a 90 days it doesn't have
    _span_txt, span_head = trends_span(libs)
    # Libraries: the ones scored, and the Read only ones beside them (Wanted and Settings count every library)
    lib_small = f"scored · {len(ro):,} Read only" if ro else "scored"
    tiles = data_counts(libraries=len(libs), read_only=len(ro), files=tot("files"), misscored=tot("misscored_now"),
                        cutoff=tot("cutoff_now"))
    top = ("<div class=wtop>" + arc_gauge(share, "x265 share", cls="share") + f"<div class=wtiles{tiles}>"
           f"<div><span>Libraries</span><b>{len(libs)}</b><small>{_e(lib_small)}</small></div>"
           f"<div><span>Files</span><b>{tot('files'):,}</b><small>in the scored libraries, {_e(point)}</small></div>"
           f"<div><span>Mis-scored</span><b>{tot('misscored_now'):,}</b><small>across libraries</small></div>"
           f"<div><span>Below your quality</span><b>{tot('cutoff_now'):,}</b><small>below the quality cutoff, "
           f"{_e(point)}</small></div>"
           "</div></div>"
           # live review (library-8): where these numbers come from, so a count a few off Wanted's or Storage's
           # reads as what it is
           f"<p class='mut tsrc'>These are each library's last nightly point ({_e(point)}). Wanted asks Radarr and "
           "Sonarr when you open it, and Storage reads its weekly storage report, so their counts can differ by the "
           f"files added or replaced since.{_e(' ' + left_out) if left_out else ''}</p>") if share is not None else ""
    # the tiles and the table are the history's last point: its date once, in this card's heading (never on each
    # sparkline); the audit card above has the audit's own age
    out = [top, audit, f"<section><h2>Per library <span class=mut>({_e(span_head)} · {_e(point)})</span></h2>"]
    if one_share:
        v = next(iter(fresh.values()))
        # fsone: with script on, the chart below has a Free space line, so this sparkline is hidden (review 3, C13)
        out.append(f"<p class=fsone>Free space <span class=mut>({'the same for every library' if same_free else 'one share for every library'})</span>: {free_html(v)}</p>")
    if no_mis:
        na_ = [n_ for n_ in libs if n_ in set(not_audited or ())]
        out.append("<p><span class=ok>No mis-scored files</span> in any library checked, now or in this history"
                   + (f" <span class=mut>({_e(', '.join(na_))} not in the last audit)</span>" if na_ else "")
                   + ".</p>")
    # R17-8: the chart across libraries is drawn by the page script from this table; without script, one line says so
    # (hidden once the script runs: html.js)
    if len(libs) > 1:
        out.append("<p class='mut tnojs'>The chart across libraries needs the page script. Each library's trend is "
                   "the small line in its row below.</p>")
    # R19-01: a library on a disk another row already shows says so, never a second copy of the same forecast
    same_as = {n_: ns[0] for ns in ([] if one_share else shared) for n_ in ns[1:] if ns and ns[0] in libs}
    out.append("<table data-oa=trends><tr><th>library</th><th>x265 share</th>" + ("" if no_mis else "<th>mis-scored</th>")
               + "<th>below your quality</th>" + ("" if one_share else "<th>free space</th>") + "</tr>")
    for n, v in libs.items():
        # V14: on a phone every chart cell reads label over value (a short one beside its label, a long one under
        # it, read as two layouts), so each bar and sparkline gets the card's width
        out.append(f"<tr id='lib-{_e(n)}' data-lib='{_e(n)}'><td>{_e(n)}<div class=mut>{_e(count_words(v.get('files'), 'file'))}</div>"
                   + (f"<div class=warn>last read {_e(day_label(v['old']))}</div>" if v.get("old") else "") + "</td>"
                   f"<td data-stk>{_e(v['x265_now'])}%{codec_bar(v.get('codec'))}"
                   f"{spark_svg(v.get('x265') or [], 'x265 share', fmt='{:g}%'.format, days=v.get('days'), key='x265', least=10)}</td>"
                   # 1.0.6 L8: a library the last audit didn't cover has no mis-scored count, not a flat 0
                   + ("" if no_mis else "<td data-stk><span class=mut>– not in the last audit</span></td>"
                      if n in set(not_audited or ())
                      else f"<td data-stk>{_e(v['misscored_now'])}<br>{spark_svg(v['misscored'], 'mis-scored', days=v.get('days'), key='misscored')}</td>")
                   + f"<td data-stk>{_e(v['cutoff_now'])}<br>{spark_svg(v['cutoff_unmet'], 'below your quality', days=v.get('days'), key='cutoff')}"
                   f"{'' if v.get('old') else burn_text(v.get('burn'))}</td>"
                   + ("" if one_share else f"<td data-stk><span class=mut>Same disk as {_e(same_as[n])}</span></td>"
                      if n in same_as else "<td data-stk>-</td>" if v.get("old") else f"<td data-stk>{free_html(v)}</td>")
                   + "</tr>")
    out.append("</table>")
    for ns in ([] if one_share else shared):
        out.append(f"<p class=mut>Free space is one share for {_e(', '.join(ns))} (a user share's free space is the "
                   "sum across its disks).</p>")
    # the forecast footnote only under a forecast; before there is one, when it comes
    fc = any(v.get("days_left") is not None or v.get("early") or v.get("burn") for v in libs.values())
    wait = forecast_wait_words(libs)
    out.append(CUTOFF_UNMET_LINE + (
                "<p class=mut>Forecasts are a straight line through the history above.</p>"
                "<p class=mut>The line under each Below your quality count compares today with about 14 days ago."
                "</p>" if fc else "") + (f"<p class=mut>{_e(wait)} The audit adds one point a night.</p>" if wait else "")
               + ro_p + "</section>")
    if estimate is not False:
        out.append(what_is_left_html(estimate, libs))
    out.append(players_html(players))
    if (sweep or {}).get("libraries"):
        out.append("<p class=mut>The upgrade search's searches and grabs per library: <a href='/search#searches-30d'>"
                   "Upgrade search →</a></p>")
    return page("Trends", "".join(out))


def media_section_map_html(sections):
    """B23: the date fix's media-server sections and the libraries that feed each, as a short list; the sections no
    library feeds are one line at the end, not "← none" over and over"""
    secs = [x for x in sections or [] if isinstance(x, dict)]
    fed = [x for x in secs if _strs(x.get("instances"))]
    loose = [x for x in secs if not _strs(x.get("instances"))]
    out = ""
    if fed:
        out += ("<p class=mut>Sections and the libraries that feed them:</p><ul class=mut>" + "".join(
            f"<li>{_e(x.get('title'))} ← {_e(', '.join(_strs(x.get('instances'))))}</li>" for x in fed) + "</ul>")
    if loose:
        out += ("<p class=mut>Not linked to a library: " + _e(", ".join(str(x.get("title")) for x in loose))
                + ".</p>")
    return out


def journal_undo(name, path):
    """the dry-run undo command for a journal, by what wrote it; None when it has none"""
    if name.startswith("plex-addedat-undo-"):
        return None
    if name.startswith("plex-addedat-"):
        return ["plex-addedat", "--undo", path]
    for kind in arrtool.MS_KINDS:
        if name.startswith(f"{kind}-addedat-undo-"):
            return None
        if name.startswith(f"{kind}-addedat-"):
            return ["media-addedat", f"--server={kind}", "--undo", path]
    if name.startswith("leaving-soon-undo-"):
        return None
    if name.startswith("leaving-soon-"):
        return ["leaving-soon", "--undo", path]
    if name.startswith(("queue-", "import-as-", "actions-", "search-undo-")):   # removals, imports, the page's commands
        return None
    if SWEEP_RUN_JOURNAL_RX.match(name):
        # the upgrade search's own journal holds only searches, refreshes and grabs (POSTs with no old value):
        # undo-labels would find nothing in it, and a search can't be taken back (live review core-19). Its import
        # repairs (sweep-repairs-…) and quality fixes (sweep-quality-…) keep their undo below
        return None
    if name.startswith("cross-seed-"):          # only webhook calls asking cross-seed to look: nothing to undo
        return None
    if name.startswith(("quality-undo-", "res-label-undo-", "labels-undo-")):
        return None
    if name.startswith("res-label-"):                            # Set to 1080p…: its own undo
        return ["fix-resolution-label", "--undo", path]
    if name.startswith("legacy-group-undo-"):
        return None
    if name.startswith("legacy-group-"):                           # Give the real group…: group and name together
        return ["legacy-relabel", "--undo", path]
    if name.startswith("replace-real-undo-"):
        return None
    if name.startswith("replace-real-"):                           # the real-group low score: its own undo
        return ["relabel-real", "--undo", path]
    if name.startswith("replace-label-undo-"):
        return None
    if name.startswith("replace-label-"):                          # Let the upgrade search replace…: its own undo
        return ["relabel-replace", "--undo", path]
    if name.startswith(("quality-", "sweep-quality-")):          # undo-labels skips their quality changes
        return ["repair-quality", "--undo", path]
    return ["undo-labels", path]


def read_json_or_none(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


ADDEDAT_JOURNAL_RX = re.compile(r"^plex-addedat-\d{8}-\d{6}\.jsonl\Z")
SWEEP_RUN_JOURNAL_RX = re.compile(r"^sweep-\d{8}-\d{6}\.jsonl\Z")     # never sweep-repairs-… or sweep-quality-…


def undo_spec(name):
    """an undoable journal's file name -> {"label", "argv" (everything but the path), "job", "back"}, or None. Only a
    run's own journal: never an undo's journal (`…-undo-…`), never a path."""
    name = str(name or "")
    if ADDEDAT_JOURNAL_RX.match(name):
        return {"label": "Plex dates added", "argv": ["plex-addedat", "--undo"], "job": "plex-addedat", "back": "/media?server=plex"}
    for kind in arrtool.MS_KINDS:
        if MS_JOURNAL_RX[kind].match(name):
            return {"label": f"{arrtool.MS_LABEL[kind]} dates added", "argv": ["media-addedat", f"--server={kind}",
                                                                               "--undo"],
                    "job": "media-addedat", "back": f"/media?server={kind}"}
    if LS_JOURNAL_RX.match(name):
        return {"label": "the Leaving Soon collection", "argv": ["leaving-soon", "--undo"], "job": "leaving-soon",
                "back": "/leaving-soon"}
    if RESLABEL_JOURNAL_RX.match(name):
        # Set to 1080p… (1.0.5): each label still as that run left it goes back; at most RESLABEL_MAX a press
        return {"label": "the quality labels", "argv": ["fix-resolution-label", "--undo"],
                "job": "fix-resolution-label", "back": "/activity?kind=undo"}
    if QUALITY_JOURNAL_RX.match(name):
        # Fix the label… (1.0.7) and repair-quality --apply: each file still at the quality the run set gets its old
        # quality back and is renamed; at most REMUX_LABEL_MAX a press
        return {"label": "the Remux labels", "argv": ["repair-quality", "--undo"],
                "job": "repair-quality", "back": "/activity?kind=undo"}
    if LABELS_JOURNAL_RX.match(name):
        # 1.3.0 (M7-2): Relabel… and the label commands; the upgrade search's import repairs. The old release group of each
        # file still as the run left it, at most RELABEL_MAX a press. job: a day's journal is still written while the search runs
        sw = name.startswith("sweep-")
        return {"label": "the release groups", "argv": ["undo-labels"], "job": "sweep" if sw else "relabel-files",
                "back": "/activity?kind=undo"}
    if SWEEP_QUALITY_JOURNAL_RX.match(name):
        # 1.3.0 (M7-2): the upgrade search's quality repairs, undone as a repair-quality run is
        return {"label": "the Remux labels", "argv": ["repair-quality", "--undo"], "job": "sweep",
                "back": "/activity?kind=undo"}
    if REPLABEL_JOURNAL_RX.match(name):
        # Let the upgrade search replace… (1.0.6): each file still at LEGACYREPLACE gets its old label back
        return {"label": "the release group labels", "argv": ["relabel-replace", "--undo"],
                "job": "relabel-replace", "back": "/activity?kind=undo"}
    if REALLOW_JOURNAL_RX.match(name):
        # Let the upgrade search replace… for a real release group (1.0.8): each file still at LEGACYREPLACE gets its
        # old release group back, exactly as the journal holds it
        return {"label": "the release groups", "argv": ["relabel-real", "--undo"],
                "job": "relabel-real", "back": "/activity?kind=undo"}
    if LEGACYGROUP_JOURNAL_RX.match(name):
        # Give the real group… (1.3.0): each file still as that run left it gets its old group and its old name back
        return {"label": "the release groups and names", "argv": ["legacy-relabel", "--undo"],
                "job": "legacy-relabel", "back": "/activity?kind=undo"}
    return None


RESLABEL_JOURNAL_RX = re.compile(r"^res-label-\d{8}-\d{6}\.jsonl\Z")       # never res-label-undo-…
REPLABEL_JOURNAL_RX = re.compile(r"^replace-label-\d{8}-\d{6}\.jsonl\Z")   # never replace-label-undo-…
REALLOW_JOURNAL_RX = re.compile(r"^replace-real-\d{8}-\d{6}\.jsonl\Z")     # never replace-real-undo-…
QUALITY_JOURNAL_RX = re.compile(r"^quality-\d{8}-\d{6}\.jsonl\Z")          # never quality-undo-…


def undo_cmd(cmd, note="", summary="Show the command"):
    """a journal's undo command, folded under "Show the command" (the exact line, one fold deep); summary: the fold's
    own words where a page names it otherwise (the Activity log's)"""
    return (f"<details class=hcmd><summary>{_e(summary)}</summary><code class=cmd>{_e(cmd)}</code>"
            + (f"<p class=mut>{_e(note)}</p>" if note else "") + "</details>")


UNDO_EXTRA_BACKS = frozenset({"/activity"}) | UNDO_BACKS   # an Undo pressed elsewhere than its own page comes back here
UNDO_NOTHING_LS = "It only changed the collection, so there is nothing to undo."
UNDO_JOURNAL_READ_MAX = 4 << 20                 # a bigger journal is never called empty (its button stays)


class NothingToUndo(ValueError):
    """Undo this run…'s dry run found nothing to put back: a note for the page (blue), not an error. words: the note,
    built by nothing_to_undo_words (never an arr's or a journal's raw error)"""
    def __init__(self, words):
        super().__init__(words)
        self.words = words


def nothing_to_undo_words(job, summary):
    """the note Undo this run… shows when its dry run found nothing to put back: one plain sentence"""
    sm = "; ".join(str(x) for x in summary or [] if str(x).strip())
    plain = sm.strip().lower().rstrip(".") in ("", "nothing to do", "nothing to do (demo)")
    if plain and job == "leaving-soon":
        return "Nothing to put back: this run changed only the collection, and the next sync rewrites it."
    if plain:
        return "Nothing to put back: everything this run changed has changed again since, or is gone."
    return ("Nothing to put back: " + sm)[:500]


def ls_journal_nothing(path):
    """a Leaving Soon journal whose run wrote only the collection: no title added or taken out and no promotion an
    undo could reverse (arrtool.ls_undo_rows, the undo's own test). Unreadable or very big: False (the button stays
    and its dry run says)"""
    try:
        if os.path.getsize(path) > UNDO_JOURNAL_READ_MAX:
            return False
        rows = []
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        return False
    adds, prom = arrtool.ls_undo_rows(rows)
    return not adds and not prom


def undo_button(name, label="Undo this run…", back=None, path=None):
    """the "Undo this run…" button for an undoable journal ("" for any other); off until a page password is set.
    back: where its result shows when pressed away from the journal's own page (UNDO_EXTRA_BACKS only). path: the
    journal's file; a Leaving Soon run that wrote only the collection gets gray words instead of the button"""
    if not undo_spec(name):
        return ""
    if path and LS_JOURNAL_RX.match(str(name)) and ls_journal_nothing(path):
        return "<span class=mut>Nothing left to undo: it changed only the collection.</span>"
    off = "" if PAGE_AUTH_FN() else f" disabled title='{_e(NOPASS_TIP_UNDO)}'"
    bk = f"<input type=hidden name=back value='{_e(back)}'>" if back in UNDO_EXTRA_BACKS else ""
    return (f"<form class=inline method=post action='{UNDO_POST}'><input type=hidden name=journal value='{_e(name)}'>"
            f"{bk}<button class=small{off}>{_e(label)}</button></form>")
MS_JOURNAL_RX = {k: re.compile(rf"^{k}-addedat-\d{{8}}-\d{{6}}\.jsonl\Z") for k in arrtool.MS_KINDS}


def clean_addedat_report(rep):
    """plex-addedat-report.json as the page reads it: known fields only, as plain values"""
    def num(x):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    rows = []
    for r in rep.get("rows") or [] if isinstance(rep.get("rows"), list) else []:
        if isinstance(r, dict):
            rows.append({k: (num(r.get(k)) if k in ("upgraded", "old", "new") else
                             (None if r.get(k) is None else str(r.get(k))))
                         for k in ("section", "instance", "title", "upgraded", "old", "new", "source", "result",
                                   "change", "rk", "section_key")})
    sk = rep.get("skipped") if isinstance(rep.get("skipped"), dict) else {}
    secs = [{"title": str(x.get("title")), "type": str(x.get("type") or ""),
             "instances": _strs(x.get("instances"))} for x in rep.get("sections") or []
            if isinstance(x, dict)] if isinstance(rep.get("sections"), list) else []
    j = rep.get("journal")
    return {"at": str(rep.get("at") or "") or None, "mode": "apply" if rep.get("mode") == "apply" else "dry run",
            "days": num(rep.get("days")), "error": arrtool.redact(str(rep["error"]))[:300] if rep.get("error") else None,
            "sections": secs, "rows": rows, "skipped": {str(k): _int(v) for k, v in sk.items() if _int(v)},
            "journal": os.path.basename(j) if isinstance(j, str) and j else None}


LS_JOURNAL_RX = re.compile(r"^leaving-soon-\d{8}-\d{6}\.jsonl\Z")


def clean_ls_report(rep):
    """leaving-soon.json as the page reads it: known fields only, as plain values"""
    def num(x):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None

    def rows(v, keys):
        return [{k: (num(r.get(k)) if k in ("entered", "deadline", "year", "id", "shrink_at") else
                     bool(r.get(k)) if k in ("due", "shrink") else (None if r.get(k) is None else no_names(r[k]) if k in ("reason", "why") else str(r[k])))
                 for k in keys} for r in (v if isinstance(v, list) else []) if isinstance(r, dict)]
    libs = []
    for lb in rep.get("libraries") or [] if isinstance(rep.get("libraries"), list) else []:
        if not isinstance(lb, dict):
            continue
        libs.append({"instance": str(lb.get("instance") or ""), "section": str(lb.get("section") or ""),
                     "server": str(lb.get("server")) if lb.get("server") in arrtool.LS_SERVERS else "plex",
                     "in": rows(lb.get("in"), ("title", "year", "entered", "deadline", "reason", "due", "key", "id",
                                               "shrink", "shrink_at", "variant", "rule")),
                     "added": rows(lb.get("added"), ("title", "year", "reason", "deadline", "key", "id", "rule")),
                     "removed": rows(lb.get("removed"), ("title", "year", "why")),
                     # a count (older reports: the list of titles)
                     "waiting": len(lb["waiting"]) if isinstance(lb.get("waiting"), list) else _int(lb.get("waiting")),
                     "past_grace": clean_ls_past_grace(lb.get("past_grace")),
                     "notes": [no_names(x) for x in _strs(lb.get("notes"))],
                     "failed": [no_names(x) for x in _strs(lb.get("failed"))],
                     "skipped": {no_names(k): _int(v) for k, v in (lb.get("skipped") or {}).items()}
                     if isinstance(lb.get("skipped"), dict) else {}})
    j = rep.get("journal")
    ef = rep.get("efficient_first") if isinstance(rep.get("efficient_first"), dict) else {}
    return {"at": str(rep.get("at") or "") or None, "mode": "apply" if rep.get("mode") == "apply" else "dry run",
            "error": arrtool.redact(str(rep["error"]))[:300] if rep.get("error") else None, "libraries": libs,
            "journal": os.path.basename(j) if isinstance(j, str) and j else None,
            "efficient_first": ef.get("enabled") is True, "promote": _strs(rep.get("promote"))}


LS_PAGE_ROWS = 500             # rows one Leaving Soon table shows; the rest are counted


def ls_more(n):
    """the line under a Leaving Soon table cut at LS_PAGE_ROWS"""
    return f"<p class=mut>{n - LS_PAGE_ROWS} more not shown (the page lists {LS_PAGE_ROWS}).</p>" \
        if n > LS_PAGE_ROWS else ""


# Leaving Soon's reasons as the page names them ("in Keep" is Keep this copy or a Keep profile)
LS_REASON_WORDS = {"in Keep": "Keep this copy or a Keep profile"}
# H11: a "not picked" reason (its numbers are N in the report) said in the words of the rule that kept it out, as
# Rules per library says that rule: (pattern, the rule's key, the sentence with the rule's value in words)
LS_SKIP_RULE_WORDS = (
    (re.compile(r"played (?:within N days?|N d(?:ays)? ago)\Z"), "exclude_played_within_days",
     "played in the last {}"),
    (re.compile(r"added (?:under N days? ago|N d(?:ays)? ago(?: \(min_age_days N\))?)\Z"), "min_age_days",
     "added in the last {}"),
    (re.compile(r"requested in Seerr N d(?:ays)? ago\Z"), "not_requested_within_days", "requested in the last {}"),
    (re.compile(r"its file came N d ago \(min_age_days N\)\Z"), "min_age_days", "its file came in the last {}"),
    (re.compile(r"never played, but its file came N d ago \(rule: over N d\)\Z"), "never_played_added_more_than_days",
     "never played, but its file came in the last {}"))
# 1.1.6 (R4-1): every other reason ls_judge can give, in words with no number, name or config key in them (the report
# keeps no number of its own: they are N). test_leaving_soon reads the reasons out of the engine: one missing here fails
_LS_NEW_FILE = f"in the last {arrtool.LS_NEW_DAYS} days, so it gets time to be watched"
_LS_SHORT_HISTORY = "the watch history is too short to say nobody watched it"
LS_SKIP_WORDS = tuple((re.compile(rx + r"\Z", re.S), words) for rx, words in (
    (r"no tmdb/tvdb id", "no TMDB or TVDB id in Radarr/Sonarr"),
    (r"not monitored", "not monitored in Radarr/Sonarr"),
    (r"no file", "no file yet"),
    (r"in Keep", LS_REASON_WORDS["in Keep"]),
    (r"kept \(Keep on the Leaving Soon page\)", "kept on this page"),
    (r"held out \(.+\)", "held out: taken out of the collection, or its run was undone"),
    (r"tagged .+ in Radarr/Sonarr", "has a tag that keeps it"),
    (r"it has a tag Radarr/Sonarr gives no name for, so a keep tag can't be ruled out",
     "has a tag Radarr/Sonarr gives no name for, so it may be one that keeps it"),
    (r"not in the media server's library", "not in the media server's library"),
    (r"ambiguous: N items share this id", "the media server has more than one item with its id"),
    (r"the media server's users' lists don't hold it, so its plays aren't known",
     "no user of the media server sees it, so its plays aren't known"),
    (r"a user's favorite", "a user's favorite"),
    (r"date added unknown", "the date it was added isn't known"),
    (r"added .+", "added too recently"),
    (r"its file came N d ago .+", "its file came too recently"),
    (r"played, date unknown", "played, but the media server keeps no date"),
    (r"played since it entered Leaving Soon", "played after it entered"),
    (r"played .+", "played recently"),
    (r"requested in Seerr, date unknown", "requested in Seerr, but the date isn't known"),
    (r"requested in Seerr N d ago", "requested recently"),
    (r"requested in Seerr recently, .+", "requested recently"),
    (r"requested in Seerr since it entered Leaving Soon", "requested after it entered"),
    (r"requested by .+", "requested by someone whose requests stay"),
    (r"size unknown \(min_size_gb\)", "its size isn't known"),
    (r"N GB, under min_size_gb N", "smaller than your smallest size"),
    (r"the series is .+ \(sonarr_status: ended\)", "the series hasn't ended"),
    (r"the series is .+ \(sonarr_status: continuing\)", "the series has ended, or its status isn't known"),
    (r"the watchlists were not read", "the watchlists couldn't be read"),
    (r"no TMDB id, so the watchlists can't be checked", "no TMDB id, so the watchlists can't be checked"),
    (r"on a user's watchlist", "on a user's watchlist"),
    (r"each user's plays were not read", "each user's plays couldn't be read"),
    (r"its requester hasn't watched it yet", "its requester hasn't watched it yet"),
    (r"no user to check \(Tautulli lists no plays\)", "Tautulli lists no plays, so there is no user to check"),
    (r"not yet watched by N of N user\(s\)", "not every user has watched it yet"),
    (r".+, in the same collection, was played N d ago \(keep_franchise_watched_days N\)",
     "another movie of its collection was played recently"),
    (r"when .+, in the same collection, was last played isn't known \(keep_franchise_watched_days N\)",
     "when another movie of its collection was last played isn't known"),
    (r"no (?:\w+ )?rating known", "its rating isn't known"),
    (r"(?:\w+ )?rating N, not below N", "its rating is too high for the rule"),
    (r"(?:\w+ )?rating N, not above N", "its rating is too low for the rule"),
    (r"no genres known", "its genres aren't known"),
    (r"not in genres_in", "not in one of the genres you picked"),
    (r"genre .+ \(genres_not_in\)", "in a genre you left out"),
    (r"the media server's labels were not read", "the media server's labels couldn't be read"),
    (r"no label from labels_in", "has none of the labels you picked"),
    (r"labeled .+ \(labels_not_in\)", "has a label you left out"),
    (r"its files' resolution and codec are not known", "its files' resolution and codec aren't known"),
    (r"a file is .+ \(resolution_in\)", "a file has a resolution you didn't pick"),
    (r"a file is .+ \(video_codec_in\)", "a file has a video codec you didn't pick"),
    (r"the playlists were not read", "the playlists couldn't be read"),
    (r"in a playlist", "in a playlist"),
    (r"the other collections were not read", "the other collections couldn't be read"),
    (r"in the collection .+", "in another collection"),
    (r".+ (?:doesn't list season N|lists N of the N episodes in season N), so its plays aren't known",
     "the media server doesn't list every episode, so its plays aren't known"),
    (r"Sonarr gave no files for season N, so its plays aren't known",
     "Sonarr didn't list a season's files, so its plays aren't known"),
    (r"last played N d ago under another name in Tautulli, .+",
     "Tautulli has its plays under another name, so they only keep it"),
    (r"last played N d ago, but its file came N d ago .+", "played long ago, but its file came " + _LS_NEW_FILE),
    (r"last played N d ago, but a new season came N d ago .+",
     "played long ago, but a new season came " + _LS_NEW_FILE),
    (r"last played N d ago in another library on (?:Plex|Jellyfin|Emby)", "played in another library of your media server"),
    (r"another library on .+ has it too and can't say when it was last played",
     "another library of your media server has it and keeps no date of its last play"),
    (r"last played N d ago on (?:Plex|Jellyfin|Emby)", "played on another media server of yours"),
    (r".+ has it too and can't say when it was last played", "another media server of yours has it and keeps no date of its last play"),
    (r"SN came N d ago \(stays out for N d\)", "a season came " + _LS_NEW_FILE),
    (r"SN played, date unknown", "a season was played, but the media server keeps no date"),
    (r".+ N-N-N, so \"not watched in N days\" can't be said before N-N-N", _LS_SHORT_HISTORY),
    (r"never played, but its file came .+", "never played, but its file came too recently"),
    (r"tagged .+, but its file came .+", "its tag has a schedule, but its file came too recently"),
    (r"when its file came, or where the watch history starts, could not be read .+",
     "when its file came, or how far the watch history goes, couldn't be read"),
    (r"no rule matches", "no rule matches"),
    (r"no season matches", "no season matches a rule"),
    (r"no season matches \(keep_latest_episodes .+\)", "only the seasons with the newest episodes are left, and they stay")))


def ls_skip_words(k, rules=None):
    """one "titles not picked" reason in words: Keep in full, a recent play, addition or request as its rule says it
    ("played in the last 3 months", not "played within 90 days"); every other one in LS_SKIP_WORDS' words. One the
    page doesn't know (an older or a newer report's) stays as the report has it"""
    # a report keeps N for a number, so 1.5 is N.N there
    key = re.sub(r"N\.N", "N", re.sub(r"\d+", "N", str(k)))
    for rx, rule, words in LS_SKIP_RULE_WORDS:
        v = (rules or {}).get(rule) if isinstance(rules, dict) else None
        if rx.match(key) and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return words.format(ls_last_words(v))
    lead, sep, rest = key.partition("no season matches: ")
    if sep and not lead:                    # per season: each season's own reason, each said once
        return "no season matches a rule: " + ". Also: ".join(dict.fromkeys(ls_skip_words(x) for x in rest.split("; ")))
    return next((words for rx, words in LS_SKIP_WORDS if rx.match(key)), str(k))


def ls_skip_rows(skipped, rules=None):
    """the "titles not picked" counts by the words the page says, most first: reasons with the same words are one row"""
    n = collections.Counter()
    for k, v in (skipped or {}).items():
        n[ls_skip_words(k, rules)] += _int(v)
    return n.most_common()


def ls_note_words(t):
    """a Leaving Soon note as the page says it: the rule by its name ("On a watchlist: ..."), not its config key"""
    k, sep, rest = str(t or "").partition(": ")
    t = f"{LS_RULE_WORDS[k]}: {rest}" if sep and k in LS_RULE_WORDS else str(t or "")
    return re.sub(r"\b(\d+ (?:of \d+ )?\w+)\(s\)", lambda m: m.group(1) + ("" if m.group(1).startswith("1 ") and
                                                                      " of " not in m.group(1) else "s"), t)


def ls_keep_btn(n, x, libs, ov=None):
    """Keep on a Leaving Soon row: hold it out now (Leaving Soon's own state) and stage Keep (pending overlay). In a
    library with no Keep profile (ov known, no Keep for it) the button only holds it out: it says so"""
    if n not in (libs or {}) or not re.match(r"^(tmdb|tvdb):\d{1,10}\Z", str(x.get("key") or "")) or \
            _int(x.get("id")) <= 0:
        return ""
    hold = ov is not None and "Keep" not in (ov.get(n) or ())
    # why it says Hold out, in words a phone shows (a hover title never shows on touch)
    note = ("<div class='mut lsnote'>For now only: this library has no Keep profile, so it can come back at the next "
            "run.</div>") if hold else ""
    return act_form({"do": "ls-keep", "instance": n, "item": str(_int(x["id"])), "key": x["key"],
                     "title": str(x.get("title") or "")[:200], "year": str(_int(x.get("year")) or ""),
                     "label": "Hold out (this run only)" if hold else "Stage: Keep this copy",
                     "hint": "Holds it out of Leaving Soon now. It can't be made permanent here: this library has "
                             "no Keep profile" if hold else ""}, "/leaving-soon", "small") + note


LS_ID_KEYS = {"tmdbId": "tmdb", "tvdbId": "tvdb"}


def ls_staged_keys(edits):
    """the Leaving Soon rows a staged Keep this copy is for (R14-F10): "library:tmdb:49047" from the edit's own
    external id (stage() stores id_key and id, never the arr's item id), and "library:<item>" for an edit that
    carries an item id"""
    out = set()
    for e in edits or ():
        if not (isinstance(e, dict) and e.get("kind") == "overlay" and e.get("variant") == "Keep"):
            continue
        n = str(e.get("instance") or "")
        k = LS_ID_KEYS.get(str(e.get("id_key") or ""))
        if k and _int(e.get("id")) > 0:
            out.add(f"{n}:{k}:{_int(e['id'])}")
        else:
            kk, _, v = str(e.get("key") or "").partition(":")
            if LS_ID_KEYS.get(kk) and _int(v) > 0:
                out.add(f"{n}:{LS_ID_KEYS[kk]}:{_int(v)}")
        if _int(e.get("item")) > 0:
            out.add(f"{n}:{_int(e['item'])}")
    return out


def ls_keep_cell(n, x, libs, ov=None, staged=()):
    """a Leaving Soon row's action: Keep this copy, or, once staged and not applied yet, what is left to do (apply on
    Changes before the grace period ends) with the button grayed to Staged (R14-F10)"""
    if f"{n}:{x.get('key')}" in staged or f"{n}:{_int(x.get('id'))}" in staged:
        dl = x.get("deadline")
        before = f" before {_date(dl)}" if isinstance(dl, (int, float)) and not isinstance(dl, bool) else ""
        return (f"<span class='pill p-find lsstaged' title='Staged on Changes: it stays once you apply the plan'>Keep "
                f"staged</span> <span class=mut>· <a href='/changes'>apply on Changes{_e(before)}</a></span> "
                "<button type=button class='small lsdone' disabled>Staged</button>")
    return ls_keep_btn(n, x, libs, ov)


def ls_rule_cell(x):
    """a Leaving Soon row's why: the rule that put the title there (a pill in words, the config key on hover), then
    the reason in words"""
    r = str(x.get("rule") or "")
    # one pill per rule, in words (the config key on hover), so the Why column never pushes
    # the deadline and Keep this copy off the card ("per season:" stays plain text in front)
    lead, sep, rest = r.partition(": ") if r.startswith("per season: ") else ("", "", r)
    pills = "".join(f"<span class='pill p-mut pw' title='{_e(x_)}'>{_e(ls_rule_words(x_))}</span> "
                    for x_ in rest.split(", ") if x_)
    # days in words ("3 years ago"), and a per-season reason one line per season
    reason = str(x.get("reason") or "")
    if sep:
        # "per season:" is said once, in front: not again inside the reason's "(per season; rule: …)"
        reason = reason.replace("(per season; rule: ", "(rule: ")
    why = re.split(r"; (?=S\d+ |the newest )", ls_days_text(reason))
    # 1.0.10 (36): the pills on a line, then one reason a line (a season each), never one block of text
    return (f"<span class=ln>{(f'<span class=mut>{_e(lead)}:</span> ' if sep else '') + pills}</span>" if pills or sep
            else "") + ln_html(_e(w) for w in why)


# each Leaving Soon rule as the household reads it; the config key stays on hover and in the Rules table
LS_RULE_WORDS = {"watched_more_than_days": "Watched long ago", "never_played_added_more_than_days": "Never played",
                 "tag_schedules": "Tag schedule", "min_age_days": "Added recently",
                 "exclude_played_within_days": "Played recently", "not_requested_within_days": "Requested recently",
                 "keep_requested_by": "Requested by", "per_season": "Judged per season",
                 "keep_latest_episodes": "Newest episodes kept", "skip_favorites": "Favorites",
                 "favorites_users": "Whose favorites", "rating_below": "Rating below", "rating_above": "Rating above",
                 "rating_source": "Rating source", "genres_in": "Genres", "genres_not_in": "Not these genres",
                 "labels_in": "Labels", "labels_not_in": "Not these labels", "resolution_in": "Resolutions",
                 "video_codec_in": "Video codecs", "skip_in_playlists": "In a playlist",
                 "skip_in_collections": "In a collection", "keep_tags": "Kept by tag",
                 "skip_watchlisted": "On a watchlist", "keep_until_requester_watched": "Until the requester watched",
                 "require_all_users_watched": "Everyone watched", "sonarr_status": "Series status",
                 "keep_franchise_watched_days": "Franchise watched recently", "min_size_gb": "Smallest size",
                 "disk_tiers": "Disk tiers", "order_by": "Order", "free_target_gb": "Free space goal (GB)",
                 "free_target_percent": "Free space goal (%)", "max_per_run": "Most per run"}


def ls_rule_words(rule):
    """a rule as the report names it ("watched_more_than_days", "tag_schedules: kids-temp", "per season: a, b") ->
    words ("Watched long ago", "Tag schedule (kids-temp)", "Per season: …"); an unknown key as it is"""
    r = str(rule or "")
    if r.startswith("per season: "):
        return "Per season: " + ", ".join(ls_rule_words(x.strip()) for x in r[len("per season: "):].split(","))
    k, sep, rest = r.partition(": ")
    if sep and k in LS_RULE_WORDS:
        return f"{LS_RULE_WORDS[k]} ({rest})"
    return LS_RULE_WORDS.get(r, r)


# the rules a library can set, in the order the page lists them (the read-only summary; the config holds them)
LS_RULE_SHOWN = ("watched_more_than_days", "never_played_added_more_than_days", "tag_schedules", "min_age_days",
                 "exclude_played_within_days", "not_requested_within_days", "keep_requested_by", "per_season",
                 "keep_latest_episodes", "skip_favorites", "favorites_users", "rating_below", "rating_above",
                 "rating_source", "genres_in", "genres_not_in", "labels_in", "labels_not_in", "resolution_in",
                 "video_codec_in", "skip_in_playlists", "skip_in_collections", "keep_tags", "skip_watchlisted",
                 "keep_until_requester_watched", "require_all_users_watched", "sonarr_status",
                 "keep_franchise_watched_days", "min_size_gb", "disk_tiers", "order_by", "free_target_gb",
                 "free_target_percent", "max_per_run")


# the rules whose value is a number
LS_RULE_NUMBERS = arrtool.LEAVING_SOON_DAYS + ("keep_latest_episodes", "rating_below", "rating_above",
                                               "keep_franchise_watched_days", "min_size_gb", "free_target_gb",
                                               "free_target_percent", "max_per_run")


def ls_rule_value(v):
    if isinstance(v, dict):
        return ", ".join(f"{k}: {ls_rule_value(x)}" for k, x in v.items() if not str(k).startswith("_"))
    if isinstance(v, list):
        return ", ".join(ls_rule_value(x) for x in v)
    return "on" if v is True else "off" if v is False else str(v)


def ls_days_words(d):
    """a number of days as people say it: '2 years', '6 months', '3 weeks', '12 days'; anything else as it is"""
    if isinstance(d, bool) or not isinstance(d, (int, float)):
        return str(d)
    d = int(d)
    if d >= 365:
        y = d / 365
        return f"{num_text(round(y * 2) / 2)} year{'' if round(y * 2) / 2 == 1 else 's'}"
    if d >= 60:
        return f"{round(d / 30.4)} months"
    if d >= 14 and d % 7 == 0:
        return f"{d // 7} weeks"
    return plural(d, "day")


def ls_last_words(d):
    """"in the last …": "1 year" (never "the last year": the rule beside it says "over 1 year"), "6 months", "2 weeks",
    "day" ("the last day")"""
    w = ls_days_words(d)
    return w[2:] if w.startswith("1 ") and "year" not in w else w


def ls_days_text(t):
    """a report's '1102 d ago' / 'over 730 d' as words ('3 years ago', 'over 2 years')"""
    return re.sub(r"\b(\d{1,6}) d\b", lambda m: ls_days_words(int(m.group(1))), str(t or ""))


LS_ORDER_WORDS = {"activity": "The title played or added longest ago goes in first", "size": "The biggest title goes in first",
                  "gbh": "The title with the most GB per hour goes in first"}


def _ls_any(v, last=" or "):
    """a rule's list of names in bold: "Horror", "a or b", "a, b or c" (last: the word before the last one)"""
    names = [f"<b>{_e(str(x)[:60])}</b>" for x in (v if isinstance(v, (list, tuple)) else [v])][:30]
    return last.join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


# a Leaving Soon rule as a true sentence (its value in words; "" for a switch that is off): the rules that put a title in
# say "goes in", those that keep one out "stays out", those that let only some titles in "Only … can go in". Every key
# of LS_RULE_SHOWN has one (a test)
LS_RULE_SENTENCE = {
    "watched_more_than_days": lambda v: f"Watched over <b>{ls_days_words(v)}</b> ago → goes in",
    "never_played_added_more_than_days": lambda v: (f"Never played, and its files came over "
                                                    f"<b>{ls_days_words(v)}</b> ago → goes in"),
    "min_age_days": lambda v: f"Added, or its files came, in the last <b>{ls_last_words(v)}</b> → stays out",
    "exclude_played_within_days": lambda v: f"Played in the last <b>{ls_last_words(v)}</b> → stays out",
    "not_requested_within_days": lambda v: f"Requested in the last <b>{ls_last_words(v)}</b> → stays out",
    "keep_latest_episodes": lambda v: f"The newest <b>{_int(v)}</b> episodes always stay",
    "max_per_run": lambda v: f"At most <b>{_int(v)}</b> titles a run",
    "keep_requested_by": lambda v: f"Requested in Seerr by {_ls_any(v)} → stays out",
    "skip_favorites": lambda v: "A user's favorite → stays out" if v else "",
    "favorites_users": lambda v: f"Only the favorites of {_ls_any(v)} count",
    "rating_below": lambda v: f"Only titles rated below <b>{_e(num_text(v))}</b> can go in",
    "rating_above": lambda v: f"Only titles rated above <b>{_e(num_text(v))}</b> can go in",
    "rating_source": lambda v: f"Ratings are read from <b>{_e(v)}</b>",
    "genres_in": lambda v: f"Only titles with the genre {_ls_any(v)} can go in",
    "genres_not_in": lambda v: f"With the genre {_ls_any(v)} → stays out",
    "labels_in": lambda v: f"Only titles with the label {_ls_any(v)} can go in",
    "labels_not_in": lambda v: f"With the label {_ls_any(v)} → stays out",
    "resolution_in": lambda v: f"Only titles whose files are all {_ls_any(v)} can go in",
    "video_codec_in": lambda v: f"Only titles whose files are all {_ls_any(v)} can go in",
    "skip_in_playlists": lambda v: "In a playlist → stays out" if v else "",
    "skip_in_collections": lambda v: (f"In the collection {_ls_any(v)} → stays out" if isinstance(v, (list, tuple)) and v
                                        else "In another collection → stays out" if v else ""),
    "keep_tags": lambda v: f"Tagged {_ls_any(v)} in Radarr or Sonarr → stays out",
    "skip_watchlisted": lambda v: "On a user's watchlist → stays out" if v else "",
    "keep_until_requester_watched": lambda v: "Requested, and not watched by its requester yet → stays out" if v else "",
    "require_all_users_watched": lambda v: ("Not watched by every user yet → stays out" if v == "all" else
                                            f"Not watched by each of {_ls_any(v, ' and ')} yet → stays out"),
    "sonarr_status": lambda v: {"any": "", "ended": "Only series that have <b>ended</b> can go in",
                                "continuing": "Only series that <b>haven't ended</b> can go in"}[v],
    "keep_franchise_watched_days": lambda v: (f"Another movie of its collection played in the last "
                                              f"<b>{ls_last_words(v)}</b> → stays out"),
    "disk_tiers": lambda v: ", ".join(f"below <b>{_e(num_text(p))}%</b> free, the day rules go down to "
                                     f"<b>{_e(ls_days_words(d))}</b>" for p, d in v).capitalize(),
    "order_by": lambda v: LS_ORDER_WORDS.get(v, f"Order: <b>{_e(v)}</b>"),
    "min_size_gb": lambda v: f"Smaller than <b>{_e(v)} GB</b> → stays out",
    "free_target_gb": lambda v: f"Stops once <b>{_e(v)} GB</b> would be free",
    "free_target_percent": lambda v: f"Stops once <b>{_e(v)}%</b> would be free",
    "per_season": lambda v: "Each season is judged on its own" if v else "Judged as a whole series",
}


def ls_rule_line(k, v):
    """one rule as a sentence ("" for a switch that is off); a value its sentence can't read: its name and that value"""
    if k == "tag_schedules" and isinstance(v, dict) and v and all(
            isinstance(d, (int, float)) and not isinstance(d, bool) for d in v.values()):
        # H11: "Tagged kids-temp, and its files came over 30 days ago → goes in" (the files' date, never before the add)
        return "<br>".join(f"Tagged <b>{_e(t)}</b>, and its files came over <b>{ls_days_words(d)}</b> ago → goes in"
                           for t, d in list(v.items())[:20])
    try:
        if k in LS_RULE_NUMBERS and (isinstance(v, bool) or not isinstance(v, (int, float))):
            raise ValueError(k)
        return LS_RULE_SENTENCE[k](v)
    except (KeyError, TypeError, ValueError):
        return f"{_e(LS_RULE_WORDS.get(k, k))}: <b>{_e(ls_rule_value(v)[:300])}</b>"


def ls_rules_section(rules):
    """Leaving Soon → Rules per library: what each library's rules are, read-only, one sentence a rule, folded. The
    rules that put a title in say "goes in"; every other one only narrows, orders or limits them"""
    if not isinstance(rules, dict) or not rules:
        return ""
    n_ = sum(1 for v in rules.values() if isinstance(v, dict))
    out = ["<section id=rules><h2>Rules per library</h2><details class=lsrules><summary>Show the rules "
           f"({plural(n_, 'library', 'libraries')})</summary>"
           "<p>Change these on <a href='/settings?tab=rules&amp;open=leaving_soon#ls-libraries'>Settings → Rules → "
           "Leaving Soon</a> <span class=mut>(the rarer ones in the config file: <a href='/help#leaving-soon'>Help → "
           f"Leaving Soon</a>, and every rule in the <a href='{REPO_URL}/blob/main/docs/leaving-soon.md#more-rules' "
           "target=_blank rel=noopener>Leaving Soon guide ↗</a>)</span>. Keep "
           "this copy, the grace period, recent plays and requests and Read only libraries always win.</p>"]
    for n, lib in sorted(rules.items()):
        if not isinstance(lib, dict):
            continue
        said = [(k, ls_rule_line(k, lib[k])) for k in LS_RULE_SHOWN if lib.get(k) not in (None, [], {})]
        lines = [f"<li title='{_e(k)}'>{x}</li>" for k, x in said if x]
        out.append(f"<h3>{_e(n)}</h3>" + (f"<ul class=lsr>{''.join(lines)}</ul>" if lines
                                          else "<p class=mut>No rule is set for this library yet.</p>"))
    return "".join(out) + "</details></section>"


def ls_shrink_cell(x):
    """efficient_first: the grace deadline cell of a title past its first grace period"""
    v = str(x.get("variant") or "")
    head = ("<span class=ok>Efficient</span>: a smaller copy is looked for, unless it already ranks Tier 7 or better" if v == "Efficient" else
            "<b class=warn>stage as Efficient</b>")
    return f"{head}<br><span class=mut>final deadline {_date(x['deadline'])}</span>"


def ls_servers_words(servers):
    """where the collection is, for the How it works lead: the media servers the libraries use"""
    names = [arrtool.LS_LABEL[k] for k in arrtool.LS_SERVERS if k in set(servers or ())]
    if not names:
        return "your media server (Plex, Jellyfin or Emby, per library)"
    return " and ".join(names) if len(names) < 3 else "Plex, Jellyfin and Emby"


# Leaving Soon's filters: text (title, why, path), library and order, for Last run and Past the grace period
LS_Q_FIELDS = ("title", "year", "why", "reason", "path")
LS_SORTS = {"title": lambda x: str(x.get("title") or "").lower(),
            # a unix time; a row without one last
            "deadline": lambda x: x["deadline"] if isinstance(x.get("deadline"), (int, float))
            and not isinstance(x.get("deadline"), bool) else float("inf"),
            "size": lambda x: _int(x.get("size"))}
LS_SORT_DIR = {"title": "asc", "deadline": "asc", "size": "desc"}    # soonest deadline and biggest first
# short: on a phone the order select sits beside the library select ("Order: as the sync left them" was cut)
LS_SORT_WORDS = (("", "Order: as synced"), ("title", "Order: title"), ("deadline", "Order: grace deadline"),
                 ("size", "Order: size"))


def ls_filter(d, q):
    """Leaving Soon's page data with only the rows the filters keep (q, lib, sort, dir from the request; each checked
    against a fixed list or LS_Q_FIELDS' text rule). The page's counts and summary stay the whole run's. -> (data,
    the filters in use)"""
    lr = d.get("last_run") if isinstance(d.get("last_run"), dict) else None
    names = [str(lb.get("instance")) for lb in (lr or {}).get("libraries") or [] if isinstance(lb, dict)]
    fq = filter_q(q.get("q"))
    # lib= with why= names the title's library for "Why is it in": it filters only without why
    lib = filter_lib(q.get("lib"), names) if not q.get("why") else ""
    sort = q.get("sort") if q.get("sort") in LS_SORTS else ""
    dd = q.get("dir") if q.get("dir") in SORT_DIRS else LS_SORT_DIR.get(sort, "asc")
    f = {"q": fq, "lib": lib, "sort": sort, "dir": dd if sort and dd != LS_SORT_DIR[sort] else "", "names": names,
         # before filtering: an empty Past the grace period says "none", not "nothing matches"
         "past_any": any(isinstance(lb, dict) and lb.get("past_grace") for lb in (lr or {}).get("libraries") or [])}
    if not lr or not (fq or lib or sort):
        return d, f
    libs_ = []
    for lb in lr.get("libraries") or []:
        if not isinstance(lb, dict) or (lib and str(lb.get("instance")) != lib):
            continue
        lb = dict(lb)
        for k in ("in", "added", "removed", "past_grace"):
            if isinstance(lb.get(k), list):
                lb[k] = sort_rows(row_filter(lb[k], fq, LS_Q_FIELDS), sort, dd, LS_SORTS)
        libs_.append(lb)
    return dict(d, last_run=dict(lr, libraries=libs_)), f


def ls_uncounted_words(lines):
    """the plays a second media server has that Leaving Soon doesn't see (arrtool.ls_uncounted_plays), as one warning"""
    lines = [str(x) for x in lines or []]
    return (" ".join(lines) + " A title someone watched only there can look unwatched, so check the list before you "
            "delete anything.") if lines else ""


def render_leaving_soon(d, libs=None, note="", err="", ov=None, q=None):
    """/leaving-soon: read-only. The titles in (or about to enter) the Plex collection, each with its reason and
    grace deadline. Never a Run now for the job (it writes to Plex); commands are shown to paste. q: the request's
    filters (ls_filter)"""
    d, filt = ls_filter(d, q or {})
    filt_on = bool(filt["q"] or filt["lib"])
    show_all = page_url("/leaving-soon")
    out = [flash_html(note, err)]
    col = d.get("collection") or "Leaving Soon"
    off = not d.get("enabled")
    if off:
        out.append(ls_off_steps(d) + ls_preview_html(d, libs))
    if d.get("needs_server"):
        out.append(f"<section class=warn><p>{settings_links_html(d['needs_server'])}</p></section>")
    if d.get("plex_owner_plays_only"):
        out.append(f"<section class=warn><p>{_e(LS_OWNER_PLAYS_WORDS)}</p></section>")
    if d.get("uncounted"):
        out.append(f"<section class=warn><p>{_e(ls_uncounted_words(d['uncounted']))}</p></section>")
    j = d.get("job") or {}
    _, pill = job_pill("leaving-soon", j)
    out.append(ls_summary_html(d) + ls_came_back_html(d.get("came_back"), libs))
    out.append("<section><h2>How it works</h2>" + help_list(
        [Html("After that, the next plan on <a href='/changes'>Changes</a> lists them to be unmonitored" +
              ("" if d.get("unmonitor") else " (unmonitoring is off in the Leaving Soon rules)") +
              ". Nothing changes in Radarr and Sonarr until you apply that plan."),
         Html("Nothing is deleted by a job: only <b>Delete ticked…</b> below, which you press, after a danger "
              "confirm. The collection itself is never deleted.") if (d.get("delete") or {}).get("enabled") and not off
         else "Nothing is deleted while Leaving Soon is off. The collection itself is never deleted." if off and
         (d.get("delete") or {}).get("enabled") else
         "Nothing is deleted while Delete is off (it's off now). With Delete on, you still delete each title "
         "yourself, on a confirm page, after its grace period. The collection itself is never deleted.",
         ("Watching a title, or requesting it in Seerr, takes it out again at the next sync" if d.get("seerr") else
          "Watching a title takes it out again at the next sync") + (
             " (in Plex without Tautulli: only the token's own account's plays count, see above)."
             if d.get("plex_owner_plays_only") else
             " (a play on a server whose watch history isn't read doesn't count, see above)." if d.get("uncounted") else "."),
         *[LS_MS_PLAYS_WORDS.format(label=arrtool.LS_LABEL[k]) for k in d.get("ms_kinds") or []
           if k in arrtool.LS_LABEL],
         *(["Pinning the collection to Home (plex_promote) is Plex only: Jellyfin and Emby have no Home or "
            "Recommended pinning this tool can set, so their collections are not pinned."]
           if d.get("promote_plex_only") else []),
         "Everyone who uses that media server sees the collection."],
        lead=Html(f"Titles your rules pick go into the collection <b>{_e(col)}</b> in "
                  + ls_servers_words(d.get("servers"))
                  + f" for <b>{_e(plural(d.get('grace_days'), 'day'))}</b>.")) +
               f"<p>Leaving Soon sync <span class=mut>(it changes the collection only)</span>: "
               f"{'<span class=ok>on</span>' if j.get('enabled') else '<span class=mut>off</span>'} · "
               # its state once: "never run", or the last run's pill and when
               + (f"last run {pill} {when_text(j.get('last'))}" if j.get("last") else "never run")
               + (f" · {_e(summary_text(j.get('summary')))}" if j.get('summary') else "") + "</p></section>")
    lr = d.get("last_run")
    stageable = set()
    staged = set(_strs(d.get("staged_keep")))

    def cb(n, x):
        c = bulk_cb("bulk-ls", ov, n, x.get("id"))
        if c:
            stageable.add(n)
        elif ov is not None and n not in ov and n not in (libs or {}):
            # say why there's no tick box: a read-only library takes no Keep or Efficient entry
            return ("<span class=mut title='Keep this copy and Efficient entries are only for managed libraries'>"
                    "Read only: Keep this copy is for Managed libraries</span> ")
        return c
    # off and never synced: no empty Last run, Past the grace period or Undo sections (the steps above come first)
    quiet = off and not lr
    out.append("" if quiet else "<section><h2>Last run</h2>")
    if lr and filt["names"]:
        out.append(filter_bar("/leaving-soon", filt, filt["names"], keep={"dir": filt["dir"]},
                              placeholder="filter by title, why or path", sorts=LS_SORT_WORDS))
    if lr and filt_on and not any(lb.get("in") or lb.get("added") or lb.get("removed") or lb.get("past_grace")
                                  for lb in lr.get("libraries") or []):
        out.append(nothing_matches(filt["q"], show_all, f" in {filt['lib']}" if filt["lib"] and filt["q"] else ""))
    if lr:
        # the time once (_when is already relative), then what the run did
        did = ("stopped" if lr.get("error") and not lr.get("libraries") else
               "changed the collection" if lr["mode"] == "apply" else "dry run")
        out.append(f"<p>{_when(lr.get('at'))} <span class=mut>({did})</span></p>")
        hint_at = len(out)               # H12: the tick boxes' hint goes here, above the first table, once known
        if lr.get("error"):
            # one media server for every library: the error names it and links its own key (1.0.5)
            sv = [k for k in arrtool.LS_SERVERS if k in set(d.get("servers") or ())]
            out.append(f"<div class='bad errbox'>{error_fix_html(lr['error'], sv[0] if len(sv) == 1 else None)}"
                       "</div>")
        # the button notes and "Why is a title in" are said once, after the last library (not under each table)
        hold_libs, keep_note, why_note = [], False, False
        for lb in lr.get("libraries") or []:
            if filt_on and not (lb.get("in") or lb.get("added") or lb.get("removed")):
                continue                 # the filters left nothing of this library's run
            verb = "" if lr["mode"] == "apply" else "would be "
            # each library folds on its own (a long page with several); one with titles in starts open
            out.append(f"<details class=libfold{' open' if lb['in'] or lb['added'] else ''}><summary><h3>"
                       f"{_e(lb['instance'])} &rarr; {_e(arrtool.LS_LABEL.get(lb.get('server'), 'Plex'))} "
                       f"{_e(lb['section'])}: {len(lb['in'])} in {_e(col)}</h3></summary>")
            if lb["in"]:
                # one column layout for every library's table, so they line up library to library
                out.append("<table class=lsin><colgroup><col class=ls-t><col><col class=ls-d><col class=ls-g>"
                           "<col class=ls-a></colgroup><tr><th>title</th><th>why</th><th>since</th><th>grace deadline</th>"
                           "<th class=act><span class=sr>Actions</span></th></tr>" + "".join(
                    "<tr><td>" + with_poster(
                        lb['instance'], x.get('id'), x['title'], title_link(x['title'], lb['instance'], x.get('id'), libs)
                        + (' (' + _e(x['year']) + ')' if x.get('year') else ''), cb(lb['instance'], x)) + "</td>"
                    f"<td>{ls_rule_cell(x)}</td><td>{_date(x['entered'])}</td><td>"
                    + (f"<b class=warn>{_date(x['deadline'])}: offered by plan</b>" if x["due"] else
                       ls_shrink_cell(x) if x.get("shrink") else ls_deadline(x["deadline"]))
                    + f"</td><td class=act>{ls_keep_cell(lb['instance'], x, libs, ov, staged)}</td></tr>" for x in lb["in"][:LS_PAGE_ROWS])
                    + "</table>" + ls_more(len(lb["in"])))
                if any(x.get("shrink") for x in lb["in"]):
                    out.append(help_list(
                        [Html("Tick them and <b>Stage selected: Efficient</b> above, then apply the plan on Changes."),
                         EFFICIENT_LIMIT_WORDS,
                         "The title leaves only at its final deadline if it is still not played."],
                        lead=Html("<b>Efficient first</b> (leaving_soon.efficient_first): these titles are past the "
                                  "first grace period.")))
            # a title added this run is also in the list above: show it once, there
            inkeys = {(x.get("id"), x.get("title")) for x in lb["in"][:LS_PAGE_ROWS]}
            added = [x for x in lb["added"] if (x.get("id"), x.get("title")) not in inkeys]
            if len(added) < len(lb["added"]):
                k_, m_ = len(lb['added']) - len(added), len(lb['added'])
                # "The 1 title added this run is in the list above", not "1 of the 1 … are"
                out.append("<p class=mut>" + (
                    f"The {plural(m_, 'title')} {verb}added this run {'is' if m_ == 1 else 'are'} in the list above."
                    if k_ == m_ else f"{k_} of the {m_} {verb}added this run are in the list above.") + "</p>")
            if added:
                out.append(f"<p><b>{len(added)}</b> {verb}added:</p><table><tr><th>title</th><th>why</th>"
                           "<th>grace deadline</th><th class=act><span class=sr>Actions</span></th></tr>" + "".join(
                               f"<tr><td>{cb(lb['instance'], x)}{title_link(x['title'], lb['instance'], x.get('id'), libs)}"
                               f"</td><td>{ls_rule_cell(x)}</td><td>{ls_deadline(x['deadline'])}"
                               f"</td><td class=act>{ls_keep_cell(lb['instance'], x, libs, ov, staged)}</td></tr>"
                               for x in added[:LS_PAGE_ROWS]) + "</table>" + ls_more(len(added)))
            if lb["in"] or lb["added"]:
                # the help names the button this table shows; a library with no Keep profile has no
                # tick boxes either (nothing to stage), and says so
                if ov is not None and "Keep" not in (ov.get(lb["instance"]) or ()):
                    hold_libs.append((lb["instance"], lb["instance"] in stageable))
                else:
                    keep_note = True
            if lb["removed"]:
                # H12: a taken-out title with its year, as the rows above show theirs
                # L9 (1.0.6): the title column held to its words (class lsout), so "why" sits beside it, not 500 px off
                out.append(f"<p><b>{plural(len(lb['removed']), 'title')}</b> {verb}taken out of the collection:</p><table class=lsout><tr><th>title</th><th>why</th>"
                           "</tr>" + "".join(f"<tr><td>{_e(ls_title_year(x))}</td><td>{_e(x['why'])}</td></tr>"
                                             for x in lb["removed"][:LS_PAGE_ROWS]) + "</table>"
                           + ls_more(len(lb["removed"])))
            if lb["waiting"]:
                out.append(f"<p class=mut>{lb['waiting']} more match and wait for a later run "
                           f"<span title='Config file: leaving_soon.libraries.{_e(lb['instance'])}.max_per_run'>"
                           "(each run takes a set number, set in the config file)</span>.</p>")
            for f in lb["failed"]:
                # a collection write the media server didn't take: what to check there, then the exact words
                out.append(f"<div class='bad errbox'>Failed: "
                           f"{error_fix_html(f, lb.get('server') if lb.get('server') in ERROR_APP_CARD else 'plex')}"
                           "</div>")
            why_note = why_note or bool(lb["in"] or lb["added"])
            for nt in lb.get("notes") or []:
                out.append(f"<p class=mut>{_e(ls_note_words(nt))}</p>")
            if lb["skipped"]:
                lrules = (d.get("rules") or {}).get(lb["instance"]) if isinstance(d.get("rules"), dict) else None
                out.append("<details class=lsskip><summary>Titles not picked, by reason</summary>" + labeled_rows(
                    [[("Reason", _e(w), ""), ("Titles", _e(v), "")]
                     for w, v in ls_skip_rows(lb["skipped"], lrules)]) + "</details>")
            out.append("</details>")
        if keep_note:
            out.append("<p class=mut>Keep this copy: the title leaves the list at the next sync, and once you apply "
                       "it on Changes it is never put back. The button itself changes nothing in the media server or "
                       "Radarr/Sonarr.</p>")
        if hold_libs:
            names = sorted({n for n, _ in hold_libs})
            out.append("<p class=mut>Hold out (this run only) takes a title out of the collection for now. The next "
                       "run takes it out. The button changes nothing in the media server or Radarr/Sonarr. "
                       + _e(" and ".join(names)) + (" has" if len(names) == 1 else " have")
                       + " no Keep profile, so the title can come back at a later run"
                       + (": the tick boxes there stage Efficient, not Keep this copy." if any(st for _, st in hold_libs)
                          else ".") + "</p>")
        if why_note:
            out.append("<p class=mut>Why is a title in, or not? <a href='#why'>Check one title ↓</a> "
                       "(it only reads: each rule, one by one).</p>")
        for x in lr.get("promote") or []:
            out.append(f"<p class=mut>{_e(x)}</p>")
    elif not quiet:
        out.append("<p class='mut emptyl'>No sync yet: the Leaving Soon sync fills this in (its time is on Settings → Schedule).</p>")
    if lr and stageable:
        out.insert(hint_at, f"<p class='mut lshint'>{_e(bulk_hint_words())}</p>")
    if d.get("dry_run") and d.get("enabled"):
        # H12: one fold that says what it is (while Leaving Soon is off, ls_preview_html has it)
        out.append("<details class='cmd lsdry'><summary>Dry run command (changes nothing)</summary>"
                   f"<code class=cmd>{_e(d['dry_run'])}</code></details>")
    out.append((bulk_form("bulk-ls", ov, stageable, "/leaving-soon", section=True, hint=False) if stageable else "")
               + ("" if quiet else "</section>") + render_ls_past_grace(d, libs, filt if filt_on else None))
    u = d.get("undo")
    if not u and off:
        # nothing to undo and nothing can be written while it is off: no empty Undo section
        out.append(ls_rules_section(d.get("rules")) + ls_why_section(d))
        return page("Leaving Soon", "".join(out), current="/leaving-soon")
    out.append("<section><h2>Undo</h2>")
    if u and u.get("nothing"):
        out.append(f"<p class=pline>Newest run: {journal_html(u['journal'])}. {_e(UNDO_NOTHING_LS)}</p>")
    elif u:
        out.append(f"<p class=pline>Newest run: {journal_html(u['journal'])}.</p><div class=btnrow>{undo_button(u['journal'])} "
                   "<span class=mut>shows what goes back, then asks</span></div>" + undo_cmd(u["command"], "On the server: this dry run "
                   "shows what an undo would change. Add --apply to do it."))
    else:
        out.append("<p class=mut>Leaving Soon has never changed anything in a media server.</p>")
    out.append(ALL_UNDOS + "</section>" + ls_rules_section(d.get("rules")) + ls_why_section(d))
    return page("Leaving Soon", "".join(out), current="/leaving-soon")


def ls_preview_html(d, libs=None):
    """Leaving Soon while it is off: who would enter and why, from a preview (`leaving-soon` without --apply). Only
    reading: no form, tick box, button or date here. With none yet, the command that makes one"""
    pv = d.get("preview") if isinstance(d.get("preview"), dict) else None
    ready = bool(d.get("libraries")) and not d.get("needs_server")
    cmd = ("<details class='cmd lsdry'><summary>Preview command (changes nothing)</summary>"
           f"<code class=cmd>{_e(d['dry_run'])}</code></details>") if ready and d.get("dry_run") else ""
    # 1.3.0 (M1-4): the same command from the page; the service adds nothing to it
    now_ = f"<p>{post_form(LS_PREVIEW_POST, {}, 'Preview again' if pv else 'Preview now', 'small')}</p>" if cmd else ""
    if not pv:
        return ("<section id=ls-preview><h2>See who would enter first</h2><p>A preview lists the titles your rules "
                "would pick, and why. It only reads: nothing goes into a collection.</p>"
                f"{now_}{cmd}</section>") if cmd else ""
    out = ["<section id=ls-preview><h2>Preview: who would enter</h2>"
           f"<p>This is a preview, made {_when(pv.get('at'))}. These titles are in no collection, no days are "
           f"counted, and nothing was changed.</p>{now_}"]
    if pv.get("error"):
        out.append(f"<div class='bad errbox'>The preview stopped: {_e(plain_error(pv['error']))}</div>")
    elif not pv["libraries"]:
        out.append("<p>It read no library.</p>")
    rules = d.get("rules") if isinstance(d.get("rules"), dict) else {}
    for lb in pv["libraries"]:
        rows = lb["added"]
        out.append(f"<details class=libfold{' open' if rows else ''}><summary><h3>{_e(lb['instance'])} &rarr; "
                   f"{_e(arrtool.LS_LABEL.get(lb.get('server'), 'Plex'))} {_e(lb['section'])}: "
                   f"{len(rows)} would enter</h3></summary>")
        if rows:
            out.append("<table class=lsout><tr><th>title</th><th>why</th></tr>" + "".join(
                f"<tr><td>{title_link(x['title'], lb['instance'], x.get('id'), libs)}"
                + (f" ({_e(x['year'])})" if x.get("year") else "") + f"</td><td>{ls_rule_cell(x)}</td></tr>"
                for x in rows[:LS_PAGE_ROWS]) + "</table>" + ls_more(len(rows)))
        if lb["waiting"]:
            out.append(f"<p class=mut>{lb['waiting']} more match and would wait for a later run.</p>")
        if lb["still_in"]:
            out.append(f"<p class=mut>{plural(lb['still_in'], 'title')} {'is' if lb['still_in'] == 1 else 'are'} still "
                       "in the collection from when Leaving Soon was on.</p>")
        for nt in lb.get("notes") or []:
            out.append(f"<p class=mut>{_e(ls_note_words(nt))}</p>")
        if lb["skipped"]:
            out.append("<details class=lsskip><summary>Titles not picked, by reason</summary>" + labeled_rows(
                [[("Reason", _e(w), ""), ("Titles", _e(v), "")]
                 for w, v in ls_skip_rows(lb["skipped"], rules.get(lb["instance"]))]) + "</details>")
        out.append("</details>")
    return "".join(out) + cmd + "</section>"


def ls_preview_run(svc):
    """Preview now (LS_PREVIEW_POST): exactly `leaving-soon`, never --apply, and only while Leaving Soon is off -> {"message"}"""
    if arrtool.leaving_soon_conf(type("M", (), {"c": svc.cfg or {}})())["enabled"]:
        raise ValueError("Leaving Soon is on, so its daily run makes this list. Nothing was run.")
    if getattr(svc, "config_error", None):
        raise ValueError("The settings can't be read now. Nothing was run.")
    if not svc.ls_preview_lock.acquire(blocking=False):
        raise BlockingIOError("A preview is running already. Its result shows on this page.")
    try:
        r = svc.act_runner([sys.executable, ARRTOOL] + svc.flags() + ["leaving-soon"], JOB_TIMEOUT_MIN["leaving-soon"] * 60)
    finally:
        svc.ls_preview_lock.release()
    if r.returncode != 0:
        raise RuntimeError(stop_words((r.stdout or "") + (r.stderr or ""), rc=r.returncode, cmd="leaving-soon"))
    return {"ok": True, "message": "The preview is ready. Nothing was changed."}


def ls_off_steps(d):
    """Leaving Soon while it is off: said once, then the three real steps that turn it on. Step 2 is Turn Leaving
    Soon on… (B31, 1.0.8: the writer_switch save, a red confirm; never a config file edit)"""
    libs = [str(x) for x in d.get("libraries") or []]
    job_on = bool((d.get("job") or {}).get("enabled"))
    rules = ("/settings?tab=rules&open=leaving_soon#int-leaving_soon")
    done = lambda t: f" <span class=ok>Done: {_e(t)}.</span>"  # noqa: E731
    # APPS-6: what the config check would refuse step 2 for comes first, with the way to clear it
    stray, ro = _strs(d.get("stray")), _strs(d.get("read_only_rules"))
    block = ((f"<p>Leaving Soon has rules for {plural(len(stray), 'library', 'libraries')} you don't have: "
              f"<b>{_e(', '.join(stray))}</b>. Take {'it' if len(stray) == 1 else 'them'} out on "
              f"<a href='{_e(LS_LIBRARIES_HREF)}'>Settings → Rules → Leaving Soon → Libraries</a>.</p>" if stray else "")
             + (f"<p>It has rules for {plural(len(ro), 'Read only library', 'Read only libraries')}: "
                f"<b>{_e(', '.join(ro))}</b>. Take {'it' if len(ro) == 1 else 'them'} out of "
                "<code>leaving_soon.libraries</code> in the config file.</p>" if ro else ""))
    if block:
        block = "<div class='banner warn' id=ls-blocked><p><b>It can't be turned on yet.</b></p>" + block + "</div>"
    return ("<section id=ls-steps><h2>Leaving Soon is off</h2>" + block
            + "<p>Nothing is picked and nothing is changed. Three "
            f"steps turn it on{', once that is done' if block else ''}:</p><ol class=help>"
            f"<li>Fill in the rules on <a href='{_e(rules)}'>Settings → Rules → Leaving Soon</a>: each library's "
            "media server, its library there and the rules that put a title in."
            # 1.1.10: rules without their media server do nothing, so step 1 isn't done
            + ("" if not libs else done(f"rules are set for {plural(len(libs), 'library', 'libraries')}")
               if not d.get("needs_server") else " <span class=mut>It needs a media server first: see below.</span>") + "</li>"
            # B31 (1.0.8): a button with the red confirm every Settings switch has, not a config file edit
            "<li>Turn Leaving Soon on. It asks first, on a confirm page that says what it changes. Nothing is "
            "changed until its job runs."
            + ("<div class=btnrow>" + post_form(CONFIG_POST, {"section": "writer_switch", "switch":
                                                             "leaving_soon.enabled", "enabled": "on",
                                                             "from": "leaving-soon"}, "Turn Leaving Soon on…",
                                                 WRITER_ON_BTN) + "</div>"
               if d.get("auth", True) and libs and not block else
               " <span class=mut>Its button appears here once the problem above is fixed.</span>" if block else
               # the config check refuses Leaving Soon on with no library: no button that can only be refused
               " <span class=mut>Its button appears here once step 1 has a library.</span>" if not libs else
               " <span class=mut>The owner turns it on here, logged in.</span>") +
            f" <span class=mut>The same switch is on <a href='{_e(rules)}'>Settings → Rules → Leaving Soon</a>."
            "</span></li>"
            f"<li>Turn on its job, Leaving Soon sync, on <a class=nw href='{schedule_href('leaving-soon')}'>Settings → "
            "Schedule</a> (it asks first, on a red confirm page)." + (done("it is on") if job_on else "") + "</li>"
            "</ol><p class=mut>Deleting stays off after these steps: it has its own button, which appears here once "
            "Leaving Soon is on.</p></section>")


def ls_summary_html(d):
    """Leaving Soon's plain answer: how many titles are in the collection, which one leaves next and when, and the
    one thing the owner may want to do (keep one)"""
    lr = d.get("last_run") if isinstance(d.get("last_run"), dict) else None
    if not d.get("enabled") or not lr:
        return ""
    rows = [x for lb in lr.get("libraries") or [] if isinstance(lb, dict) for x in lb.get("in") or []
            if isinstance(x, dict)]
    past = sum(len(lb.get("past_grace") or []) for lb in lr.get("libraries") or [] if isinstance(lb, dict))
    if lr.get("error") and not rows:
        # 1.0.5: a sync that stopped read nothing: never "No title is in Leaving Soon" (its error is under Last run)
        return ("<p class=pans><b>The last sync stopped</b>, so nothing changed in the collection: why, and the fix, "
                "are under Last run below.</p>")
    if not rows:
        return "<p class=pans><b>No title is in Leaving Soon right now.</b> Nothing to do.</p>"
    nxt = min((x for x in rows if isinstance(x.get("deadline"), (int, float))), key=lambda x: x["deadline"],
              default=None)
    when = (f" The next grace period ends {_date(nxt['deadline'])} ({_e(nxt.get('title') or '?')})." if nxt else "")
    tail = (f" {plural(past, 'title')} past the grace period: see below." if past else
            " Nothing to do, unless you want to keep one: press <b>Stage: Keep this copy</b> on its row.")
    return f"<p class=pans><b>{plural(len(rows), 'title')} in {_e(d.get('collection') or 'Leaving Soon')}.</b>{when}{tail}</p>"


def ls_came_back_html(b, libs=None):
    """1.3.0 (I4-5): one line: how many titles Leaving Soon deleted are in the library again, and after how many days. "Back"
    says nothing of why: a restore or an import list looks the same as a request"""
    if not isinstance(b, dict) or not _int(b.get("deleted")):
        return ""
    back, unsure = [r for r in b.get("back") or [] if isinstance(r, dict)], _int(b.get("unsure"))
    names = ", ".join(f"{_e(title_words(r.get('title'), r.get('year')))} ({_e(r.get('instance'))}, after "
                      f"{plural(_int(r.get('days')), 'day') if _int(r.get('days')) else 'less than a day'})" for r in back[:20])
    n = _int(b["deleted"])
    return (f"<p id=came-back><b>{len(back):,} of {plural(n, 'deleted title')} {'is' if len(back) == 1 else 'are'} back in the library.</b>"
            + (f" {names}{f' and {len(back) - 20:,} more' if len(back) > 20 else ''}." if back else "")
            + f" <span class=mut>Whole titles deleted from Leaving Soon in the last {arrtool.LS_FORGET_DAYS} days, by the last library audit."
            + (f" {unsure:,} can't be told yet: no audit has looked since." if unsure else "") + "</span></p>")


def ls_why_rows(lines):
    """leaving-soon --title's output as one block per title: a heading that says the verdict, each rule a row (passes,
    or "this is the rule that keeps it out"), the closing count in words, and every raw line in a fold"""
    lines = [str(x) for x in lines]
    blocks, cur, tail = [], None, ""
    for ln in lines:
        m = re.match(r"^## (.+?) in (\S+): (PICKED: .*|not picked: .*)$", ln)
        if m:
            cur = {"title": m.group(1), "lib": m.group(2), "verdict": m.group(3), "rules": [], "extra": []}
            blocks.append(cur)
            continue
        m = re.match(r"^LEAVING SOON TITLE: (\d+) title", ln)
        if m:
            tail = f"{plural(int(m.group(1)), 'title')} {'matches' if m.group(1) == '1' else 'match'}. Nothing was changed."
            continue
        if cur is None or not ln.strip():
            continue
        m = re.match(r"^\s+(ok  |STOP) (.+?): (.*)$", ln)
        if m:
            cur["rules"].append((m.group(1).strip() == "ok", m.group(2), m.group(3)))
        else:
            cur["extra"].append(ln.strip())
    out = []
    for b in blocks:
        v = b["verdict"]
        said = ("is in Leaving Soon's picks" if v.startswith("PICKED") else
                "not in Leaving Soon, because " + re.sub(r"^not picked:\s*", "", v))
        out.append(f"<h3>{_e(b['title'])}, {_e(b['lib'])}: {_e(said)}</h3>")
        if b["rules"]:
            out.append("<table><tr><th>Rule</th><th>Result</th></tr>" + "".join(
                f"<tr><td>{_e(c)}</td><td>{'passes' if ok else '<b>this is the rule that keeps it out</b>'}: "
                f"{_e(d)}</td></tr>" for ok, c, d in b["rules"]) + "</table>")
        if b["extra"]:
            out.append("<ul>" + "".join(f"<li>{_e(x)}</li>" for x in b["extra"]) + "</ul>")
    if tail:
        out.append(f"<p>{_e(tail)}</p>")
    elif not blocks:
        out.append("<p>The check printed no title. Its own output is below.</p>")
    out.append("<details><summary>The check's own output</summary><pre>" + _e("\n".join(lines)) + "</pre></details>")
    return "".join(out)


def ls_why_section(d):
    """Leaving Soon → "Why is it in, or not?": a GET form (a title and one Leaving Soon library) and, once asked,
    each matching title checked rule by rule (leaving-soon --title: reads only, writes nothing)"""
    libs = [str(x) for x in d.get("libraries") or []]
    if not libs:
        return ""
    w = d.get("why") if isinstance(d.get("why"), dict) else {}
    sel = w.get("lib") if w.get("lib") in libs else libs[0]
    opts = "".join(f"<option value='{_e(x)}'{' selected' if x == sel else ''}>{_e(x)}</option>" for x in libs)
    out = ["<section id=why><h2>Why is it in, or not?</h2><p class=mut>Checks one title against its library's "
           "rules, one by one: the first one that fails is why it isn't picked. Only reads. Nothing is changed.</p>"
           "<form method=get action='/leaving-soon#why' class=filters><label>Title <input name=why maxlength=120 "
           f"size=40 required placeholder='e.g. Heat (1995)' value='{_e(w.get('title') or '')}'></label> <label>Library <select name=lib>{opts}"
           "</select></label> <button>Check</button></form>"]
    if w.get("err"):
        out.append(f"<p class=bad>{_e(w['err'])}</p>")
    elif w.get("lines") is not None:
        out.append(ls_why_rows(w["lines"]))
    out.append("</section>")
    return "".join(out)


# ------------------------------------------------------------ Leaving Soon: delete after the grace period, Seerr clear
# The page lists the titles past their grace period (from leaving-soon.json); the
# owner ticks some and presses Delete ticked… -> a danger confirm built from `arrtool.py ls-delete --preview` (each
# title re-checked, its size and path, each arr's recycle bin) with the required tick boxes -> `ls-delete` (a
# subprocess: keys stay out of this process), which checks every title again right before its delete. Never a job,
# webhook or schedule; an agent never presses it.
LS_DELETE_POST = "/leaving-soon/delete"
# Restore and the naming fix from the page (docs/write-gates.md, "Restore and rename from the page")
RESTORE_POST = "/backups/restore"
NAMING_POST = "/naming/act"
RESTORE_UNDERSTOOD = "I read the dry run: this library's formats, profiles and settings go back to the backup's"

RESTORE_HEAD_RX = re.compile(r"^=====\s*([^:\s]{1,80}):\s*(\d+) custom-format change", re.M)
RESTORE_WARN_RX = re.compile(r"^\s*WARNING:\s*(.{1,600})$", re.M)
# arrtool restore's dry-run line (restore_titles_line): how many titles go back to the profile they had then
RESTORE_TITLES_RX = re.compile(r"^\s*(\d{1,7}) titles? go(?:es)? back to the profile", re.M)


def restore_titles(text):
    """the dry run's count of titles that go back to their old profile, or None when it doesn't say (an older arrtool,
    or the count couldn't be read)"""
    m = RESTORE_TITLES_RX.search(str(text or ""))
    return int(m.group(1)) if m else None


def restore_titles_words(n):
    return (f"{n} title goes back to the profile it had then" if n == 1 else
            f"{n} titles go back to the profile they had then")


# arrtool restore's dry-run lines of what it monitors again (RESTORE_AGAIN), and of what stays off because its file is
# gone (RESTORE_STAY): the count, as restore_again_words has it
_RESTORE_COUNT = r"((?:\d{1,7} titles?|seasons of \d{1,7} series|\d{1,7} titles? and seasons of \d{1,7} series))"
RESTORE_AGAIN_RX = re.compile(r"^  " + re.escape(arrtool.RESTORE_AGAIN) + _RESTORE_COUNT + " an Apply unmonitored", re.M)
RESTORE_STAY_RX = re.compile(r"^  " + re.escape(arrtool.RESTORE_STAY) + _RESTORE_COUNT + "$", re.M)


def restore_again(text, rx=RESTORE_AGAIN_RX, head=arrtool.RESTORE_AGAIN_HEAD):
    """what the dry run says is monitored again (or, with RESTORE_STAY's rx and head, what stays off) -> (its words or
    "", the names, None when they aren't all there)"""
    m = rx.search(str(text or ""))
    if not m:
        return "", []
    lines = str(text).splitlines()
    i = next((k for k, x in enumerate(lines) if x.strip() == head), None)
    if i is None or RESTORE_CUT in lines:
        return m.group(1), None
    out = []
    for x in lines[i + 1:]:
        if not x.startswith("    + "):
            break
        out.append(x[6:])
    return m.group(1), out


def restore_again_html(text):
    """the Restore… confirm's paragraph of the titles it monitors again: how many, what follows, their names in a fold.
    Then the same of those that stay off because their file is gone, their names in sight while they are few"""
    def which(names):
        return ("<p>The names are too many to show here: the printed command lists them.</p>" if names is None else
                f"<details{' open' if names is stay and len(names) <= 20 else ''}><summary>Which ones</summary><ul class=rvals>"
                + "".join(f"<li>{_e(x)}</li>" for x in names) + "</ul></details>")
    words, names = restore_again(text)
    off, stay = restore_again(text, RESTORE_STAY_RX, arrtool.RESTORE_STAY_HEAD)
    out = (f"<p class=warn><b>Monitored again:</b> {_e(words)} an Apply unmonitored (Leaving Soon). The app looks for "
           f"them again and may download. To undo that later: Unmonitor… on the title.</p>{which(names)}") if words else ""
    return out + ((f"<p><b>Stays unmonitored:</b> {_e(off)} an Apply unmonitored (Leaving Soon) without a file now. "
                   "Monitored, the app would download a new copy. If you want one: Monitor… on the title.</p>"
                   f"{which(stay)}") if off else "")


def restore_understood(text):
    """the Restore… confirm's tick sentence: RESTORE_UNDERSTOOD, the titles that change profile when the dry run
    counted some, and what is monitored again"""
    n, again = restore_titles(text), restore_again(text)[0]
    more = [restore_titles_words(n)] * bool(n) + [f"{again} {'is' if again == '1 title' else 'are'} monitored again"] * bool(again)
    return RESTORE_UNDERSTOOD + "".join(f", and {x}" for x in more)


def restore_values(text):
    """each value a Restore…'s dry run says goes back, now -> backup (arrtool's RESTORE_LIST_HEAD list): [] when all are
    as in the backup already, None when it doesn't say (cut short, or another version's words)"""
    lines = str(text or "").splitlines()
    if RESTORE_CUT in lines:
        return None
    if any(x.strip() == arrtool.RESTORE_SAME for x in lines):
        return []
    i = next((k for k, x in enumerate(lines) if x.strip() == arrtool.RESTORE_LIST_HEAD), None)
    if i is None:
        return None
    out = []
    for x in lines[i + 1:]:
        if not x.startswith("    - "):
            break
        out.append(x[6:])
    return out


def restore_dry_run_html(text, inst):
    """a Restore…'s dry run in words: how many custom formats change, each value that goes back (now -> backup), how
    many titles go back to their old profile, each WARNING line, and the dry run's own output, open (it is what the tick
    refers to; nothing is dropped)"""
    heads = RESTORE_HEAD_RX.findall(str(text or ""))
    n = next((int(c) for i, c in heads if i == inst), None)
    if n is None and heads:
        n = int(heads[0][1])
    t = restore_titles(text)
    said = (f"Restoring would change {plural(n, 'custom format')} in {_e(inst)}, and put its quality profiles, size "
            "limits, naming and media-management settings back to the backup's." if n is not None else
            f"Restoring would put {_e(inst)}'s custom formats, quality profiles, size limits, naming and "
            "media-management settings back to the backup's.")
    vals = restore_values(text)
    if vals is not None:
        said = (f"Restoring would put {plural(len(vals), 'value')} in {_e(inst)} back to the backup's:" if vals else
                f"{_e(inst)}'s custom formats, quality profiles, size limits, naming and media-management settings are "
                "as in the backup already.")
    listed = ("<ul class=rvals>" + "".join(f"<li>{_e(x.replace(' -> ', ' → '))}</li>" for x in vals) + "</ul>"
              if vals else "")
    kept = "".join(f"<li>{_e(x.strip()[:600])}</li>" for x in str(text or "").splitlines()
                   if x.startswith(("  left in place, made since the backup:", "  not restored: ")))
    titles = (f"<p><b>Titles:</b> {_e(restore_titles_words(t))} (each one is moved back to the quality profile the "
              "backup has it in).</p>" if t else
              "<p><b>Titles:</b> none change profile.</p>" if t == 0 else
              "<p><b>Titles:</b> each title also goes back to the quality profile the backup has it in.</p>")
    warns = "".join(f"<li>{_e(w.strip())}</li>" for w in RESTORE_WARN_RX.findall(str(text or ""))[:10])
    return ((f"<p>{said}</p>{listed}<p>Nothing has been restored yet.</p>" if listed else
             f"<p>{said} Nothing has been restored yet.</p>") + titles + restore_again_html(text)
            + (f"<p>Not touched:</p><ul>{kept}</ul>" if kept else "")
            + (f"<p class=warn>Warnings:</p><ul>{warns}</ul>" if warns else "")
            + "<details open><summary>What the restore would change (the box below says you read this)</summary>"
            + f"<pre>{_e(text)}</pre></details>")


def restore_refused_html(text, inst):
    """a Restore…'s dry run that failed: what it means, the reason in plain words, the raw output folded"""
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip()]
    why = plain_error(lines[-1]) if lines else ""
    return ("<section class=bad><h2>Nothing was restored</h2><p>The dry run didn't finish, so there is nothing to "
            f"confirm for {_e(inst)}."
            + (f" It said: {_e(why[:300])}" if why else "") + "</p>"
            "<p>Check that the library answers (<a href='/apps'>Apps</a>), then try again.</p>"
            + (f"<details><summary>The dry run's own output</summary><pre>{_e(text)}</pre></details>" if text else "")
            + "<p><a href='/backups'>Back to Undo an apply</a></p></section>")

BATCH_UNDERSTOOD = ("I checked the pilot title in my media server, and I understand these renames have no undo "
                    "button")
RENAME_CHECKED = "rename-pilot-checked.json"   # {instance: pilot hash}: the owner ticked "I checked the pilot"
NAMING_ORDER_MAX = 300                         # titles offered as a pilot, for each library
NAMING_BATCHES = arrtool.RENAME_BATCHES        # titles per confirmed batch (the cap per confirm; arrtool too)
NAMING_STEP = {"plan": "rename-plan", "set-format": "rename-format", "pilot": "rename-pilot", "batch": "rename-batch"}
NAMING_DONE = {"plan": "rename-plan is queued: it only reads", "set-format": "Setting the naming format is queued",
               "pilot": "The pilot rename is queued", "batch": "The batch rename is queued",
               "join": "Saved. Preview again to see the renames of these libraries",
               "checked": "Pilot marked as checked: batches may run in that library"}
LS_DELETE_TIMEOUT = 900


def clean_ls_past_grace(v):
    """leaving-soon.json's past_grace rows as the page reads them: known fields only, plain values"""
    def num(x):
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    out = []
    for r in v if isinstance(v, list) else []:
        if not isinstance(r, dict) or not re.match(r"^(tmdb|tvdb):\d{1,10}\Z", str(r.get("key") or "")):
            continue
        ss = r.get("seasons")
        out.append({"key": str(r["key"]), "id": num(r.get("id")), "title": str(r.get("title") or "")[:200],
                    "year": num(r.get("year")), "status": "unmonitored" if r.get("status") == "unmonitored" else "in",
                    "entered": num(r.get("entered")), "deadline": num(r.get("deadline")),
                    "reason": no_names(r.get("reason") or "")[:300], "size": num(r.get("size")),
                    "path": str(r.get("path") or "")[:400],
                    "seasons": [s for s in ss if isinstance(s, int) and not isinstance(s, bool)]
                    if isinstance(ss, list) else None, "ok": r.get("ok") is True, "why": no_names(r.get("why") or "")[:200]})
    return out


def ls_seasons_words(ss):
    return "" if ss is None else (("season " if len(ss) == 1 else "seasons ") + ", ".join(str(s) for s in ss) if ss else "no season")


def render_ls_past_grace(d, libs=None, filt=None):
    """Leaving Soon's "Past the grace period": the titles whose grace ended. With leaving_soon.delete.enabled, a tick
    box on each title that still matches and Delete ticked… (a danger confirm); off, how to turn it on and no button.
    Clear in Seerr… on a title plan unmonitored, when a seerr block is set."""
    lr = d.get("last_run") or {}
    dl = d.get("delete") or {}
    on, seerr, auth = bool(dl.get("enabled")), bool(d.get("seerr")), d.get("auth", True)
    if not d.get("enabled"):
        # Leaving Soon itself is off: nothing can be deleted (the service refuses it too), so no Turn delete on…;
        # deleting left on from before keeps its Turn delete off…
        if not (on and auth):
            return ""
        return ("<section id=past-grace><h2>Past the grace period</h2><div class=lsoff>Deleting is <b>on</b>, but "
                "Leaving Soon is off, so no title is offered for deleting. "
                + post_form(CONFIG_POST, {"section": "ls_delete", "enabled": "off"}, "Turn delete off…", "small")
                + "</div></section>")
    cap = min(_int(dl.get("max_per_batch")) or 10, arrtool.LS_DELETE_HARD_MAX)
    rows = [(str(lb.get("instance") or ""), x) for lb in lr.get("libraries") or [] for x in lb.get("past_grace") or []]
    out = ["<section id=past-grace><h2>Past the grace period</h2>"]
    if on:
        out.append(help_list(
            [Html(f"Tick up to <b>{cap}</b> and press <b>Delete ticked…</b>. A red confirm page shows each title's "
                  "size and path and whether each app's Recycle Bin is set, and asks you to tick that the files are "
                  "deleted."),
             "Every title is checked again right before it is deleted: still past its grace period, not played since, "
             "not marked Keep this copy or held out, not yours.",
             "Nothing here runs on a schedule. There is no undo except Radarr/Sonarr's Recycle Bin."],
            lead="Titles whose grace period ended and that still match the rules."))
    elif not rows and not (filt and filt.get("past_any", True)):
        # nothing waits: one quiet line, the switch as a plain small button (never the page's loudest control)
        # A10: the sentence, then the button on its own row (never stranded words after it)
        out.append("<div class=lsoff><p>No title is past its grace period. Deleting is <b>off</b>.</p>"
                   + ("<div class=btnrow>" + post_form(CONFIG_POST, {"section": "ls_delete", "enabled": "on"},
                                                       "Turn delete on…", "small") + "</div>" if auth else "")
                   + "</div></section>")
        return "".join(out)
    else:
        out.append("<p>Deleting is <b>off</b>: this list is for reading, "
                   "and after the grace period titles are only unmonitored through a plan. To delete titles from "
                   "here, turn it on in the config (Settings saves it, with a backup of the old file)"
                   + (".</p><div class=btnrow>" + post_form(CONFIG_POST, {"section": "ls_delete", "enabled": "on"},
                                               "Turn delete on…", WRITER_ON_BTN) + "</div>" if auth else
                      ", after setting a page password.</p>"))
    if not rows:
        out.append((nothing_matches(filt["q"], page_url("/leaving-soon") + "#past-grace")
                    if filt and filt.get("past_any", True) else
                    "<p class=mut>No title is past its grace period right now.</p>") + "</section>")
        return "".join(out)
    tick_any = False
    trs = []
    for n, x in rows:
        tick = ""
        if on and x["ok"] and auth:
            # data-bytes: the page script's live "N selected · X GB" (1.1.0 PR 5); the confirm page says the real total
            size_ = x.get("size")
            nb_ = (f" data-bytes={int(size_)}" if isinstance(size_, (int, float)) and not isinstance(size_, bool)
                   and size_ >= 0 else "")
            tick = (f"<input type=checkbox form=lsdel name=sel value='{_e(n)}:{_e(x['key'])}' class=bsel{nb_} "
                    f"aria-label='Select {_e(x['title'])} for deleting'>")
            tick_any = True
        btn = ""
        if seerr and x["status"] == "unmonitored" and auth and not x.get("seasons"):
            btn = post_form(LS_DELETE_POST, {"op": "seerr", "sel": f"{n}:{x['key']}"}, "Clear in Seerr…", "small")
        state = "unmonitored by plan" if x["status"] == "unmonitored" else "in the collection"
        why = "" if x["ok"] else f"<span class=mut>not offered: {_e(x['why'])}</span>"
        trs.append(f"<tr><td>{tick}{title_link(x['title'], n, x.get('id'), libs)}"
                   f"{' (' + _e(x['year']) + ')' if x.get('year') else ''} <span class=mut>{_e(n)}</span></td>"
                   f"<td>{_e(ls_seasons_words(x.get('seasons')) or 'whole title')}</td><td>{_gb(x.get('size'))}</td>"
                   # the full path (a delete list), with break chances so a phone wraps it
                   f"<td><div class=path>{wbr_path(x.get('path'))}</div></td><td>{_e(state)}, grace ended {_date(x.get('deadline'))}"
                   f"</td><td>{_e(x['reason']) if x['ok'] else why}</td><td class=act>{btn}</td></tr>")
    # a long list folds; a folded row's tick box still belongs to form=lsdel, so it posts with the rest
    out.append(fold_rows("ls-past-grace", "<tr><th>title</th><th>what</th><th>size</th><th>path</th><th>state</th>"
                         "<th>why</th><th class=act><span class=sr>Actions</span></th></tr>", trs))
    if on and tick_any:
        out.append(f"<form id=lsdel class='bulk inline' method=post action='{LS_DELETE_POST}'><input type=hidden "
                   f"name=op value=delete><span class=tkn></span><button class=danger data-cap={int(cap)}>Delete ticked…</button> <span class=mut>up to {cap} per "
                   "confirm. A confirm page comes first.</span></form>")
    if on and auth:
        out.append("<div class=mut>" + post_form(CONFIG_POST, {"section": "ls_delete", "enabled": "off"},
                                                 "Turn delete off…", "small") + "</div>")
    out.append("</section>")
    return "".join(out)


def ls_playing_warning(rows):
    """Leaving Soon's delete confirm: a warning naming the ticked titles Plex, Jellyfin or Emby play right now"""
    try:
        np = NOW_PLAYING_FN(wait=True)
    except Exception:
        np = None
    hits = []
    for r in rows or []:
        if isinstance(r, dict):
            h = playing_now(np, r.get("title"), r.get("year"))
            if h:
                hits.append((str(r.get("title") or "?"), sorted({str(s.get("server") or "Plex") for s in h})))
    if not hits:
        return ""
    # 1.0.10 (17): one title a line
    return ("<div class='banner bad' role=alert><b>Playing right now</b>:<ul class=alist>" +
            "".join(f"<li>{_e(t)} on {_e(' and '.join(w))}</li>" for t, w in hits[:10]) +
            "</ul>Deleting the files stops their playback.</div>")


def ls_no_recycle_tick(names):
    """the second tick box's words on Delete ticked… when a library has no Recycle Bin (arrtool checks the field, not
    these words; its own LS_NO_RECYCLE stays the command line's)"""
    names = [str(n) for n in names]
    one = len(names) == 1
    return (f"I understand {' and '.join(names) if len(names) < 3 else ', '.join(names[:-1]) + ' and ' + names[-1]} "
            f"{'has' if one else 'have'} no Recycle Bin: {'its' if one else 'their'} files are gone for good")


def ls_added_again_note(rows, excluded):
    """the delete confirm's words on what may bring a title back while import exclusions are off: a monitored Radarr
    collection, by name, and import lists"""
    rows = [r for r in rows if isinstance(r, dict) and not r.get("seasons")]
    if excluded or not rows:
        return ""
    cols = [r for r in rows if r.get("collection")]
    out = "".join(f"<li>{_e(r.get('title'))}: in the monitored collection <b>{_e(r['collection'])}</b></li>" for r in cols)
    unread = any("collection" in r and r["collection"] is None for r in rows)
    return ((f"<p class=warn>Radarr can add {plural(len(cols), 'movie')} below again and download "
             f"{'it' if len(cols) == 1 else 'them'}:</p><ul>{out}</ul>" if cols else "")
            + ("<p class=warn>Radarr's collections couldn't be read: a movie in a monitored one can be added again.</p>"
               if unread else "")
            + f"<p>An import list can also add a title again. To stop {'both' if cols or unread else 'that'}, turn on "
              "import exclusions for Leaving Soon first. That is a setting in the config file, not on a page.</p>"
              "<details><summary>Config file and command line</summary><p class=mut>In instances.json: "
              "<code>leaving_soon.delete.add_import_exclusion</code> set to <code>true</code>.</p></details>")


def ls_delete_what(rows):
    """(what the delete takes, how many, its kinds): ("1 title and 2 seasons", 3, "titles and seasons"). A title kept by
    season counts as the seasons listed for it, since the series stays"""
    seasons = sum(len(r["seasons"]) for r in rows if r.get("seasons"))
    titles = sum(1 for r in rows if not r.get("seasons"))
    kinds = [(n, w) for n, w in ((titles, "title"), (seasons, "season")) if n] or [(0, "title")]
    return (" and ".join(plural(n, w) for n, w in kinds), titles + seasons,
            " and ".join(w if titles + seasons == 1 else w + "s" for _n, w in kinds))


def render_ls_delete_confirm(op, p, sels, seerr_on):
    """the danger confirm for Delete ticked… (op delete) or the confirm for Clear in Seerr… (op seerr), from
    ls-delete --preview, through render_confirm (the extra tick boxes ride in its inputs). The tick boxes are checked
    again by the server and by arrtool."""
    if op != "seerr":
        # the press sends only what this page lists for deletion, never a title it shows as not deleted: its reason can be
        # gone by then (a collection that couldn't be read just now), and nobody confirmed that one
        sels = [f"{r['instance']}:{r['key']}" for r in p.get("rows") or [] if r.get("instance") and r.get("key")]
    inputs = "".join(f"<input type=hidden name=sel value='{_e(s)}'>" for s in sels)
    sizes = lambda r: {str(k): str(v)[5:] for k, v in (r.get("season_sizes") or {}).items()}         # noqa: E731  (JSON's keys are text)
    if op != "seerr":           # and of a title kept by season only the seasons listed here, each with its size, of a whole one its size
        inputs += "".join(f"<input type=hidden name=seasons value='{_e(r['instance'])}:{_e(r['key'])}="
                          + (",".join(f"{_int(s)}:{sizes(r).get(str(s)) or 'unknown'}" for s in r["seasons"]) if r.get("seasons") else arrtool.ls_size_shown(r.get("size")))
                          + "'>" for r in p.get("rows") or [] if r.get("instance") and r.get("key"))
    if op == "seerr":
        head = f"Clear {_e(p.get('title'))} in Seerr?"
        nm = _int(p.get("media"))
        body = (f"<h2>{head}</h2><div class='banner bad' role=alert><b>There is no undo.</b> Seerr can't bring the "
                "requests back.</div>")
        held = [str(x) for x in p.get("held") or []]
        does = (f"Seerr deletes its <b>{plural(p.get('requests'), '4K request' if p.get('uhd') else 'request')}</b> "
                f"for this title. Its other requests and its entry stay: {_e(' and '.join(held))} may still have the "
                "title." if held else
                f"Seerr deletes its <b>{plural(p.get('requests'), 'request')}</b> for this title, then its "
                f"<b>{nm}</b> media entr{'y' if nm == 1 else 'ies'} (Seerr's own Clear Data), so the title can be "
                "requested again.")
        keeps = "Radarr, Sonarr and the files: nothing changes in them."
        undo = "none: the requests are gone from Seerr for good."
        detail = ""
        ticks = (f"<label class=tick><input type=checkbox name=understood value=1 required> "
                 f"{_e(arrtool.LS_SEERR_UNDERSTOOD)}</label> ")
        label = "Clear in Seerr"
    else:
        rows, refused, rec = p.get("rows") or [], p.get("refused") or [], p.get("recycle") or {}
        no_bin = sorted(str(n) for n, v in rec.items() if not v)
        what, n, kinds = ls_delete_what(rows)
        one = n == 1
        head = f"Delete {what}{', with' if ' and ' in what else ' and'} {'its' if one else 'their'} files?"
        trs = "".join(f"<tr><td>{_e(r.get('title'))}{' (' + _e(r.get('year')) + ')' if r.get('year') else ''} "
                      f"<span class=mut>{_e(r.get('instance'))}</span></td><td>"
                      f"{_e(ls_seasons_words(r.get('seasons')) or 'whole title')}</td><td>{_gb(r.get('size'))}</td>"
                      f"<td><code>{_e(r.get('path'))}</code></td></tr>" for r in rows if isinstance(r, dict))
        bins = "".join(f"<li><b>{_e(n)}</b>: " + (f"Recycle Bin <code>{_e(v)}</code> (the files go there)" if v else
                                                 "<b class=bad>no Recycle Bin: the files are gone for good</b>")
                       + "</li>" for n, v in sorted(rec.items()))
        cap = _int(p.get("cap"))
        body = (f"<h2>{head}</h2>" + ls_playing_warning(rows) +
                (f"<div class='banner warn' role=alert>{_e(ls_uncounted_words(p['uncounted']))}</div>" if p.get("uncounted") else "") +
                (f"<div class='banner warn' role=alert>{_e(' '.join(_strs(p['keeps_nothing'])))} A title you meant to keep that way "
                 "can be in this list.</div>" if p.get("keeps_nothing") else "") +
                f"<div class='banner bad' role=alert><b>{'This' if one else 'These'} {kinds}"
                f"{', with' if ' and ' in what else ' and'} {'its' if one else 'their'} files{',' if ' and ' in what else ''} "
                "are deleted.</b>"
                + (f" {_e(' and '.join(no_bin))} {'has' if len(no_bin) == 1 else 'have'} no Recycle Bin: "
                   "those files are gone for good." if no_bin else "") + "</div>"
                f"<table><tr><th>title</th><th>what</th><th>size</th><th>path</th></tr>{trs}</table>"
                f"<p>Total: <b>{_gb(p.get('total'))}</b></p>"
                + ls_added_again_note(rows, p.get("import_exclusion"))
                + (f"<p>{_e(arrtool.space_freed_words(p['freed'], any(rec.values())))}</p>"
                   if isinstance(p.get("freed"), dict) else "")
                + f"<ul>{bins}</ul>"
                + ("<p>Not deleted (they no longer qualify):</p><ul>" + "".join(
                    f"<li>{_e(x.get('title'))}: {_e(x.get('why'))}</li>" for x in refused if isinstance(x, dict))
                   + "</ul>" if refused else ""))
        does = ("Radarr or Sonarr removes each title below and its files. For a series kept by season, only those "
                "seasons' episodes go and those seasons stop being downloaded. The rest of the series stays."
                + (" Each title is also added to its library's import exclusions, so a list doesn't add it back."
                   if p.get("import_exclusion") else ""))
        keeps = ("every title you didn't tick. Each title is checked again right before its delete: one that no "
                 "longer qualifies is skipped and kept." + (f" At most {plural(cap, 'title')} a press. Press again "
                                                            "for the rest." if cap > 0 else ""))
        undo = ("none from this page. Where a library has a Recycle Bin (listed below) the files can be moved back "
                "from it by hand. Where it has none they are gone for good.")
        detail = ("<p class=mut>Radarr's and Sonarr's own delete, with <code>deleteFiles=true</code>. A season is "
                  "deleted episode file by episode file, then unmonitored."
                  + (" Import exclusions: <code>leaving_soon.delete.add_import_exclusion</code>."
                     if p.get("import_exclusion") else "")
                  + (" The cap per press: <code>leaving_soon.delete.max_per_batch</code>." if cap > 0 else "")
                  + "</p>")
        ticks = f"<label class=tick><input type=checkbox name=understood value=1 required> {_e(arrtool.LS_UNDERSTOOD)}</label> "
        if no_bin:
            ticks += (f"<label class=tick><input type=checkbox name=no_recycle value=1 required> "
                      f"{_e(ls_no_recycle_tick(no_bin))}</label> ")
        if seerr_on:
            both = any(r.get("elsewhere") for r in rows if isinstance(r, dict))
            ticks += ("<label class=tick><input type=checkbox name=seerr value=1> also clear its request in "
                      "Seerr" + (" (a title another library still has keeps that library's request)" if both else "")
                      + "</label> ")
        label = f"Delete {what}"
    return render_confirm("Confirm", body, LS_DELETE_POST, {"op": op}, label, "/leaving-soon#past-grace", danger=True, deletes=op != "seerr",
                          inputs=inputs + ticks, does=does, keeps=keeps, undo=undo, detail=detail or None)


def ls_delete_mutation(f, cfg):
    """Settings' save for leaving_soon.delete.enabled (the "Turn delete on/off…" buttons on Leaving Soon): only that
    one value; the confirm page, backup and model check are the usual config save's"""
    want = f.get("enabled")
    if want not in ("on", "off"):
        raise ValueError("enabled: on or off")
    if not isinstance((cfg or {}).get("leaving_soon"), dict):
        raise ValueError("there is no leaving_soon block in the config")
    if want == "on" and ls_needs_server(cfg):
        raise ValueError(ls_needs_server(cfg))

    def mutate(c):
        d = c["leaving_soon"].get("delete")
        d = dict(d) if isinstance(d, dict) else {}
        d["enabled"] = want == "on"
        c["leaving_soon"]["delete"] = d
    return mutate, ("Leaving Soon: delete titles past the grace period ON (only by its button and danger confirm)"
                    if want == "on" else "Leaving Soon: delete OFF")


# 8b (2026-12-21): Leaving Soon's Turn delete on…: the red confirm's tick box, checked by the service
LS_DELETE_UNDERSTOOD = ("I understand Delete ticked… deletes titles' files through Radarr and Sonarr, and where an app "
                        "has no Recycle Bin they are gone for good")
QUARANTINE_UNDERSTOOD = "I understand the Quarantine buttons move library files out of Radarr and Sonarr's folders"


def quarantine_on_mutation(f, cfg):
    """Settings → Rules → Quarantine rules: Turn quarantine on… / Turn off. Only quarantine.enabled; the confirm, backup
    and model check are the usual config save's. Never cleanup_enabled (Empty expired… is a switch of its own)"""
    want = f.get("enabled")
    if want not in ("on", "off"):
        raise ValueError("enabled: on or off")

    def mutate(c):
        q = c.get("quarantine") if isinstance(c.get("quarantine"), dict) else {}
        q["enabled"] = want == "on"
        c["quarantine"] = q
    return mutate, ("Quarantine: the Quarantine… buttons ON (each move behind its own confirm)" if want == "on"
                    else "Quarantine: OFF")


def quarantine_confirm_text(want, conf):
    """Turn quarantine on…'s danger confirm (and Turn off's plain one): what becomes possible, where files go, undo"""
    if want != "on":
        return ("<h2>Turn quarantine off?</h2>" + confirm_lines(
            does="The Quarantine… buttons go away, and so does Move back… (it works only while quarantine is on).",
            keeps="Files already in a quarantine folder stay there, and Storage → Quarantine still lists them. Turn "
                  f"quarantine on again within {QUARANTINE_UNDO_DAYS} days of a move and its Move back… is there "
                  "again.",
            undo="Turn quarantine on again here at any time.",
            detail="Saved in Optimizearr's own settings. The old file is kept under Settings → General → Config "
                   "backups (<code>state/config-backups</code>)."))
    roots = conf.get("roots") or []
    where = ("<ul>" + "".join(f"<li><code>{_e(r)}/.optimizearr-quarantine/</code></li>" for r in roots) + "</ul>"
             if roots else "<p><b>No media folder is set</b>: the buttons will refuse every file until one is. Fill "
                           "in <a href='/settings?tab=general#folders'>Settings → General → Folders</a> first.</p>")
    return ("<h2>Turn quarantine on?</h2><p>Quarantine is " + _e(QUARANTINE_WHAT) + ". Untracked and orphaned "
            "library files on To fix and Storage get a "
            f"<b>Quarantine…</b> button. Nothing moves by turning this on.</p><p>{_e(QUARANTINE_CATCHES)}</p>"
            + confirm_lines(
                does="Each Quarantine… press moves files into a dated folder on the same disk. A confirm page lists "
                     f"every file first, at most {_int(conf.get('max_per_confirm'))} files a press, and it never "
                     "runs on a schedule.",
                keeps="Files are moved, never copied or deleted. Anything under usenet/complete or usenet/incomplete, "
                      "any file an app or a torrent still uses, and anything outside the media folders is refused. "
                      + _e(quarantine_expire_words(conf.get("expire_days") or 30, conf.get("cleanup_enabled"))),
                undo=quarantine_undo_link() + " puts a move's files back (the same button is beside each dated "
                     "folder on Storage → Quarantine), and you can turn quarantine off here at any time.",
                detail="The old settings are kept under Settings → General → Config backups "
                       "(<code>state/config-backups</code>).") + "<p>Where files go:</p>" + where)


# G1 S11: every button that turns a writer on ("Turn X on…", "Turn writers back on…") has this one style: amber, "it
# changes things and asks first"; the confirm page it opens carries the danger color. Turning one off is plain
WRITER_ON_BTN = "small amber"


def render_quarantine_switch(v, auth):
    """Settings → Rules → Quarantine rules: the quarantine switch, its state and the one button (on is a danger confirm);
    1.3.0 (F17-8): with its limits, not on General"""
    q = v.get("quarantine") or {}
    on = q.get("enabled") is True
    btn = ("" if not auth else post_form(CONFIG_POST, {"section": "quarantine_on", "enabled": "off" if on else "on"},
                                         "Turn off…" if on else "Turn quarantine on…", "small" if on else WRITER_ON_BTN))
    # quarantine needs a media folder: Folders (storage.path_map), quarantine.roots or a torrent client's folders
    no_roots = "roots" in q and not q.get("roots")
    first = ("<p class=warn><b>Fill in Folders first:</b> quarantine needs to know where your media folders are. "
             "<a href='/settings?tab=general#folders'>Settings → General → Folders</a></p>" if no_roots and not on
             else "")
    return ("<div class=wswitch id=quarantine><p>Quarantine is " + _e(QUARANTINE_WHAT) + ".</p>"
            "<p>Quarantine is <b>" + ("on" if on else "off") + "</b>: "
            + ("untracked and orphaned library files can be moved into a dated quarantine folder, one confirm at a "
               "time. " if on else "the Quarantine… buttons on To fix and Storage are hidden. ")
            + "<a href='/storage?view=quarantine'>Storage → Quarantine</a> lists what is in it.</p>"
            + first + (f"<div>{btn}</div>" if btn else "") + "</div>")


MOVER_PREVIEW_TIMEOUT = 90
# 1.0.7: Settings → Rules → Torrent jobs: mover pause's settings (section mover_pause) and the three torrent jobs'
# switches (PAGE_SWITCHES)
TORRENT_JOBS_CARD = "torrent_jobs"
TORRENT_JOB_SWITCHES = ("qbit_writes.mover_pause.enabled", "qbit_writes.space_pause.enabled",
                        "qbit_writes.category_moves.enabled")
# switch -> (its Schedule job, on words, off words)
TORRENT_JOB_SWITCH_WORDS = {
    "qbit_writes.mover_pause.enabled": (
        "mover-pause", "on: before each mover run it stops the seeding torrents whose files are on the cache, and "
        "starts them again once the mover is done (its job runs on Settings → Schedule).",
        "off: it stops no torrent (a dry run shows what it would)."),
    "qbit_writes.space_pause.enabled": (
        "space-pause", "on: while free space is below its floor it stops downloading torrents, and starts them again "
        "once there is room (its job runs on Settings → Schedule).",
        "off: it stops no torrent."),
    "qbit_writes.category_moves.enabled": (
        "qbit-category", "on: finished torrents move to the category its rules name (its job runs on Settings → "
        "Schedule, and changes things only with its own tick).",
        "off: no torrent's category is changed."),
}


