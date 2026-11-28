#!/bin/sh
set -eu
mkdir -p "$UPLOAD_DIR" "$TMPDIR"
exec "$@"
