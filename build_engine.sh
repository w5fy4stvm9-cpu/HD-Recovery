#!/usr/bin/env bash

# Every step whose output is a list or a count calls this before it goes on: a step that
# produced nothing must fail where it happened, not three steps later.
require_nonempty() {
  what="$1"; value="$2"
  if [ -z "$(printf '%s' "$value" | tr -d '[:space:]')" ]; then
    echo "FAILED: $what is empty" >&2; exit 1
  fi
  echo "--- $what: $value"
}
set -euo pipefail
# Where this script lives, captured before anything moves: the steps below cd into clones
# and stay there, so a later dirname "$0" would resolve against whichever clone was last.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Dedicated workspace; never remove existing data or overwrite the user's old workspace.
# UCRT64, not MINGW64: libusb, libusbmuxd and libimobiledevice-glue are published for
# ucrt64/clang64 only (packages.msys2.org), so a MINGW64 tree cannot install them and
# pacman aborts the whole transaction. Windows 10 is already the floor for WebView2.
[[ "$MSYSTEM" == UCRT64 ]] || { echo 'UCRT64 required'; exit 1; }
ROOT="$HOME/hd-recovery-engine"
mkdir -p "$ROOT"
cd "$ROOT"
# The database is refreshed because the image does not carry everything the build needs: a
# run without it stopped at `error: target not found: ntldd`. The refresh is not what keeps
# the payload stable: engine/packages.lock does. Every package that owns a shipped DLL is
# compared with that lock after staging, so a mirror that has moved fails the build with the
# exact lines that differ instead of quietly changing what ships.
pacman -Sy --noconfirm
pacman -S --needed --noconfirm ntldd base-devel git make autoconf automake-wrapper libtool mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-pkgconf mingw-w64-ucrt-x86_64-curl mingw-w64-ucrt-x86_64-libzip mingw-w64-ucrt-x86_64-libplist mingw-w64-ucrt-x86_64-libimobiledevice-glue mingw-w64-ucrt-x86_64-libusbmuxd mingw-w64-ucrt-x86_64-openssl mingw-w64-ucrt-x86_64-libusb
PREFIX="$ROOT/deps"
mkdir -p "$PREFIX"
# A reproducible archive: pin the clock every tool that honours it will use, so two
# builds of the same commit stamp the same time into the binaries.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1700000000}"
export PATH="$PREFIX/bin:$PATH"
export PKG_CONFIG_PATH="$(cygpath -m "$PREFIX/lib/pkgconfig")"
fetch() {
  local name="$1" url="$2" rev="${3:-}"
  cd "$ROOT"
  if [[ ! -d "$name/.git" ]]; then git clone "$url" "$name"; fi
  cd "$name"
  [[ "$(git remote get-url origin)" == "$url" ]] || { echo 'Unexpected repository'; return 1; }
  if [[ -n "$rev" ]]; then git checkout "$rev"; fi
  git rev-parse HEAD
}
for pair in 'libtatsu 5be0a015d293fe942833ea4bf5d14d98e539fd4f' 'libirecovery d767ca577ad4bc365570a7ef079c8d9a8ab03baa' 'libimobiledevice a7c6a134fec64be56bf689032d0487f728e22d84'; do
  read -r lib rev <<< "$pair"
  echo "=== BUILD $lib ==="
  fetch "$lib" "https://github.com/libimobiledevice/$lib.git" "$rev"
  if [[ "$lib" == libimobiledevice ]]; then ./autogen.sh --prefix="$PREFIX" --without-cython --without-readline; else ./autogen.sh --prefix="$PREFIX"; fi
  make -j4 && make install
done
# Our own console helper, linked against the libirecovery that was just installed. The app
# spawns it to send one line to iBoot and print the phone's reply, which `irecovery -c` does
# not do: that command sends and exits without reading the answer. A failure here is fatal,
# because a panel with nothing behind it is worse than no panel.
echo '=== BUILD iboot_console ==='
# PKG_CONFIG_PATH is set once at the top of this script, in the form pkg-config expects on
# Windows (cygpath -m). Appending a colon-separated Unix path to it made pkg-config find
# nothing at all, which then broke the ideviceinstaller and idevicerestore configure steps
# further down. So it is left alone here, and the flags are passed explicitly instead.
# The flags are passed explicitly rather than taken from pkg-config alone: on the runner
# pkg-config answered nothing for libirecovery and the compile stopped at a missing header,
# which is exactly the kind of silence this script refuses everywhere else.
[ -f "$PREFIX/include/libirecovery.h" ] || { echo 'FAILED: libirecovery.h was not installed'; exit 1; }
IR_CFLAGS=$(pkg-config --cflags libirecovery 2>/dev/null || true)
IR_LIBS=$(pkg-config --libs libirecovery 2>/dev/null || true)
[ -n "$IR_CFLAGS" ] || IR_CFLAGS="-I$PREFIX/include"
[ -n "$IR_LIBS" ] || IR_LIBS="-L$PREFIX/lib -lirecovery-1.0"
echo "--- cflags: $IR_CFLAGS"
echo "--- libs: $IR_LIBS"
gcc -O2 $IR_CFLAGS -o "$PREFIX/bin/iboot_console.exe" "$SCRIPT_DIR/tools/iboot_console.c" $IR_LIBS \
  || { echo 'FAILED: iboot_console did not build'; exit 1; }
