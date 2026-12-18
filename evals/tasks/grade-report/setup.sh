#!/usr/bin/env bash
set -e
cat > grades.csv <<'EOF'
name,math,physics,chemistry
alice smith,90,85,
BOB JONES,70,,80
carol white,,,
dave o'neil,88,92,79
eve adams,85,85,85
frank lee,,60,
EOF
