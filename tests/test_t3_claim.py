"""scripts/t3-claim: one JSON queue of file claims; an overlapping claim on the same repo (any worktree) is refused
naming the holder, concurrent claims never both win, and a broken queue is never rewritten."""
import fcntl, json, os, subprocess, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/t3-claim"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


class Claims(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        self.repo = self.d / "repo"
        self.other = self.d / "other"
        for repo in (self.repo, self.other):
            subprocess.run([*GIT, "init", "-q", str(repo)], check=True)
            subprocess.run([*GIT, "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "base"], check=True)
        self.queue = self.d / "state" / "claims.json"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "T3_CLAIM", "XDG_"))}
        self.env["HOME"] = str(self.d / "home")

    def run_claim(self, *args, queue=True, env=None):
        cmd = [str(SCRIPT), *(["--queue", str(self.queue)] if queue else []), *args]
        return subprocess.run(cmd, capture_output=True, text=True, env=env or self.env)

    def ok(self, *args, **kw):
        r = self.run_claim(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def claims(self):
        return json.loads(self.queue.read_text())["claims"]

    def test_claim_list_release(self):
        self.ok("claim", "t1", str(self.repo), "src/a/**", "docs/a.md")
        listed = self.ok("list").stdout.splitlines()
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0].startswith("t1\t"))
        self.assertTrue(listed[0].endswith("\tsrc/a/** docs/a.md"))
        self.ok("release", "t1")
        self.assertEqual(self.claims(), [])

    def test_overlapping_claim_is_refused_naming_the_holder(self):
        self.ok("claim", "t1", str(self.repo), "src/a/**")
        for glob in ["src/a/x.py", "src/**", "SRC/A/y.py", "src/a", "**"]:
            with self.subTest(glob):
                r = self.run_claim("claim", "t2", str(self.repo), glob)
                self.assertEqual(r.returncode, 65, r.stdout + r.stderr)
                self.assertIn("held by t1", r.stderr)
        self.assertEqual([c["id"] for c in self.claims()], ["t1"])

    def test_unicode_forms_of_one_name_overlap(self):
        self.ok("claim", "t1", str(self.repo), "caf\u00e9/x.py")
        r = self.run_claim("claim", "t2", str(self.repo), "cafe\u0301/x.py")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("held by t1", r.stderr)

    def test_a_wildcard_after_the_base_letter_meets_the_accented_name(self):
        for i, (held, asked) in enumerate([("cafe\u0301/x.py", "cafe*/x.py"), ("cafe*/x.py", "caf\u00e9/x.py"),
                                           ("CAF\u00c9/x.py", "cafe?/x.py"), ("e\u0323\u0301x", "e\u0301*")]):
            with self.subTest(held=held, asked=asked):
                self.ok("claim", f"a{i}", str(self.repo), held)
                r = self.run_claim("claim", f"b{i}", str(self.repo), asked)
                self.assertEqual(r.returncode, 65, r.stdout + r.stderr)
                self.assertIn(f"held by a{i}", r.stderr)
                self.ok("release", f"a{i}")

    def test_a_casefold_that_makes_a_combining_mark_a_letter_does_not_open_a_gap(self):
        for i, (held, asked) in enumerate([("\u1f80*", "\u1f80\u0301.txt"), ("\u1fb3*", "\u1fb4"),
                                           ("\u1f80\u0301.txt", "\u1f80*"), ("\u1fb4", "\u1fb3*"),
                                           ("\u1fb3?x", "\u1fb3\u0301y")]):
            with self.subTest(held=held, asked=asked):
                self.ok("claim", f"a{i}", str(self.repo), held)
                r = self.run_claim("claim", f"b{i}", str(self.repo), asked)
                self.assertEqual(r.returncode, 65, r.stdout + r.stderr)
                self.assertIn(f"held by a{i}", r.stderr)
                self.ok("release", f"a{i}")

    def test_a_symlinked_repo_path_is_keyed_by_its_real_path(self):
        link = self.d / "link"
        link.symlink_to(self.repo)
        self.ok("claim", "t1", str(link), "src/a.py")
        self.assertEqual(self.claims()[0]["repo"], os.path.realpath(self.repo / ".git"))
        r = self.run_claim("claim", "t2", str(self.repo), "src/a.py")
        self.assertEqual(r.returncode, 65, r.stderr)

    def test_the_key_is_the_real_path_even_when_git_prints_a_symlinked_one(self):
        link = self.d / "link"
        link.symlink_to(self.repo)
        stub = self.d / "bin"
        stub.mkdir()
        (stub / "git").write_text(f"#!/bin/sh\necho '{link}/.git'\n")
        (stub / "git").chmod(0o755)
        env = {**self.env, "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}"}
        self.ok("claim", "t1", str(self.repo), "src/a.py", env=env)
        self.assertEqual(self.claims()[0]["repo"], os.path.realpath(self.repo / ".git"))

    def test_a_symlinked_lock_is_refused(self):
        self.queue.parent.mkdir(parents=True)
        target = self.d / "elsewhere.lock"
        target.write_text("")
        Path(f"{self.queue}.lock").symlink_to(target)
        r = self.run_claim("claim", "t1", str(self.repo), "a.py")
        self.assertEqual(r.returncode, 66, r.stderr)
        self.assertFalse(self.queue.exists())

    def test_the_user_git_config_cannot_break_the_repo_key(self):
        home = self.d / "home"
        home.mkdir()
        (home / ".gitconfig").write_text("[core\n")
        self.ok("claim", "t1", str(self.repo), "a.py")
        self.assertEqual(self.claims()[0]["repo"], os.path.realpath(self.repo / ".git"))

    def test_repo_path_case_does_not_split_the_key(self):
        upper = Path(str(self.repo).replace("/repo", "/REPO"))
        if not upper.exists():
            self.skipTest("case-sensitive file system")
        self.ok("claim", "t1", str(self.repo), "src/a.py")
        r = self.run_claim("claim", "t2", str(upper), "src/a.py")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("held by t1", r.stderr)

    def test_globs_are_normalised_like_scope_guard(self):
        self.ok("claim", "t1", str(self.repo), "src//")
        self.assertEqual(self.claims()[0]["globs"], ["src"])
        r = self.run_claim("claim", "t2", str(self.repo), "src/a.py")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertEqual(self.run_claim("claim", "t3", str(self.repo), "src/a**/b.py").returncode, 64)

    def test_git_environment_of_the_caller_is_ignored(self):
        env = {**self.env, "GIT_DIR": str(self.d / "nowhere")}
        self.ok("claim", "t1", str(self.repo), "a.py", env=env)
        self.assertEqual(self.claims()[0]["repo"], os.path.realpath(self.repo / ".git"))

    def test_disjoint_claims_and_other_repos_pass(self):
        self.ok("claim", "t1", str(self.repo), "src/a/**")
        self.ok("claim", "t2", str(self.repo), "src/b/**", "docs/*.md")
        self.ok("claim", "t3", str(self.other), "src/a/**")
        self.assertEqual(sorted(c["id"] for c in self.claims()), ["t1", "t2", "t3"])

    def test_two_worktrees_of_one_repo_share_claims(self):
        wt = self.d / "wt"
        subprocess.run([*GIT, "-C", str(self.repo), "worktree", "add", "-q", "-b", "b", str(wt)], check=True)
        self.ok("claim", "t1", str(self.repo), "src/a.py")
        r = self.run_claim("claim", "t2", str(wt / "."), "src/a.py")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("held by t1", r.stderr)

    def test_release_frees_the_files(self):
        self.ok("claim", "t1", str(self.repo), "src/a.py")
        self.ok("release", "t1")
        self.ok("claim", "t2", str(self.repo), "src/a.py")

    def test_id_in_use_and_unknown_release_are_refused(self):
        self.ok("claim", "t1", str(self.repo), "src/a.py")
        self.assertEqual(self.run_claim("claim", "t1", str(self.repo), "src/b.py").returncode, 65)
        self.assertEqual(self.run_claim("release", "nope").returncode, 65)

    def test_concurrent_overlapping_claims_only_one_wins(self):
        procs = [subprocess.Popen([str(SCRIPT), "--queue", str(self.queue), "claim", f"t{i}", str(self.repo),
                                   "src/shared.py"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env)
                 for i in range(12)]
        codes = [p.wait() for p in procs]
        for p in procs:
            p.stdout.close()
            p.stderr.close()
        self.assertEqual(sorted(codes), [0] + [65] * 11)
        self.assertEqual(len(self.claims()), 1)

    def test_concurrent_disjoint_claims_all_survive(self):
        procs = [subprocess.Popen([str(SCRIPT), "--queue", str(self.queue), "claim", f"t{i}", str(self.repo),
                                   f"src/f{i}.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env)
                 for i in range(12)]
        self.assertEqual([p.wait() for p in procs], [0] * 12)
        self.assertEqual(sorted(c["id"] for c in self.claims()), sorted(f"t{i}" for i in range(12)))

    def test_a_held_lock_makes_claim_wait(self):
        self.queue.parent.mkdir(parents=True)
        with open(f"{self.queue}.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            p = subprocess.Popen([str(SCRIPT), "--queue", str(self.queue), "claim", "t1", str(self.repo), "a.py"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env)
            time.sleep(1.0)
            self.assertIsNone(p.poll(), "claim finished while another process held the lock")
            self.assertFalse(self.queue.exists())
        self.assertEqual(p.wait(timeout=10), 0)
        self.assertEqual(len(self.claims()), 1)

    def test_unwritable_queue_dir_fails_cleanly(self):
        self.queue.parent.mkdir(parents=True)
        (self.queue.parent / "claims.json.lock").touch()
        self.queue.parent.chmod(0o500)
        self.addCleanup(self.queue.parent.chmod, 0o700)
        r = self.run_claim("claim", "t1", str(self.repo), "a.py")
        self.assertEqual(r.returncode, 66, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_broken_queue_is_never_rewritten(self):
        self.queue.parent.mkdir(parents=True)
        for text in ["{not json", json.dumps({"version": 2, "claims": []}), json.dumps({"version": 1})]:
            with self.subTest(text):
                self.queue.write_text(text)
                r = self.run_claim("claim", "t1", str(self.repo), "a.py")
                self.assertEqual(r.returncode, 66, r.stderr)
                self.assertEqual(self.queue.read_text(), text)

    def test_queue_location(self):
        env = {**self.env, "T3_CLAIM_QUEUE": str(self.d / "env.json")}
        self.ok("claim", "t1", str(self.repo), "a.py", queue=False, env=env)
        self.assertTrue((self.d / "env.json").exists())
        self.ok("claim", "t2", str(self.repo), "b.py", queue=False)
        self.assertTrue((self.d / "home/.local/state/estack/t3-claims.json").exists())
        env = {**self.env, "XDG_STATE_HOME": str(self.d / "xdg")}
        self.ok("claim", "t3", str(self.repo), "c.py", queue=False, env=env)
        self.assertTrue((self.d / "xdg/estack/t3-claims.json").exists())

    def test_braces_are_literal_text(self):
        self.ok("claim", "t1", str(self.repo), "src/{a,b}.py")
        self.ok("claim", "t2", str(self.repo), "src/a.py")

    def test_bad_arguments(self):
        cases = [[], ["claim", "t1", str(self.repo)], ["claim", "bad id", str(self.repo), "a.py"],
                 ["claim", "t1", str(self.repo), "/abs"], ["claim", "t1", str(self.repo), "../up"],
                 ["claim", "t1", str(self.repo), "has space"], ["claim", "t1", str(self.repo), "src//a.py"],
                 ["claim", "t1", str(self.repo), "src/./a.py"], ["claim", "t1", str(self.repo), "./"], ["claim", "t1", str(self.d / "missing"), "a.py"],
                 ["release"], ["list", "x"], ["drop", "t1"]]
        for args in cases:
            with self.subTest(args):
                self.assertEqual(self.run_claim(*args).returncode, 64)
        self.assertEqual(self.run_claim("claim", "t1", str(self.d), "a.py").returncode, 69)
        self.assertFalse(self.queue.exists())


if __name__ == "__main__":
    unittest.main()
