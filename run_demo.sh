#!/bin/sh
# One-command offline demo: no installs, no network, no keys.
set -eu
cd "$(dirname "$0")"
PYTHONPATH=src exec python3 -m orbitsplit demo "$@"
