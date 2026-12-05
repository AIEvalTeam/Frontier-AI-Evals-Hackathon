#!/bin/sh
# install_cmd: make sure python3 exists. The agent needs nothing beyond the standard library.
set -eu
if ! command -v python3 >/dev/null 2>&1; then
  (apt-get update && apt-get install -y --no-install-recommends python3) \
    || apk add --no-cache python3 \
    || yum install -y python3
fi
mkdir -p /logs/baseline-agent
python3 --version
