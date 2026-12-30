"""CI: main skips the test shards only when the pull request's own run already passed on exactly the same git tree
(owner decision 2026-12-22). tools/ci_tree_proof.py answers that, and .github/workflows/image.yml acts on it: anything
missing, odd or failing runs every test, and the image is never published without the tests or that proof.
Offline: a made-up repository and a fake GitHub. Run: PYTHONPATH=tests python3 -m unittest test_ci_tree_proof"""
import contextlib
import datetime
import http.server
import io
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_tree_proof as P  # noqa: E402

REPO = "someone/project"
SHA, TREE, BASE, HEAD, OTHER = ("%x" % i * 40 for i in (1, 2, 3, 4, 5))
NOW = datetime.datetime(2026, 12, 22, 12, 0)


def run_(**kw):
    return dict({"id": 77, "path": P.WORKFLOW, "event": "pull_request", "status": "completed", "conclusion": "success",
                 "head_sha": HEAD, "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
                 "updated_at": "2026-12-22T11:00:00Z"}, **kw)


def job(name, conclusion="success", status="completed"):
    return {"name": name, "status": status, "conclusion": conclusion}


JOBS = [job("test (3.14, 0, 1)"), job("test-all"), job("image", "skipped"), job(P.MARK + TREE)]


class Proof(unittest.TestCase):
    ENV = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": SHA, "GITHUB_REPOSITORY": REPO,
           "GH_TOKEN": "t"}

    def ask(self, runs=None, jobs=None, env=None, parents=(BASE, HEAD), runs_answer=None, jobs_answer=None):
        runs, jobs = [run_()] if runs is None else runs, JOBS if jobs is None else jobs
        self.asked = []

        def get(path, env_):
            self.asked.append(path)
            if "/workflows/" in path:
                return {"total_count": len(runs), "workflow_runs": runs} if runs_answer is None else runs_answer
            return {"total_count": len(jobs), "jobs": jobs} if jobs_answer is None else jobs_answer
        return P.proof(dict(self.ENV, **(env or {})), SHA, TREE, list(parents), get, NOW)

    def refused(self, **kw):
        with self.assertRaises(Exception, msg=kw):
            self.ask(**kw)

    def test_the_same_tree_passed(self):
        self.assertEqual(self.ask(), 77)
        self.assertEqual(self.asked, [
            "/repos/someone/project/actions/workflows/image.yml/runs?event=pull_request&head_sha=" + HEAD + "&per_page=100",
            "/repos/someone/project/actions/runs/77/jobs?per_page=100"])

    def test_a_later_run_of_the_same_commit_counts_too(self):
        self.assertEqual(self.ask(runs=[run_(id=1, conclusion="failure"), run_(id=2)]), 2)

    def test_only_a_push_of_a_merge_to_main(self):
        for env in ({"GITHUB_EVENT_NAME": "workflow_dispatch"}, {"GITHUB_EVENT_NAME": "pull_request"},
                    {"GITHUB_REF": "refs/heads/x"}, {"GITHUB_SHA": OTHER}, {"GITHUB_REPOSITORY": ""},
                    {"GITHUB_REPOSITORY": "a/b/../c"}):
            self.refused(env=env)
            self.assertEqual(self.asked, [], env)             # not even asked
        for parents in ((), (HEAD,), (BASE, HEAD, OTHER)):    # the first commit, a squash or direct push, an octopus
            self.refused(parents=parents)

    def test_every_field_of_the_run_must_fit(self):
        for bad in ({"path": ".github/workflows/layout.yml"}, {"path": None}, {"event": "push"},
                    {"event": "workflow_dispatch"}, {"status": "in_progress", "conclusion": None},
                    {"conclusion": "failure"}, {"conclusion": "cancelled"}, {"conclusion": "skipped"},
                    {"head_sha": OTHER}, {"head_repository": {"full_name": "fork/project"}}, {"head_repository": None},
                    {"repository": {"full_name": "x/y"}}, {"updated_at": "2026-12-10T11:00:00Z"}, {"updated_at": None},
                    {"updated_at": "2026-12-23T11:00:00Z"}, {"id": "77/../78"}, {"id": None}):
            self.refused(runs=[run_(**bad)])
        self.refused(runs=[])

    def test_the_run_must_name_exactly_this_tree(self):
        rest = JOBS[:-1]
        for jobs in (rest,                                                    # a run from before the record existed
                     rest + [job(P.MARK + OTHER)],                            # main moved on: another merge was tested
                     rest + [job(P.MARK + TREE[:7])], rest + [job(P.MARK)],
                     rest + [job(P.MARK + TREE + "\n")],
                     rest + [job(P.MARK + TREE, "skipped")], rest + [job(P.MARK + TREE, "failure")],
                     rest + [job(P.MARK + TREE, None, "in_progress")],
                     rest + [job(P.MARK + TREE), job(P.MARK + OTHER)],
                     [j for j in JOBS if j["name"] != "test-all"],
                     [job("test-all", "failure"), job(P.MARK + TREE)]):
            self.refused(jobs=jobs)

    def test_an_odd_or_cut_answer_is_no_proof(self):
        for a in ({}, {"workflow_runs": None}, {"workflow_runs": [run_()]}, {"total_count": 2, "workflow_runs": [run_()]},
                  {"total_count": 1, "workflow_runs": ["x"]}):
            self.refused(runs_answer=a)
        for a in ({}, {"total_count": 120, "jobs": JOBS}, {"total_count": 1, "jobs": [None]}):
            self.refused(jobs_answer=a)


