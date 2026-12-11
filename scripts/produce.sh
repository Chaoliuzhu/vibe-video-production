#!/bin/sh
set -eu
project_dir=$1
shift
exec python3 "$project_dir/tools/produce.py" "$@"
