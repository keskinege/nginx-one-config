#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
docker run --rm -v "$PWD/nginx:/etc/nginx:ro" nginx:1.27-alpine nginx -t
