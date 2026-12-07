#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Kbuild uses ordinary make assignments, which override environment values.
# Command-line variables propagate through recursive make via MAKEFLAGS.
rk_make() {
    : "${SRC:?}" "${OUT:?}" "${CLANG:?}" "${RUSTC:?}" "${RUSTDOC:?}" "${BINDGEN:?}" "${PAHOLE:?}"
    command make -C "$SRC" O="$OUT" ARCH=arm64 LLVM="$CLANG/bin/" LLVM_IAS=1 \
        RUSTC="$RUSTC" RUSTDOC="$RUSTDOC" BINDGEN="$BINDGEN" PAHOLE="$PAHOLE" "$@"
}
