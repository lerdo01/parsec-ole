#!/bin/sh
# One-command installer for Parsec OLE (Open Linux Edition).
# Update REPO below to point to your GitHub fork.
set -eu

REPO="${PARSEC_OLE_REPO:-SEU-USUARIO/parsec-ole}"
VERSION="${PARSEC_OLE_VERSION:-0.2.0}"
ARCHIVE="parsec-ole-${VERSION}-linux-x86_64.tar.gz"
URL="https://github.com/${REPO}/releases/download/v${VERSION}/${ARCHIVE}"

[ "$(id -u)" != 0 ] || { echo "Run as your normal desktop user, not root." >&2; exit 2; }
[ "$(uname -s)" = Linux ] && [ "$(uname -m)" = x86_64 ] || { echo "Only Linux x86_64 is supported." >&2; exit 2; }

for cmd in curl tar; do
    command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd" >&2; exit 2; }
done

tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT

echo "Downloading Parsec OLE v${VERSION} from ${REPO}..."
curl -fsSL "$URL" -o "$tmpdir/$ARCHIVE"

echo "Extracting..."
tar -xzf "$tmpdir/$ARCHIVE" -C "$tmpdir"
cd "$tmpdir/open-parsec-${VERSION}"

./install.sh
