#!/bin/sh
# Double-click to start Tab Writer. Keep this window open while you use it,
# and close it (or press Ctrl+C) to stop.
cd "$(dirname "$0")" && exec python3 server.py
