#!/usr/bin/env python3
"""Print the release channel for a build, from IS_TAG, REF_NAME and VISIBILITY.

Only a tag says how mature a build is. Anything else is a develop build.
A tag must be X.Y.Z (stable), X.Y.Z-rcN (rc) or X.Y.Z-bN (beta) with N from 1,
or X.Y.Z with any other SemVer pre-release (custom). Any other tag fails.
A build from a non-public repository gets the suffix '-private'. Such a
repository only publishes tags and has no beta channel, so an untagged build
or a beta tag there fails.
"""

import os
import re
import sys
from typing import NoReturn

# SemVer 2.0.0 without build metadata, which BuildInfo enforces on the version.
NUMBER = r"(?:0|[1-9][0-9]*)"
IDENTIFIER = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
SEMVER = re.compile(
    rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-(?P<pre>{IDENTIFIER}(?:\.{IDENTIFIER})*))?"
)
# An rc or beta pre-release, with N from 1.
RC_OR_BETA = re.compile(r"(?P<kind>rc|b)[1-9][0-9]*")
# What looks like an rc or beta pre-release: 'rc' or 'b', alone or before a digit.
LIKE_RC_OR_BETA = re.compile(r"(rc|b)([0-9]|$)")


def fail(message: str) -> NoReturn:
    """Print an error to stderr and exit with status 1.

    @param message The error text.
    """
    sys.exit(message)


def tag_channel(tag: str) -> str:
    """Return the channel of a tag, or exit if the tag is not allowed.

    @param tag The tag name.
    @return One of stable, rc, beta or custom.
    """
    if "+" in tag:
        # Packages sort a version with '+' above the same version without it,
        # so a custom build would look like an upgrade of the release.
        fail(
            f"tag {tag} has build metadata, which is not allowed: "
            "use '-' instead of '+', as in 3.2.0-custom-1"
        )
    match = SEMVER.fullmatch(tag)
    if not match:
        fail(f"tag {tag} is not a valid SemVer version")
    pre = match["pre"]
    if pre is None:
        return "stable"
    if rc_or_beta := RC_OR_BETA.fullmatch(pre):
        return "rc" if rc_or_beta["kind"] == "rc" else "beta"
    if LIKE_RC_OR_BETA.match(pre):
        fail(
            f"tag {tag} looks like an rc or beta tag but is not one: "
            "use X.Y.Z-rcN or X.Y.Z-bN, with N a number from 1 without leading zeros"
        )
    return "custom"


def main() -> None:
    """Print the channel for the build described by the environment."""
    is_tag = os.environ["IS_TAG"] == "true"
    ref_name = os.environ["REF_NAME"]
    channel = tag_channel(ref_name) if is_tag else "develop"
    if os.environ["VISIBILITY"] != "public":
        if channel == "develop":
            fail("an untagged build is not allowed in a non-public repository")
        if channel == "beta":
            fail(f"beta tag {ref_name} is not allowed in a non-public repository")
        channel += "-private"
    print(channel)


if __name__ == "__main__":
    main()
