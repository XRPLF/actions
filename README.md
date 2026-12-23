# actions

Reusable workflows and actions for XRPLF repos

## Available Actions

- `check-pr-description`: Checks that the Pull Request description is not empty and differs from the Pull Request template.
- `cleanup-workspace`: Cleans up the GitHub Actions workspace, should be used for self-hosted runners before running any steps.
- `create-issue`: Creates an issue in the repository with a specified title and body.
- `get-nproc`: Retrieves the number of processing units available on the runner.
- `prepare-runner`: Prepares the GitHub Actions runner environment for subsequent steps.
- `print-build-env`: Prints environment related to the build process.
- `release-info`: Derives the release channel (`stable`, `rc`, `beta`, `custom` or `develop`) and the package release number for a build.
  Any build from a non-public repository gets the suffix `-private`, even a release tag (for example `stable-private`).
  A tag must be `X.Y.Z` (`stable`), `X.Y.Z-rcN` (`rc`), `X.Y.Z-bN` (`beta`), with N from 1, or have any other SemVer pre-release (`custom`, for example `X.Y.Z-custom-1`).
  The action fails on any other tag: one that is not SemVer, one with build metadata (`+`), or one that looks like an rc or beta tag but is not one (for example `X.Y.Z-rc01`).
  In a non-public repository, an untagged build or a beta tag fails the action.

## Available Git Actions

- `clone-repo`: Clones a repository authenticated with a token, so that subsequent plain git commands work without additional setup.
- `configure-git`: Configures the git user identity (name and email) for the current job.
- `configure-github-app`: Creates a token for a GitHub App and exposes its git user identity, for use with `configure-git`.

## Available Reusable Workflows

- `build-multiarch-image.yml`: Builds a multi-architecture Docker image and pushes it to a container registry.
- `check-pr-commits.yml`: Checks the commits in Pull Requests are signed and resolves previous unsigned-commit warnings after successful verification.
- `check-pr-title.yml`: Checks the title of Pull Requests against a specified pattern.
- `determine-tidy-files.yml`: Determines which files have been modified in a Pull Request and sets an output variables with the list of those files.
- `pre-commit.yml`: Runs `pre-commit` checks on code changes. The optional `setup_command` input runs a shell command before the hooks, for example to install the tools that local hooks call.
- `pre-commit-autoupdate.yml`: Runs `pre-commit autoupdate` to update pre-commit hooks.
- `sync-branches-tags.yml`: Synchronizes branches and tags between two repositories.

## Maintenance Tools

### update_hashes.py

A Python script to update hash references to XRPLF/actions in GitHub workflow/actions YAML files.

This script searches for references like:

- `XRPLF/actions/get-nproc@<hash>`
- `XRPLF/actions/.github/workflows/pre-commit.yml@<hash>`

Then updates them with the latest commit hash that modified the referenced path
or any local file it depends on
(e.g. a reusable workflow called via `uses: ./.github/workflows/<other>.yml`,
a local action called via `uses: ./<action>`, or a script in `.github/scripts/`).

A reference is never moved to an older commit:
if the current hash already descends from the computed one, it is kept as is.

**Usage:**

```bash
# Dry run (show what would be updated)
python3 update_hashes.py --dry-run /path/to/directory
```

**Arguments:**

- `--dry-run`: Show what would be updated without making changes (optional)
- Path to the git directory (positional argument)
