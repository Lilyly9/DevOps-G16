#!/bin/sh
set -e

out=$(./app)
echo "$out"
case "$out" in
    "value=1 rows="*) ;;
    *) echo "unexpected output: $out" >&2; exit 1 ;;
esac
