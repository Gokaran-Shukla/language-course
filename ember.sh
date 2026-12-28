#!/bin/sh
# ember.sh COMMAND file.em   (put a link to this file into your PATH as "ember")
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PYTHONPATH="$here${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m ember "$@"
