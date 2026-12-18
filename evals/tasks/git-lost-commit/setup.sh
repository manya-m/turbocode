#!/usr/bin/env bash
set -e
git init -q -b main && git config user.email t@t && git config user.name t
echo "# app" > README.md && git add . && git commit -qm "Initial commit"
printf 'def feature():\n    return 42\n' > feature.py && git add . && git commit -qm "Add feature module"
git reset -q --hard HEAD~1
echo "# app v2" > README.md && git commit -qam "Update readme"
