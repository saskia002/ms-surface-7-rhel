#!/usr/bin/env bash
set -euo pipefail
case "$1" in
    linux) repo=ProgrammerIn-wonderland/ELLX-Kernel
           commit=557ed1f34df3fe9abe544955d672da28898b1311 ;;
    iptsd) repo=alex-lentz/iptsd
           commit=3663e96e758145801c3cb1ce7c72f362d0d4a5f5 ;;
    *) exit 2 ;;
esac
test ! -e "work/$1"
git init -q "work/$1"
git -C "work/$1" fetch --no-tags --depth=1 "https://github.com/$repo.git" "$commit"
git -C "work/$1" checkout --detach "$commit"
test "$(git -C "work/$1" rev-parse HEAD)" = "$commit"