class Main(unittest.TestCase):
    """the script itself: a real merge commit, a fake GitHub on 127.0.0.1"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.repo, self.out = os.path.join(d.name, "r"), os.path.join(d.name, "out")
        os.mkdir(self.repo)

        def git(*a):
            return subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                                   "-c", "commit.gpgsign=false"] + list(a), check=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True).stdout.strip()
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "one")
        main = git("rev-parse", "HEAD")
        git("checkout", "-q", "-b", "work")
        with open(os.path.join(self.repo, "a"), "w") as fh:
            fh.write("a")
        git("add", "a")
        git("commit", "-q", "-m", "two\n\ntree " + OTHER)     # a message can't pass for the commit's own tree line
        self.head = git("rev-parse", "HEAD")
        git("checkout", "-q", main)
        git("merge", "-q", "--no-ff", "-m", "merge", "work")
        self.sha, self.tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
        self.status, self.auth = 200, []
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                me.auth.append(self.headers.get("Authorization"))
                now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                b = {"total_count": 1, "workflow_runs": [run_(head_sha=me.head, updated_at=now)]} \
                    if "/workflows/" in self.path else {"total_count": 2, "jobs": [job("test-all"), job(P.MARK + me.tree)]}
                self.send_response(me.status)
                self.end_headers()
                self.wfile.write(json.dumps(b).encode())
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.env = dict(Proof.ENV, GITHUB_SHA=self.sha, GITHUB_OUTPUT=self.out,
                        GITHUB_API_URL="http://127.0.0.1:%d" % srv.server_address[1])

    def go(self, **env):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(P.main(dict(self.env, **env), self.repo), 0)
        return _testenv.read(self.out).splitlines()

    def test_yes(self):
        self.assertEqual(self.go(), ["tree=" + self.tree, "tested=true", "run=77"])
        self.assertEqual(set(self.auth), {"Bearer t"})

    def test_github_refusing_or_not_answering_runs_the_tests(self):
        self.status = 403
        self.assertEqual(self.go(), ["tree=" + self.tree, "tested=false"])
        os.remove(self.out)
        self.assertEqual(self.go(GITHUB_API_URL="http://127.0.0.1:9"), ["tree=" + self.tree, "tested=false"])

    def test_a_pull_request_run_only_writes_its_tree(self):
        self.assertEqual(self.go(GITHUB_EVENT_NAME="pull_request"), ["tree=" + self.tree, "tested=false"])
        self.assertEqual(self.auth, [])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.wf = _testenv.read(os.path.join(ROOT, *P.WORKFLOW.split("/")))
        self.jobs = dict(re.findall(r"(?m)^  ([a-z-]+):\n((?:    .*\n|\n|  #.*\n)+)", self.wf.split("\njobs:\n")[1]))

    def cond(self, name):
        """a job's if: as a function of {job: (result, tested)}, on main or not (GitHub's && || ! as Python's)"""
        body = self.jobs[name].split("    if: ", 1)[1]
        text = re.match(r">-\n((?:      .*\n)+)", body).group(1) if body.startswith(">-") else body.split("\n")[0]
        py = " ".join(text.split()).replace("&&", " and ").replace("||", " or ")
        py = re.sub(r"!(?!=)", " not ", py)
        py = re.sub(r"needs\.([a-z-]+)\.result", r"needs['\1']", py).replace("needs.plan.outputs.tested", "tested")
        py = py.replace("github.event_name", "event").replace("github.ref", "ref").replace("cancelled()", "cancelled")
        return lambda needs, tested="", event="push", ref="refs/heads/main", cancelled=False: bool(
            eval(py, {"__builtins__": {}}, dict(needs=needs, tested=tested, event=event, ref=ref, cancelled=cancelled)))

    def test_the_shards_are_skipped_only_with_the_proof(self):
        c = self.cond("test")
        res = ("success", "failure", "cancelled", "skipped")
        for plan, tested in itertools.product(res, ("true", "false", "", "True")):
            ran = c({"plan": plan, "lint": "success", "js": "success"}, tested)
            self.assertEqual(ran, not (plan == "success" and tested == "true"), (plan, tested))
        for bad in res[1:]:                                                    # a lint error stops them at once
            self.assertFalse(c({"plan": "success", "lint": bad, "js": "success"}, "false"))
            self.assertFalse(c({"plan": "success", "lint": "success", "js": bad}, "false"))

    def test_the_final_check_passes_only_with_every_shard_or_the_proof(self):
        body = self.jobs["test-all"]
        for k, v in (("RESULT", "needs.test.result"), ("PLAN", "needs.plan.result"), ("TESTED", "needs.plan.outputs.tested")):
            self.assertIn("          %s: ${{ %s }}\n" % (k, v), body)
        sh = body.split("TESTED: ${{ needs.plan.outputs.tested }}\n        run: |\n")[1]
        sh = "\n".join(ln[10:] for ln in sh.splitlines() if ln.startswith(" " * 10))
        res = ("success", "failure", "cancelled", "skipped")
        for r, p, t in itertools.product(res, res, ("true", "false", "")):
            rc = subprocess.run(["bash", "-e", "-c", sh], env={"RESULT": r, "PLAN": p, "TESTED": t},
                                stdout=subprocess.DEVNULL).returncode
            self.assertEqual(rc == 0, r == "success" or (r, p, t) == ("skipped", "success", "true"), (r, p, t))

    def test_the_image_needs_the_tests_or_the_proof_and_every_other_check(self):
        c = self.cond("image")
        needs = re.search(r"(?m)^    needs: \[([^\]]*)\]", self.jobs["image"]).group(1).split(", ")
        ok = dict.fromkeys(needs, "success")
        self.assertTrue(c(ok, "false"))
        self.assertTrue(c(dict(ok, plan="failure"), ""))                       # plan failed: every test ran and passed
        self.assertTrue(c(dict(ok, test="skipped"), "true"))
        for bad in (dict(ok, test="skipped"), dict(ok, test="skipped", plan="failure")):
            self.assertFalse(c(bad, "false"))
        self.assertFalse(c(dict(ok, test="skipped", plan="failure"), "true"))
        for name, r in itertools.product([n for n in needs if n != "plan"], ("failure", "cancelled", "skipped")):
            if (name, r) != ("test", "skipped"):
                self.assertFalse(c(dict(ok, **{name: r}), "true"), (name, r))
        self.assertFalse(c(ok, "false", event="pull_request"))
        self.assertFalse(c(ok, "false", ref="refs/heads/x"))
        self.assertFalse(c(ok, "false", cancelled=True))

    def test_a_run_records_its_tree_only_after_every_other_job_passed(self):
        body = self.jobs["tested-tree"]
        self.assertIn("    name: %s${{ needs.plan.outputs.tree }}\n" % P.MARK, body)
        needs = re.search(r"(?m)^    needs: \[([^\]]*)\]", body).group(1).split(", ")
        self.assertEqual(set(needs), set(self.jobs) - {"tested-tree", "image", "release"})
        # no status function in its if: GitHub then adds "every needed job passed" by itself
        self.assertIn("    if: github.event_name == 'pull_request'\n", body)
        self.assertIn("    permissions: {}\n", body)

    def test_least_permissions_and_no_value_in_a_shell(self):
        self.assertIn("    permissions:\n      contents: read\n      actions: read\n", self.jobs["plan"])
        self.assertEqual(self.wf.count("actions: read"), 1)
        for name in ("plan", "test", "test-all", "tested-tree", "lint"):
            for run in re.findall(r"(?m)^( +)(?:- )?run: (.*(?:\n\1  .*)*)", self.jobs[name]):
                self.assertNotIn("${{", run[1], name)


if __name__ == "__main__":
    unittest.main()
