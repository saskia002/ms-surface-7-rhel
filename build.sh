#!/usr/bin/env bash
# Public payload only. No private directory, .git, or host devices in the build context.
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -m) == aarch64 ]] || { echo 'A native aarch64 Linux Docker host is required'; exit 1; }
mkdir out
image=registry.fedoraproject.org/fedora:45
stage() {
    local cmd=$1
    shift
    docker run --rm "$@" -v "$PWD/out:/src/out" \
        -v "$PWD/build:/src/build:ro" -v "$PWD/kernel:/src/kernel:ro" \
        -v "$PWD/runtime:/src/runtime:ro" -v "$PWD/tests:/src/tests:ro" \
        -e GITHUB_RUN_NUMBER -e GITHUB_RUN_ATTEMPT -w /src "$image" bash -ec "$cmd"
}
time stage 'time bash build/kernel.sh && time bash build/iptsd.sh'
time stage 'bash build/rootfs.sh' --cap-add=SYS_ADMIN --security-opt apparmor=unconfined
time stage 'bash build/disk.sh'
