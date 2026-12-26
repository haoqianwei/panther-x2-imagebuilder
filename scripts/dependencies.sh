#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -eu
sudo apt-get update
sudo apt-get install -y build-essential clang flex bison g++ gawk gcc-multilib \
    g++-multilib gettext git libncurses-dev libssl-dev libgnutls28-dev \
    python3 python3-dev python3-setuptools python3-pyelftools \
    python3-pycryptodome python3-requests rsync swig unzip zlib1g-dev file \
    wget curl jq time libelf-dev libtool pkg-config libfuse-dev liblzma-dev \
    libzstd-dev dosfstools mtools u-boot-tools e2fsprogs xz-utils zstd
