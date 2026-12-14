"""Offline GitHub CLI double used by the warning cleanup tests."""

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
    print(f"{head}	{base}	{count}")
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