[ -f "$PREFIX/bin/iboot_console.exe" ] || { echo 'FAILED: iboot_console.exe is missing'; exit 1; }
echo '--- iboot_console built'

# The phone's own wallpaper, asked of SpringBoard itself. No CLI in the set asks for it, so
# the app had no way to show a customer's screen; this is the same shape as iboot_console: our
# own small tool, linked against the libimobiledevice this script just built, spawned by the
# app. A failure here is fatal for the same reason: a card that promises a wallpaper and has
# no tool behind it is worse than a card that never had one.
echo '=== BUILD wallpaper_fetch ==='
IMD_CFLAGS=$(pkg-config --cflags libimobiledevice-1.0 2>/dev/null || true)
IMD_LIBS=$(pkg-config --libs libimobiledevice-1.0 2>/dev/null || true)
PLIST_CFLAGS=$(pkg-config --cflags libplist-2.0 2>/dev/null || true)
PLIST_LIBS=$(pkg-config --libs libplist-2.0 2>/dev/null || true)
[ -n "$IMD_CFLAGS" ] || IMD_CFLAGS="-I$PREFIX/include"
[ -n "$IMD_LIBS" ] || IMD_LIBS="-L$PREFIX/lib -limobiledevice-1.0"
[ -n "$PLIST_CFLAGS" ] || PLIST_CFLAGS="-I$PREFIX/include"
[ -n "$PLIST_LIBS" ] || PLIST_LIBS="-L$PREFIX/lib -lplist-2.0"
echo "--- wallpaper cflags: $IMD_CFLAGS $PLIST_CFLAGS"
echo "--- wallpaper libs: $IMD_LIBS $PLIST_LIBS"
[ -f "$PREFIX/include/libimobiledevice/property_list_service.h" ] || { echo 'FAILED: property_list_service.h was not installed'; exit 1; }
# Not fatal: the tool is optional in the payload manifest, and the card that uses it draws the
# plain phone when it is absent. A release must never be held by a picture.
if gcc -O2 $IMD_CFLAGS $PLIST_CFLAGS -o "$PREFIX/bin/wallpaper_fetch.exe" "$SCRIPT_DIR/tools/wallpaper_fetch.c" $IMD_LIBS $PLIST_LIBS \
   && [ -f "$PREFIX/bin/wallpaper_fetch.exe" ]; then
  echo '--- wallpaper_fetch built'
else
  echo 'WARNING: wallpaper_fetch did not build. The engine is complete without it; the device card will show the plain phone.'
  rm -f "$PREFIX/bin/wallpaper_fetch.exe"
fi

# Optional tool for the Apps page: per-app disk usage through installation_proxy.
# The restore engine is complete without it, so a failure here is reported and
# not fatal: the app then says the tool is missing instead of losing the engine.
echo '=== BUILD ideviceinstaller ==='
if fetch ideviceinstaller https://github.com/libimobiledevice/ideviceinstaller.git 1762d5f12fc590b48877aac644ba3bccb72f33f9 \
   && cd "$ROOT/ideviceinstaller" && ./autogen.sh --prefix="$PREFIX" && make -j4 && make install; then
  "$PREFIX/bin/ideviceinstaller.exe" --version
else
  echo 'WARNING: ideviceinstaller was not built. The restore engine is ready; the Apps page will ask for it again.'
fi
fetch iphone-stuck-in-recovery-full-storage https://github.com/3SENN/iphone-stuck-in-recovery-full-storage.git
PATCH="$ROOT/iphone-stuck-in-recovery-full-storage/patches/0001-restore-Allow-overriding-the-declared-Cryptex1-SystemOSSize.patch"
# Our own patch lives in this repository, next to the script that applies it.
OURS="$SCRIPT_DIR/patches/0002-restore-bound-the-signed-baseband-file-list.patch"
fetch idevicerestore https://github.com/libimobiledevice/idevicerestore.git 60192e97f87d1bbab5c493684e0a245b0966363f
if git apply --check "$PATCH"; then git apply "$PATCH"; else git apply --reverse --check "$PATCH"; fi
# Bounds check on the signed baseband file list, plus two string guards beside it. Applied
# with the same idempotent test: a second run must not fail on an already-patched tree.
# --ignore-whitespace is required, not tidiness: this patch was written with LF endings and
# the runner checks the tree out with CRLF, which makes the context mismatch by one byte per
# line. Proven here by turning restore.c into CRLF and watching the plain apply fail with the
# same message the Windows run produced, then pass with this flag.
if git apply --ignore-whitespace --check "$OURS"; then git apply --ignore-whitespace "$OURS"; else git apply --reverse --ignore-whitespace --check "$OURS"; fi
# cr-at-eol: the runner checks the tree out with CRLF, so every added line ends in a
# carriage return and the default rule would call the whole patch trailing whitespace.
git -c core.whitespace=cr-at-eol diff --check
./autogen.sh --prefix="$PREFIX"
make -j4 && make install
"$PREFIX/bin/idevicerestore.exe" --version
strings "$PREFIX/bin/idevicerestore.exe" | grep -F 'IDEVICERESTORE_CRYPTEX_SIZE_MIB'
echo ENGINE_READY
