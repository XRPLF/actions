"""Run the workflow's real cleanup shell step against an offline GitHub API double."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest



REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github/workflows/check-pr-commits.yml"
WORKFLOW_TEXT = WORKFLOW.read_text()
# Extract the actual cleanup run block, rather than duplicating its logic.
CLEANUP_SECTION = WORKFLOW_TEXT.split("      - name: Resolve previous unsigned-commit warnings\n", 1)[1]
CLEANUP_SCRIPT = textwrap.dedent(CLEANUP_SECTION.split("        run: |\n", 1)[1])
WARNING = "⚠️ This PR contains unsigned commits. To get your PR merged, please sign them. ⚠️\n"
HEAD = "a" * 40
BASE = "b" * 40

FAKE_GH = """
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
fixture = Path(os.environ["LOCAL_GITHUB_FIXTURE"])
state = json.loads(fixture.read_text())

if args == ["api", "repos/XRPLF/actions/pulls/210", "--jq", "[.head.sha, .base.sha, .commits] | @tsv"]:
    revisions = state["revisions"]
    head, base, count = revisions.pop(0) if len(revisions) > 1 else revisions[0]
    print(f"{head}\t{base}\t{count}")
elif args == ["api", "--paginate", "--slurp", "repos/XRPLF/actions/pulls/210/commits?per_page=100"]:
    if state.get("commit_api_fails"):
        sys.exit(1)
    print(json.dumps(state["commit_pages"]))
elif args == ["api", "--paginate", "--slurp", "repos/XRPLF/actions/issues/210/comments?per_page=100"]:
    print(json.dumps(state["comment_pages"]))
elif (
    args[:4] == ["api", "--method", "PATCH", "--silent"]
    and args[4].startswith("repos/XRPLF/actions/issues/comments/")
    and args[5] == "--raw-field"
    and args[6].startswith("body=")
):
    comment_id = int(args[4].rsplit("/", 1)[1])
    body = args[6][len("body="):]
    for comment in (comment for page in state["comment_pages"] for comment in page):
        if comment["id"] == comment_id:
            comment["body"] = body
            state["updates"].append(comment_id)
            break
    else:
        sys.exit("Unexpected comment ID")
else:
    sys.exit(f"Unexpected GitHub API command: {args!r}")

fixture.write_text(json.dumps(state))
""".lstrip()


def commit(sha, verified):
    return {"sha": sha, "commit": {"verification": {"verified": verified}}}


def comment(comment_id, body=WARNING, login="github-actions[bot]", app="github-actions"):
    return {
        "id": comment_id,
        "body": body,
        "user": {"login": login, "type": "Bot" if login.endswith("[bot]") else "User"},
        "performed_via_github_app": {"slug": app},
    }


class WarningCleanupTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory(prefix="actions-210-test-")
        self.addCleanup(sandbox.cleanup)
        path = Path(sandbox.name)
        stub = path / "gh"
        stub.write_text(f"#!{sys.executable}\n{FAKE_GH}")
        stub.chmod(0o700)
        self.fixture = path / "state.json"
        self.fixture.write_text(json.dumps({
            "commit_pages": [[commit("c" * 40, True)], [commit(HEAD, True)]],
            "comment_pages": [[comment(1, "Another workflow's warning")], [comment(2, WARNING + "\n")]],
            "revisions": [[HEAD, BASE, 2]],
            "updates": [],
        }))
        self.env = {
            **os.environ,
            "PATH": str(path) + os.pathsep + os.environ["PATH"],
            "GH_TOKEN": "unused-by-offline-test",
            "GITHUB_REPOSITORY": "XRPLF/actions",
            "PR_NUMBER": "210",
            "PR_HEAD_SHA": HEAD,
            "LOCAL_GITHUB_FIXTURE": str(self.fixture),
        }

    def read(self):
        return json.loads(self.fixture.read_text())

    def modify(self, **changes):
        self.fixture.write_text(json.dumps(self.read() | changes))

    def run_cleanup(self):
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", CLEANUP_SCRIPT],
            env=self.env, capture_output=True, text=True, check=True,
        )

    def test_cleanup_uses_default_success_gate_and_serialized_job(self):
        self.assertNotIn("        if:", CLEANUP_SECTION)
        self.assertIn("        continue-on-error: true", CLEANUP_SECTION)
        self.assertIn("    concurrency:\n      group: check-pr-commits-${{ github.event.pull_request.number || github.run_id }}\n      cancel-in-progress: false", WORKFLOW_TEXT)
        self.assertIn("      contents: read\n      pull-requests: write", WORKFLOW_TEXT)
        subprocess.run(["bash", "-n"], input=CLEANUP_SCRIPT, text=True, check=True)

    def test_signed_pr_resolves_existing_warning_only_and_reruns_cleanly(self):
        self.run_cleanup()
        actual = self.read()
        self.assertEqual(actual["updates"], [2])
        self.assertEqual(actual["comment_pages"][0][0]["body"], "Another workflow's warning")
        self.assertIn(f"PR revision `{HEAD}`", actual["comment_pages"][1][0]["body"])
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [2])

    def test_unsigned_commit_on_first_or_next_page_keeps_warning(self):
        for flags in ((False, True), (True, False)):
            with self.subTest(flags=flags):
                self.modify(commit_pages=[[commit("c" * 40, flags[0])], [commit(HEAD, flags[1])]])
                self.run_cleanup()
                self.assertEqual(self.read()["updates"], [])
                self.assertEqual(self.read()["comment_pages"][1][0]["body"], WARNING + "\n")

    def test_incomplete_or_unverifiable_commits_keep_warning(self):
        for pages in ([], [[commit(HEAD, True)]], [[commit("c" * 40, None), commit(HEAD, True)]]):
            with self.subTest(pages=pages):
                self.modify(commit_pages=pages)
                self.run_cleanup()
                self.assertEqual(self.read()["updates"], [])

    def test_commit_api_failure_keeps_warning(self):
        self.modify(commit_api_fails=True)
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [])

    def test_stale_event_or_changed_revision_keeps_warning(self):
        for revisions in ([[("d" * 40), BASE, 2]], [[HEAD, BASE, 2], [HEAD, "d" * 40, 2]],
                          [[HEAD, BASE, 2], ["d" * 40, BASE, 2]]):
            with self.subTest(revisions=revisions):
                self.modify(revisions=revisions)
                self.run_cleanup()
                self.assertEqual(self.read()["updates"], [])

    def test_same_text_from_a_human_or_another_bot_is_ignored(self):
        self.modify(comment_pages=[[
            comment(4, login="contributor"),
            comment(5, login="other-check[bot]"),
        ]])
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [])

    def test_old_template_warning_is_resolved(self):
        self.modify(comment_pages=[[comment(8, "⚠️ This PR contains unsigned commits. Old instructions\nwith different formatting")]])
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [8])

    def test_missing_optional_bot_metadata_does_not_block_cleanup(self):
        warning = {"id": 9, "body": WARNING, "user": {"login": "github-actions[bot]"}}
        self.modify(comment_pages=[[warning]])
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [9])

    def test_unrelated_bot_comment_with_embedded_warning_is_ignored(self):
        self.modify(comment_pages=[[comment(10, "Other job: " + WARNING)]])
        self.run_cleanup()
        self.assertEqual(self.read()["updates"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
