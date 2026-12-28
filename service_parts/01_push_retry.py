# ================================================================= Pushes that couldn't be delivered (1.2.7)
# A push a target didn't take because it gave no answer, was rate-limiting or had an error of its own is tried again, to
# that target alone, for up to 24 hours. What waits is in service.json ("push_wait"): the target's id (a hash, target_id),
# the text and the times, never an address or a key. A refusal (another 4xx) is a wrong setting: never sent again.
PUSH_AGAIN = (1, 5, 15, 60)              # minutes between the tries of one push; the last one repeats
PUSH_AGAIN_FOR = datetime.timedelta(hours=24)
LEGACY_TARGET = {"type": "ntfy", "details": True}     # notify.ntfy_url as a target (its id: LEGACY_TARGET_ID)
PUSH_FAILS_TOLD = 3                      # so many failed messages in a row make a row on To fix
PUSH_UNSURE_MAX = 2                      # sends of one push whose answer never came: the target may have it by now
PUSH_WAIT_MAX = 50                       # waiting pushes a target: the oldest that isn't a high alert goes first


def delivery_ok(result):
    """did the target take the push? by delivery_result's words; None: a stand-in's send, which says nothing"""
    m = _DELIVERY_HTTP_RX.match(str(result or ""))
    return result is None or result == "sent" or bool(m and int(m.group(1)) < 300)


def delivery_again(result):
    """may the same push go through later? No answer, 429 and 5xx: yes. Another 4xx, a login page or a URL that can't be
    used: a setting is wrong, and sending it again changes nothing"""
    m, e = _DELIVERY_HTTP_RX.match(str(result or "")), _DELIVERY_ERR_RX.match(str(result or ""))
    return bool(m and (int(m.group(1)) == 429 or int(m.group(1)) >= 500) or e and e.group(1) in DELIVERY_UNREACHED)


def delivery_unsure(result):
    """was the connection made and the answer lost or late? The target may have taken the push all the same, so it is sent
    once more at most (PUSH_UNSURE_MAX). An address that wasn't reached is a URLError: nothing was sent there"""
    e = _DELIVERY_ERR_RX.match(str(result or ""))
    return bool(e and e.group(1) in DELIVERY_UNSURE)


def push_id(t):
    """a target's id in the delivery log and the waiting pushes"""
    return LEGACY_TARGET_ID if t == LEGACY_TARGET else target_id(t)


def target_health(rows):
    """{target id: {"ok": when it last took a message or "", "last": when the newest failed or "", "failed": the messages
    that failed since (one that was tried again counts once), "result": the newest one's words, "bad": is it worth a row on
    To fix}} from the delivery log, newest first. bad: the last PUSH_FAILS_TOLD messages failed, or it took none for a day
    before the newest one failed"""
    out = {}
    for r in rows:
        if not r.get("id") or not parse_iso(r.get("at")):
            continue                     # a muted alert, or a row from before 1.2.7
        h = out.setdefault(r["id"], {"ok": "", "last": "", "failed": 0, "result": r.get("result") or ""})
        if h["ok"]:
            continue
        if delivery_ok(r.get("result")):
            h["ok"] = r["at"]
        else:
            h["failed"], h["last"], h["first"] = h["failed"] + (not r.get("again")), h["last"] or r["at"], r["at"]
    for h in out.values():
        first = h.pop("first", None)
        h["failed"] = max(h["failed"], int(bool(first)))         # its first try can be older than the last one that arrived
        h["bad"] = h["failed"] >= PUSH_FAILS_TOLD or bool(
            first and parse_iso(h["last"]) - parse_iso(h["ok"] or first) >= datetime.timedelta(days=1))
    return out


def late_line(at, held=False):
    """the first line of a push that arrives later than it was meant to"""
    when = f"{at:%b} {at.day}, {at:%H:%M}"
    return f"From {when}, held back by quiet hours." if held else f"Sent late: this is from {when}."


