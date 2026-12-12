#!/usr/bin/env bash
# Lanza imageTacker desde cualquier directorio.
cd "$(dirname "$0")" && exec python3 -m imagetacker "$@"
