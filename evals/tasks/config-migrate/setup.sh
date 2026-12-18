#!/usr/bin/env bash
set -e
cat > config.ini <<'EOF'
; main config
[server]
host = 0.0.0.0
port = 8080
debug = Yes
allowed_hosts_list = a.com, b.com, ,c.com

# database
[database]
url = postgres://u:p@db:5432/app
pool = 10
ssl = FALSE
replicas_list =
timeout = 3.5
EOF
