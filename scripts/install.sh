#!/bin/sh
# Private, architecture-specific runtime; no system Python or Homebrew required.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
RUNTIME="$ROOT/.relay-runtime"
VERSION=0.13.13
case "$(uname -s)" in
  Darwin)
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || printf 0)" = 1 ]; then
      TARGET=aarch64-apple-darwin
    elif [ "$(uname -m)" = x86_64 ]; then
      TARGET=x86_64-apple-darwin
    else
      echo "Unsupported macOS architecture." >&2; exit 1
    fi
    OS_MAJOR=$(sw_vers -productVersion | cut -d. -f1)
    if [ "$OS_MAJOR" -lt 13 ]; then
      echo "The full desktop app requires macOS 13 or newer." >&2; exit 1
    fi
    ;;
  Linux)
    case "$(uname -m)" in
      aarch64|arm64) TARGET=aarch64-unknown-linux-gnu ;;
      x86_64) TARGET=x86_64-unknown-linux-gnu ;;
      *) echo "Unsupported Linux architecture." >&2; exit 1 ;;
    esac
    ;;
  *) echo "Use the Windows PowerShell installer on Windows." >&2; exit 1 ;;
esac
case "$TARGET" in
  aarch64-apple-darwin) EXPECTED=9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5 ;;
  x86_64-apple-darwin) EXPECTED=3d03adbdd9f943190a6cc21042396d084f5389a2f2fdeea947616ed8f39d90f5 ;;
  aarch64-unknown-linux-gnu) EXPECTED=0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e ;;
  x86_64-unknown-linux-gnu) EXPECTED=f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9 ;;
esac
mkdir -p "$RUNTIME/tools/$VERSION/$TARGET" "$RUNTIME/python" "$RUNTIME/cache"
UV="$RUNTIME/tools/$VERSION/$TARGET/uv"
if [ ! -x "$UV" ]; then
  TMP=$(mktemp -d "$RUNTIME/.download.XXXXXXXX")
  trap 'rm -rf "$TMP"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  echo "Relay preparation: downloading the pinned runtime manager for $TARGET." >&2
  echo "The download is checked against its published SHA-256 before execution." >&2
  curl --fail --location --progress-bar --show-error --retry 3 --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 600 -o "$TMP/uv.tar.gz" "https://github.com/astral-sh/uv/releases/download/$VERSION/uv-$TARGET.tar.gz"
  if command -v shasum >/dev/null 2>&1; then
    ACTUAL=$(shasum -a 256 "$TMP/uv.tar.gz" | cut -d' ' -f1)
  else
    ACTUAL=$(sha256sum "$TMP/uv.tar.gz" | cut -d' ' -f1)
  fi
  if [ "$ACTUAL" != "$EXPECTED" ]; then echo "Runtime download checksum mismatch; refusing to execute. No runtime was installed." >&2; exit 1; fi
  echo "Runtime archive checksum verified." >&2
  tar -xOf "$TMP/uv.tar.gz" "uv-$TARGET/uv" > "$TMP/uv"
  chmod 755 "$TMP/uv"
  mv -f "$TMP/uv" "$UV"
  rm -rf "$TMP"
  trap - EXIT INT TERM
fi
export UV_PYTHON_INSTALL_DIR="$RUNTIME/python"
export UV_CACHE_DIR="$RUNTIME/cache"
export UV_PYTHON_BIN_DIR="$RUNTIME/bin"
export UV_NO_CONFIG=1
export UV_PYTHON_INSTALL_BIN=0
export UV_NO_PROGRESS=1
# No shell-profile modifications, global installs, or executable links.
echo "Preparing private Python 3.12 inside this repository; no global Python changes." >&2
"$UV" python install 3.12 --no-bin >&2
PY=$("$UV" python find --managed-python --system 3.12)
case "$PY" in "$RUNTIME/python/"*) ;; *) echo "Private interpreter path validation failed." >&2; exit 1 ;; esac
"$PY" -c 'import sys; assert sys.version_info[:2]==(3,12)' >&2
if [ "${1:-}" = "--runtime-only" ]; then
  printf '%s\n' "$PY"
  exit 0
fi
cd "$ROOT"
exec "$PY" scripts/install.py "$@"
