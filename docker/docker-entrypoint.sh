#!/usr/bin/env bash
set -euo pipefail

cd /app
export PYTHONPATH=/app PYTHONUNBUFFERED=1

# Prepare Railway persistent volume
mkdir -p /app/data/projects /app/data/uploads /app/data/temp /app/data/output /app/logs
chown -R autoclip:autoclip /app/data /app/logs

# Create application data folders
mkdir -p /app/data/projects /app/data/uploads /app/data/temp /app/data/output /app/logs

# Run application as non-root user
exec gosu autoclip bash -c '
    cd /app
    python init_database.py

    python - <<'"'"'PY'"'"'
import os
import sys
import redis

try:
    redis.Redis.from_url(
        os.getenv("REDIS_URL", "redis://redis:6379/0"),
        socket_connect_timeout=5,
        socket_timeout=5
    ).ping()
except Exception as error:
    print(f"Redis unavailable ({type(error).__name__}); Celery requires a working broker.", file=sys.stderr)
    sys.exit(1)

print("Redis connected")
PY

    exec "$@"
' -- "$@"
