#!/usr/bin/env python3
"""
Script to update hash references to XRPLF/actions in GitHub workflow files.

This script searches for references like:
  - XRPLF/actions/get-nproc@<hash>
  - XRPLF/actions/.github/workflows/pre-commit.yml@<hash>

Then updates them with the latest commit hash that modified the referenced path
or any local file it depends on,
i.e. anything it calls via `uses: ./<path>` (recursively) or `.github/scripts/`.

A reference is never moved to an older commit:
if the current hash already descends from the computed one, it is kept as is.

Usage:
    # Show what would be updated, without writing any changes
    python3 update_hashes.py --dry-run /path/to/directory

    # Apply the updates in place
    python3 update_hashes.py /path/to/directory

The positional argument is the directory that is scanned recursively for `*.yml`
files. Latest commit hashes are resolved from this repository (the one holding
this script), so run it from an up-to-date checkout of XRPLF/actions.
"""

import argparse
import re
import subprocess
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ACTIONS_REPO_PATH = Path(__file__).resolve().parent
SCRIPTS_DIR = ".github/scripts"
# Also matches commented-out lines, which only causes an extra bump.
LOCAL_USES = re.compile(r"""uses:\s*["']?\./([^\s@"']+)""")


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(ACTIONS_REPO_PATH), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def find_dependencies(path: str) -> set[str]:
    """
    Return `path` and every local path it depends on.

    Only files are scanned, not composite action directories:
    relative paths in a composite action (`uses: ./...`, `.github/scripts/...`)
    refer to the caller's workspace, not to this repository,
    and the action's own files are already tracked via its directory.
    """
    dependencies = {path}
    pending = [path]
    while pending:
        file = ACTIONS_REPO_PATH / pending.pop()
        if not file.is_file():
            continue
        content = file.read_text()
        found = set(LOCAL_USES.findall(content))
        # Track the whole directory rather than individual scripts:
        # it may bump more often than needed, but never misses a script
        # sourced by another one.
        if f"{SCRIPTS_DIR}/" in content:
            found.add(SCRIPTS_DIR)
        pending += found - dependencies
        dependencies |= found
    return dependencies


@cache
def get_latest_hash(action_path: str) -> str:
    dependencies = find_dependencies(action_path)
    if others := sorted(dependencies - {action_path}):
        print(f"{action_path} also depends on: {', '.join(others)}")
    commit_hash = git("log", "-n", "1", "--pretty=format:%H", "--", *dependencies)
    assert commit_hash.stdout, "Git command failed to return a commit hash"
    return commit_hash.stdout


def is_ancestor(ancestor: str, descendant: str) -> bool:
    result = git("merge-base", "--is-ancestor", ancestor, descendant, check=False)
    # 0 means "is an ancestor", 1 means "is not", anything else is an error,
    # most likely a commit missing from an outdated checkout.
    assert result.returncode in (0, 1), (
        f"{result.stderr.strip()}\nIs this checkout of XRPLF/actions up to date?"
    )
    return result.returncode == 0


@dataclass(frozen=True)
class ActionReference:
    """Represents a reference to an XRPLF action in a workflow file."""

    full_match: str
    action_path: str
    current_hash: str


# Pattern to match: XRPLF/actions/<path>@<hash>
# Captures the path (which can include slashes and dots) and the 40-char hash
PATTERN = re.compile(
    r"XRPLF/actions/((?:\.github/workflows/[^@\s]+|[a-z0-9._/-]+))@([a-f0-9]{40})"
)


def find_action_references(file_path: Path) -> set[ActionReference]:
    """
    Find all XRPLF/actions references with commit hashes in a file.

    Returns a set of ActionReference objects, where ``action_path`` is like
    'get-nproc' or '.github/workflows/pre-commit.yml'.
    """
    content = file_path.read_text()
    return {
        ActionReference(
            full_match=match.group(0),
            action_path=match.group(1),
            current_hash=match.group(2),
        )
        for match in PATTERN.finditer(content)
    }


def collect_all_references(
    directory: Path,
) -> dict[Path, set[ActionReference]]:
    all_references: dict[Path, set[ActionReference]] = {}
    for yaml_file in directory.rglob("*.yml"):
        if references := find_action_references(yaml_file):
            print(f"Found {len(references)} reference(s) in {yaml_file}:")
            for ref in sorted(references, key=lambda r: r.full_match):
                print(f"  - {ref.full_match}")
            all_references[yaml_file] = references
    return all_references


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Update XRPLF/actions hash references in GitHub workflow/action YAML files"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be updated without making changes",
    )
    parser.add_argument("directory", type=Path, help="Path to directory")

    args = parser.parse_args()
    assert args.directory.is_dir(), "Provided path is not a directory"

    all_references = collect_all_references(args.directory)

    # Update files
    files_modified = 0
    total_updates = 0

    print("\n" + "=" * 80)
    print("Updates to be applied:" if args.dry_run else "Applying updates:")
    print("=" * 80)

    for file, references in all_references.items():
        content = file.read_text()
        old_content = content

        for ref in references:
            latest_hash = get_latest_hash(ref.action_path)
            if is_ancestor(latest_hash, ref.current_hash):
                continue

            old_ref = ref.full_match
            new_ref = f"XRPLF/actions/{ref.action_path}@{latest_hash}"

            print(f"- {file}: {old_ref} -> {new_ref}")

            content = content.replace(old_ref, new_ref)
            total_updates += 1

        if content == old_content:
            continue

        files_modified += 1

        if not args.dry_run:
            file.write_text(content)

    print("\n" + "=" * 80)
    if args.dry_run:
        print(
            f"Dry run complete: {total_updates} update(s) would be applied across {files_modified} file(s)"
        )
        print("Run without --dry-run to apply changes")
    else:
        print(f"Updated {total_updates} reference(s) in {files_modified} file(s)")
    print("=" * 80)


if __name__ == "__main__":
    main()
