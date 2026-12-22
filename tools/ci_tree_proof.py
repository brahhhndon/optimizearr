#!/usr/bin/env python3
"""CI only (.github/workflows/image.yml, job plan): the git tree this run checks, and whether a pull request run of the
same workflow already tested exactly that tree. Standard library, only reads.

A merge on main usually has the very files the pull request's last run tested (that run checks out GitHub's merge of
the branch and main). When it is so, main skips the test shards; the other checks and the image build still run.

"tested" is true only when all of this holds, and false for anything else (a direct push, a squash, an older run, an
answer that is missing, cut short or unexpected, GitHub not answering):
- this is a push to main, and the commit checked out is the one GitHub says was pushed;
- it is a merge of two parents, and the second is the head commit of the run;
- the run is this workflow file's, for a pull_request, from a branch of this repository (never a fork), completed,
  successful, and at most MAX_AGE_DAYS old;
- in that run, `test-all` passed, and so did the job named "tested tree <hash>", which runs only after every other job
  passed; there is exactly one, and its hash is this commit's tree.

Writes tree=<hash> and tested=true|false (and run=<id>) to GITHUB_OUTPUT. Always exits 0 once the tree is known: a
question to GitHub that fails means the tests run, never that the run fails."""
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

WORKFLOW = ".github/workflows/image.yml"
MARK = "tested tree "                  # the job's name in the workflow, before the hash
MAX_AGE_DAYS = 7                       # the tests' Python images are tags that move: an old pass proves less
SHA = re.compile(r"[0-9a-f]{40}\Z")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
JOBS_MAX = 100                         # one page of jobs; a run with more is not judged


class No(Exception):
    """why the tests must run"""


def commit(root="."):
    """the commit checked out -> (its sha, its tree, [its parents]). Read from the commit itself: a shallow checkout
    hides parents from git log, never from the commit's own text"""
    def git(*a):
        return subprocess.run(["git", "-C", root] + list(a), check=True, stdout=subprocess.PIPE, text=True).stdout
    sha = git("rev-parse", "HEAD").strip()
    head = git("cat-file", "commit", "HEAD").split("\n\n", 1)[0].splitlines()
    tree = [ln[5:] for ln in head if ln.startswith("tree ")]
    parents = [ln[7:] for ln in head if ln.startswith("parent ")]
    if len(tree) != 1 or not all(SHA.match(x) for x in [sha] + tree + parents):
        raise SystemExit("ci_tree_proof: git's answer for HEAD isn't a commit")
    return sha, tree[0], parents


def api(path, env):
    """GET one GitHub API path -> its JSON object"""
    req = urllib.request.Request(env.get("GITHUB_API_URL", "https://api.github.com") + path, headers={
        "Authorization": "Bearer " + env["GH_TOKEN"], "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "optimizearr-ci"})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read())
    if not isinstance(d, dict):
        raise No("GitHub's answer isn't an object")
    return d


def rows(d, key):
    got = d.get(key)
    if not isinstance(got, list) or not all(isinstance(x, dict) for x in got) or d.get("total_count") != len(got):
        raise No("GitHub's list of %s is missing or not whole" % key)
    return got


def run_fits(run, repo, head, now):
    """this run is a passed pull request run of this workflow, on this head commit, from this repository, and recent"""
    if not (isinstance(run.get("id"), int) and run.get("path") == WORKFLOW and run.get("event") == "pull_request"
            and run.get("status") == "completed" and run.get("conclusion") == "success"
            and run.get("head_sha") == head
            and (run.get("repository") or {}).get("full_name") == repo
            and (run.get("head_repository") or {}).get("full_name") == repo):
        return False
    at = datetime.datetime.strptime(str(run.get("updated_at")), "%Y-%m-%dT%H:%M:%SZ")
    return datetime.timedelta(0) - datetime.timedelta(minutes=5) <= now - at <= datetime.timedelta(days=MAX_AGE_DAYS)


def tested_tree(jobs):
    """the tree a passed run says it tested, or None"""
    ok = [j for j in jobs if j.get("status") == "completed" and j.get("conclusion") == "success"]
    marks = [str(j.get("name"))[len(MARK):] for j in ok if str(j.get("name")).startswith(MARK)]
    if len(marks) != 1 or not SHA.match(marks[0]) or [j.get("name") for j in ok].count("test-all") != 1:
        return None
    return marks[0]


def proof(env, sha, tree, parents, get=api, now=None):
    """the id of the run that tested this tree. Raises (No, or whatever went wrong) when there is none"""
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    repo = env.get("GITHUB_REPOSITORY", "")
    if env.get("GITHUB_EVENT_NAME") != "push" or env.get("GITHUB_REF") != "refs/heads/main":
        raise No("not a push to main")
    if env.get("GITHUB_SHA") != sha:
        raise No("the commit checked out isn't the one pushed")
    if not REPO.match(repo):
        raise No("no repository name")
    if len(parents) != 2:
        raise No("not a merge of two commits")
    q = urllib.parse.urlencode({"event": "pull_request", "head_sha": parents[1], "per_page": 100})
    runs = rows(get("/repos/%s/actions/workflows/%s/runs?%s" % (repo, os.path.basename(WORKFLOW), q), env),
                "workflow_runs")
    for run in runs:
        if run_fits(run, repo, parents[1], now):
            jobs = rows(get("/repos/%s/actions/runs/%d/jobs?per_page=%d" % (repo, run["id"], JOBS_MAX), env), "jobs")
            if tested_tree(jobs) == tree:
                return run["id"]
    raise No("no passed pull request run of this workflow tested this tree")


def main(env=None, root=".", get=api):
    env = os.environ if env is None else env
    sha, tree, parents = commit(root)
    out = ["tree=" + tree]
    try:
        run = proof(env, sha, tree, parents, get)
        print("tree %s was already tested by run %d: the test shards are skipped" % (tree, run))
        out += ["tested=true", "run=%d" % run]
    except Exception as e:      # noqa: BLE001  fail closed: anything unknown runs every test
        print("tree %s: every test runs (%s)" % (tree, str(e)[:200] if isinstance(e, No) else type(e).__name__))
        out += ["tested=false"]
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
