#!/usr/bin/env bash
# Print the release channel for a build, from IS_TAG, REF_NAME and VISIBILITY.
#
# Only a tag says how mature a build is; anything else is a develop build.
# A tag must be X.Y.Z (stable), X.Y.Z-rcN (rc), X.Y.Z-bN (beta) with N from 1,
# or X.Y.Z with any other SemVer pre-release (custom). Any other tag fails: one
# without a valid SemVer version, one with build metadata, and one that looks
# like an rc or beta tag but is not one.
# Any build from a non-public repository gets the suffix '-private', even a
# release tag, so its packages go to the private repositories. A non-public
# repository only publishes tags and has no beta channel, so an untagged build
# or a beta tag there fails.
set -euo pipefail

# Print an error and exit.
fail() {
    echo "$*" >&2
    exit 1
}

# SemVer's grammar, which BuildInfo enforces on the version the binary reports.
NUMBER='(0|[1-9][0-9]*)'
VERSION_CORE="${NUMBER}\.${NUMBER}\.${NUMBER}"
PRE_RELEASE_ID='(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)'
PRE_RELEASE="${PRE_RELEASE_ID}(\.${PRE_RELEASE_ID})*"
BUILD_METADATA='[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*'
# The number of an rc or beta tag, which starts at 1.
PRE_RELEASE_NUMBER='[1-9][0-9]*'

if [[ "${IS_TAG}" != "true" ]]; then
    channel=develop
elif [[ ! "${REF_NAME}" =~ ^${VERSION_CORE}(-(${PRE_RELEASE}))?(\+${BUILD_METADATA})?$ ]]; then
    fail "tag ${REF_NAME} is not a valid SemVer version"
elif [[ "${REF_NAME}" == *+* ]]; then
    # Packages sort a version with '+' above the same version without it, so
    # a custom build would look like an upgrade of the release.
    fail "tag ${REF_NAME} has build metadata, which is not allowed:" \
        "use '-' instead of '+', as in 3.2.0-custom-1"
else
    pre_release="${REF_NAME#*-}"
    if [[ "${pre_release}" == "${REF_NAME}" ]]; then
        channel=stable
    elif [[ "${pre_release}" =~ ^rc${PRE_RELEASE_NUMBER}$ ]]; then
        channel=rc
    elif [[ "${pre_release}" =~ ^b${PRE_RELEASE_NUMBER}$ ]]; then
        channel=beta
    elif [[ "${pre_release}" =~ ^(rc|b)([0-9]|$) ]]; then
        fail "tag ${REF_NAME} looks like an rc or beta tag but is not one:" \
            "use X.Y.Z-rcN or X.Y.Z-bN, with N a number from 1 without leading zeros"
    else
        channel=custom
    fi
fi

if [[ "${VISIBILITY}" != "public" ]]; then
    if [[ "${channel}" == "develop" ]]; then
        fail "an untagged build is not allowed in a non-public repository"
    fi
    if [[ "${channel}" == "beta" ]]; then
        fail "beta tag ${REF_NAME} is not allowed in a non-public repository"
    fi
    channel="${channel}-private"
fi

echo "${channel}"
