#!/bin/sh
set -e

out=$(./imgpipe)
echo "$out"
case "$out" in
    "value=1 edges="*) ;;
    *) echo "unexpected output: $out" >&2; exit 1 ;;
esac