def push_wait_load(rows, now):
    """service.json's waiting pushes; a row a hand edit or another version left in another shape is dropped, and so is one
    from more than the 24 hours ahead of now: the clock went back while the service was off, and its text would stay here
    until that time came again"""
    out, last = [], now + PUSH_AGAIN_FOR
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("id", "key", "level", "title", "msg")) and \
                r["level"] in ("high", "low", "resolved") and parse_iso(r.get("at")) and parse_iso(r.get("next")) and \
                (r.get("until") is None or parse_iso(r["until"])) and max(parse_iso(r["at"]), parse_iso(r["next"])) <= last:
            out.append({"id": r["id"], "key": r["key"], "level": r["level"], "title": r["title"], "msg": r["msg"],
                        "at": r["at"], "next": r["next"], "until": r.get("until"), "tries": max(0, _int(r.get("tries"))),
                        "unsure": max(0, _int(r.get("unsure"))), "held": r.get("held") is True})
    return out


def problem_parts(key, p):
    """every name the pushes of an open problem may have gone out under (alert's part)"""
    return {key, (p or {}).get("part") or key} | ({DISK_LOW_ALERT} if key == DISK_ALERT else set())


class PushRetry:
    """Service's own methods for them. push_wait and the counters are read and written under self.lock; a send never is"""

    def _push_init(self, st):
        saved = st.get("push_wait")
        self.push_wait = push_wait_load(saved, self.clock())
        self._push_dropped = isinstance(saved, list) and len(self.push_wait) < len(saved)      # off the disk at the next tick
        self._push_busy = []             # (target id, key) of each push on its way now
        self._push_fixed = {}            # key -> how often its problem was fixed since the start

    def _push_start(self, tid, key):
        with self.lock:
            self._push_busy.append((tid, key))
            return self._push_fixed.get(key, 0)

    def _push_done(self, tid, key, level, title, msg, result, fixed):
        """what became of one push: a problem's sent_to names only the targets that took it, and one that may still go
        through waits. fixed: _push_start's answer (the problem was fixed while this was on its way: it waits no more).
        One that may have arrived counts as taken for the "fixed" message, and is sent once more"""
        now, unsure = self.clock(), delivery_unsure(result)
        with self.lock:
            self._push_busy.remove((tid, key))
            ok = delivery_ok(result)
            if (ok or unsure) and level == "high":
                self._push_took(tid, key)
            again = not ok and delivery_again(result)
            if level == "high" and (ok or again):       # a reminder, or newer words: never both
                self.push_wait = [w for w in self.push_wait if (w["id"], w["key"]) != (tid, key)]
            # over since, or open again since: neither its alert nor its "fixed" waits any more
            over = level == "high" and self._push_fixed.get(key, 0) != fixed or level == "resolved" and \
                any(key in problem_parts(k, p) for k, p in self.problems.items())
            if again and over and level == "resolved":  # it never heard that it ended: it hears when this one does
                self._push_took(tid, key)
            if again and not over:
                self._push_add(tid, key, level, title, msg, now, tries=1, unsure=int(unsure))
            opened = ok and self._push_open(tid, now)
            if level == "high" or again or opened:
                self.save()

    def _push_open(self, tid, now):
        """1.2.10 (130): this target takes messages again, so what waits for it goes at the next tick, not at its own time up
        to an hour away. Sends nothing itself (quiet hours and the rest are the tick's). Not one that may have arrived.
        -> whether a time changed. Under self.lock"""
        moved = [w for w in self.push_wait if w["id"] == tid and w["tries"] and not w["unsure"] and parse_iso(w["next"]) > now]
        for w in moved:
            w["next"] = iso(now)
        return bool(moved)

    def _push_took(self, tid, key):
        for k, p in self.problems.items():
            if key in problem_parts(k, p) and isinstance(p.get("sent_to"), list) and tid not in p["sent_to"]:
                p["sent_to"] = sorted([*p["sent_to"], tid])
        waits = (getattr(self, "_resolved_to", None) or {}).get(key)      # fixed since: its "fixed" goes out next
        if waits is not None and tid not in waits:
            waits.append(tid)

    def _push_add(self, tid, key, level, title, msg, now, tries=0, held=False, unsure=0):
        # a target others wait for already: all go together, so a dead target costs one send at a time. A high alert starts
        # the times between the tries again, for the others too; anything else joins them
        mates, soon = [x for x in self.push_wait if x["id"] == tid and x["tries"]] if tries else [], now + \
            datetime.timedelta(minutes=PUSH_AGAIN[0] if tries else 0)
        if level == "high":
            for x in mates:
                x["next"], x["tries"] = iso(soon), 1
        w = {"id": tid, "key": str(key or ""), "level": level, "title": SECRET_RX.sub("[redacted]", str(title))[:300],
             "msg": cut_message(SECRET_RX.sub("[redacted]", str(msg)), 4000, page=False), "at": iso(now), "tries": tries, "held": held,
             "unsure": unsure, "next": iso(max([parse_iso(x["next"]) for x in mates], default=soon)),
             "until": iso(now + PUSH_AGAIN_FOR) if tries else None}
        self.push_wait.append(w)
        mine = [x for x in self.push_wait if x["id"] == tid]
        if len(mine) > PUSH_WAIT_MAX:
            gone = next((x for x in mine if x["level"] != "high"), mine[0])
            self.push_wait = [x for x in self.push_wait if x is not gone]
            self.log("service").write(f"{now:%m-%d %H:%M} more than {PUSH_WAIT_MAX} messages wait for one notification "
                                      f"target: the oldest is dropped ({arrtool.redact(gone['key'])})\n")

    def _push_forget(self, keys, level=None):
        """nothing under these keys waits any more (its problem is fixed), or only its waiting pushes of one level"""
        self.push_wait = [w for w in self.push_wait if w["key"] not in keys or level and w["level"] != level]

    def _push_hold_fixed(self, title, msg, key, sent_to):
        """a "fixed" message of quiet hours is in the digest. A target that got the problem but takes no digest (high
        alerts only) gets it by itself when they end"""
        with self.lock:
            digest = {tid for tid, *_ in self._recipients("low", "digest")}
            for tid in sorted({tid for tid, *_ in self._recipients("resolved", key, sent_to)} - digest):
                self._push_add(tid, key, "resolved", title, msg, self.clock(), held=True)
            self.save()

    def _push_target(self, w):
        """(target, url) a waiting push still goes to by today's settings, or None: removed, or it takes no such alert now.
        url None: the target is there, and its address or key can't be read just now"""
        n = self.cfg.get("notify") or {}
        if w["id"] == LEGACY_TARGET_ID:
            return (LEGACY_TARGET, n["ntfy_url"]) if n.get("ntfy_url") else None
        for t in n.get("targets") or []:
            if not isinstance(t, dict) or target_id(t) != w["id"] or not target_takes(t, w["key"]):
                continue
            named = target_only(t) is not None or t.get("requester")       # they get their own lines whatever min_level says
            if w["level"] == "resolved" or named or LEVEL_RANK[w["level"]] >= LEVEL_RANK.get(t.get("min_level") or "low", 1):
                return t, target_url(t)
        return None

    def notify_health(self):
        """target_health of every target that has sent something, with how many messages wait for it ("waits")"""
        out = target_health(self.notify_log())
        with self.lock:
            waits = collections.Counter(w["id"] for w in self.push_wait if w["tries"])
        for tid, n in waits.items():
            out.setdefault(tid, {"ok": "", "last": "", "failed": 0, "result": "", "bad": False})["waits"] = n
        return out

    def notify_fix_rows(self, add):
        """To fix's rows for the targets that take no message (1.2.7): what it means in words, and Send test"""
        n = self.cfg.get("notify") if isinstance(self.cfg.get("notify"), dict) else {}
        ts = [(i, t) for i, t in enumerate(n.get("targets") or []) if isinstance(t, dict) and target_url(t)] \
            if isinstance(n.get("targets") or [], list) else []
        health, seen = self.notify_health(), set()
        for i, t in ts + ([(None, LEGACY_TARGET)] if n.get("ntfy_url") else []):
            tid, kind = push_id(t), str(t.get("type") or "ntfy").lower()
            h = health.get(tid) or {}
            if not h.get("bad") or tid in seen:
                continue
            seen.add(tid)
            said = delivery_words(h["result"], kind)
            waits = h.get("waits")
            it = add("notify", None, f"target:{tid}", f"{TARGET_KIND_WORDS.get(kind, 'The target')} takes no messages",
                     (f"Its last {h['failed']} messages didn't arrive. " if h["failed"] > 1 else
                      "Its last message didn't arrive. ") + (said or f"Its answer: {h['result']}.")
                     + (f" {plural(waits, 'message')} {'waits' if waits == 1 else 'wait'} and {'is' if waits == 1 else 'are'} "
                        "sent again for up to 24 hours." if waits else ""),
                     ("If it goes on, look at that service. " if delivery_again(h["result"]) else "Fix what it says. ")
                     + ("Then press Send test: once it arrives, this row goes away."
                                             if i is not None else "This row goes away with the next message that arrives."),
                     link="/settings?tab=notifications#notify-targets", go="Its settings")
            if i is not None:
                it["notify_test"] = i

    def _push_tick(self, now):
        """the waiting pushes whose time has come. In quiet hours only high alerts go, as ever. A target that fails gets
        one try a tick: its other waiting pushes move on with it"""
        with self.lock:
            if self._push_dropped:
                self._push_dropped = False
                self.save()
            if not self.push_wait:
                return
            old = [w for w in self.push_wait if w["until"] and now >= parse_iso(w["until"])]
            if old:
                self.push_wait = [w for w in self.push_wait if w not in old]
                for w in old:
                    self.log("service").write(f"{now:%m-%d %H:%M} not delivered in 24 hours, given up: "
                                              f"{arrtool.redact(w['key'])}\n")
                self.save()
            quiet = self.quiet(now)
            due = [w for w in self.push_wait if now >= parse_iso(w["next"]) and (w["level"] == "high" or not quiet)]
        failed = set()
        for w in sorted(due, key=lambda x: x["at"]):
            if w["id"] in failed:
                continue
            with self.lock:
                if not any(x is w for x in self.push_wait):      # fixed, or replaced by newer words, meanwhile
                    continue
                to, muted = self._push_target(w), self.muted(w["key"])
                if muted or not to:
                    self.push_wait = [x for x in self.push_wait if x is not w]
                    self.save()
                elif not to[1] and not w["until"]:               # it waits for its address, and no longer than the others
                    w["until"] = iso(now + PUSH_AGAIN_FOR)
                    self.save()
            if muted or not to or not to[1]:
                if muted:
                    self.note_delivery("-", w["key"], w["level"], "muted")
                continue
            self._push_start(w["id"], w["key"])
            res = self._post_target(to[0], to[1], w["title"], w["msg"], w["level"], w["key"],
                                    late=late_line(parse_iso(w["at"]), w["held"]), again=w["tries"] > 0)
            with self.lock:
                self._push_busy.remove((w["id"], w["key"]))
                unsure = delivery_unsure(res)
                w["unsure"] += unsure
                if (delivery_ok(res) or unsure) and w["level"] == "high":
                    self._push_took(w["id"], w["key"])
                if not delivery_again(res) or w["unsure"] >= PUSH_UNSURE_MAX:
                    self.push_wait = [x for x in self.push_wait if x is not w]
                    if unsure:
                        self.log("service").write(f"{now:%m-%d %H:%M} no answer in time, twice: it may have arrived, and isn't "
                                                  f"sent again: {arrtool.redact(w['key'])}\n")
                if delivery_again(res):
                    failed.add(w["id"])
                    for x in due:
                        if x["id"] == w["id"]:
                            x["tries"] += 1
                            x["until"] = x["until"] or iso(now + PUSH_AGAIN_FOR)
                    # every push that waits for this target gets the same time, or each would be a failed try of its own
                    mine = [x for x in self.push_wait if x["id"] == w["id"]]
                    n = max([w["tries"], *(x["tries"] for x in mine)])
                    for x in mine:
                        x["next"] = iso(now + datetime.timedelta(minutes=PUSH_AGAIN[min(n, len(PUSH_AGAIN)) - 1]))
                self.save()

    def _push_clock_back(self, now, back):
        """the clock went back: the waiting pushes' times go with it"""
        for w in self.push_wait:
            for k in ("at", "next", "until"):
                t = parse_iso(w[k])
                if t and (t > now or k == "until"):
                    w[k] = iso(t - back if k == "until" else max(now, t - back) if k == "next" else now)
