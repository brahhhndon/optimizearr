"""1.0.8 item 57: arr-settings compares the Reject Blocklisted Torrent Hashes switch (its name says "hash", its value
is a yes/no), and still never keeps a secret: a "hash" field with text, a key, a password, a token or a cookie stays
"(set)"."""
import copy, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also for `python3 -m unittest tests.NAME`
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402

SECRETS = ["zzPassHashValue0123456789", "zzApiKeyValue0123456789", "zzTokenValue0123456789",
           "zzCookieValue0123456789", "zzPasswordValue0123456789"]


class Arr:
    def __init__(self, reject=False, passhash=SECRETS[0]):
        self.reject, self.passhash = reject, passhash

    def get(self, path):
        if path == "/indexer":
            return [{"id": 7, "name": "Tracker (Prowlarr)", "enableRss": True, "implementation": "Torznab",
                     "protocol": "torrent",
                     "fields": [{"name": T.REJECT_BLOCKLISTED_FIELD, "value": self.reject},
                                {"name": "passHash", "value": self.passhash},
                                {"name": "apiKey", "value": SECRETS[1], "privacy": "apiKey"},
                                {"name": "authToken", "value": SECRETS[2]},
                                {"name": "cookie", "value": SECRETS[3]},
                                {"name": "password", "value": SECRETS[4], "type": "password"},
                                # a switch named for a secret word other than "hash" stays masked
                                {"name": "useApiKey", "value": True},
                                # a "hash" field flagged private stays masked whatever its value
                                {"name": "hashOnly", "value": True, "privacy": "apiKey"}]}]
        if path == "/config/host":
            return {"port": 7878}
        return []


class HashSwitch(unittest.TestCase):
    def snap(self, **kw):
        return T.arr_settings_snapshot(Arr(**kw), "5.1")

    def test_switch_is_kept_and_secrets_are_not(self):
        s = self.snap()
        f = s["sections"]["indexers"]["7"]["fields"]
        self.assertIs(f[T.REJECT_BLOCKLISTED_FIELD], False)
        self.assertEqual(f["passHash"], "(set)")
        self.assertEqual(f["apiKey"], "(set)")
        self.assertEqual(f["authToken"], "(set)")
        self.assertEqual(f["cookie"], "(set)")
        self.assertEqual(f["password"], "(set)")
        self.assertEqual(f["useApiKey"], "(set)")
        self.assertEqual(f["hashOnly"], "(set)")
        blob = json.dumps(s)
        for x in SECRETS:
            self.assertNotIn(x, blob)

    def test_hash_text_value_is_a_secret(self):
        self.assertEqual(T._settings_value("passHash", "abc123"), "(set)")
        self.assertEqual(T._settings_value("infoHash", ""), "(empty)")
        self.assertIs(T._settings_value(T.REJECT_BLOCKLISTED_FIELD, True), True)

    def test_change_to_the_switch_shows(self):
        ch = T.arr_settings_diff(self.snap(reject=False), self.snap(reject=True))
        self.assertEqual(len(ch), 1, ch)
        self.assertEqual(ch[0]["fields"], [["fields." + T.REJECT_BLOCKLISTED_FIELD, False, True]])
        words = T._settings_change_words(ch[0])
        for x in SECRETS:
            self.assertNotIn(x, words)

    def test_changed_secret_shows_no_value(self):
        # a new pass hash is not a field change the snapshot can see (both "(set)"): no value ever printed
        self.assertEqual(T.arr_settings_diff(self.snap(), self.snap(passhash="zzOtherHash987654321")), [])
        ch = T.arr_settings_diff(self.snap(), self.snap(passhash=""))
        self.assertEqual(ch[0]["fields"], [["fields.passHash", "(set)", "(empty)"]])

    def test_old_snapshot_is_no_change(self):
        # a snapshot from before 1.0.8 kept the switch as "(set)": its first real value is not reported
        old = self.snap(reject=True)
        old = copy.deepcopy(old)
        old["sections"]["indexers"]["7"]["fields"][T.REJECT_BLOCKLISTED_FIELD] = "(set)"
        self.assertEqual(T.arr_settings_diff(old, self.snap(reject=True)), [])
        self.assertEqual(T.arr_settings_diff(old, self.snap(reject=False)), [])


if __name__ == "__main__":
    unittest.main()
