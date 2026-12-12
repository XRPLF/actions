# Warning cleanup tests

Run from the repository root:

```sh
python3 -m unittest discover -s test/check-pr-commits -v
```

Requires Python 3.9+, Bash, and jq. No Python packages, GitHub credentials,
network access, or real PR writes are required.

The suite extracts the cleanup shell from the workflow and executes it with a
simulated GitHub CLI. It covers paginated signatures, incomplete verification,
API failure, stale revisions, historical warning text, comment ownership, and
repeat execution. The fake CLI rejects unexpected commands.

The concurrency assertion checks configuration only. Actual GitHub scheduling
and the upstream signature action are outside these offline tests.
