#!/usr/bin/env bash
set -e
cat > durations.py <<'EOF'
def parse_duration(s):
    raise NotImplementedError
EOF
