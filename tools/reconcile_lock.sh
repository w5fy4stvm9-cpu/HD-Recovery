#!/usr/bin/env bash
# Reconcile engine/packages.lock with the packages the payload actually carries.
#
# The mirror moves. When it serves a newer build of a package this payload pins, the build used to
# stop, and the only thing wrong was that upstream had rebuilt a library: nghttp2 1.71 became
# 1.72, nghttp3 1.19 became 1.20, ngtcp2 1.26-3 became 1.27, and two jobs failed on it in one day.
# Stopping there is wrong, and so is dropping the check: the lock has to keep describing what
# ships. So a newer version is accepted, printed, and written back to the lock in the same run.
#
# What still stops the run, because each of these means something is actually wrong:
#   * a pinned package the payload no longer carries at all;
#   * a version that goes backwards;
#   * a package that owns a shipped DLL and is not pinned at all;
#   * a lock that is missing or empty.
#
# Versions are the only thing this file pins. Hashes are checked where they exist, in the release
# manifest and its signature, and this script does not touch them.
#
# Usage: tools/reconcile_lock.sh <lock> <owners.sorted> [--write] [--report PATH]
#   --report PATH: write "name old new" for every package the mirror moved, so the release notes
#   can name what moved without anyone reading this log.
#   exit 0: the payload matches the lock, or every difference was a newer version of a pinned
#           package and (with --write) the lock now says so.
#   exit 1: a hard failure, named on stderr and in the log.
set -euo pipefail

lock=${1:?usage: reconcile_lock.sh <lock> <owners.sorted> [--write]}
owners=${2:?usage: reconcile_lock.sh <lock> <owners.sorted> [--write]}
write=no
report=''
while [ $# -gt 2 ]; do
  case "$3" in
    --write) write=yes; shift ;;
    --report) report=${4:-}; shift 2 ;;
    *) shift ;;
  esac
done
[ -n "$report" ] && : > "$report"

if [ ! -s "$lock" ]; then
  echo "FAILED: $lock is missing or empty." >&2
  echo "Pin exactly the set the payload carries; it is the input the payload is allowed to depend on." >&2
  exit 1
fi
if [ ! -s "$owners" ]; then
  echo "FAILED: no packages were traced from the payload, so there is nothing to reconcile against." >&2
  exit 1
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# The checkout may hand the lock over with CRLF; the traced list is written with LF.
tr -d '\r' < "$lock" | sed '/^[[:space:]]*$/d' > "$work/lock"
sort -o "$work/lock" "$work/lock"
tr -d '\r' < "$owners" | sed '/^[[:space:]]*$/d' | sort -u > "$work/owners"
if [ ! -s "$work/lock" ]; then
  echo "FAILED: $lock is missing or empty." >&2
  echo "Pin exactly the set the payload carries; it is the input the payload is allowed to depend on." >&2
  exit 1
fi
if [ ! -s "$work/owners" ]; then
  echo "FAILED: nothing to reconcile: no packages were traced from the payload." >&2
  exit 1
fi
: > "$work/accepted"
status=0

# A package that owns a shipped DLL and is not pinned is a payload the lock does not describe.
while read -r name version; do
  [ -n "$name" ] || continue
  if ! awk -v n="$name" '$1==n{f=1} END{exit f?0:1}' "$work/lock"; then
    echo "FAILED: $name $version owns a shipped DLL and is not in the lock." >&2
    status=1
  fi
done < "$work/owners"

while read -r name pinned; do
  [ -n "$name" ] || continue
  got=$(awk -v n="$name" '$1==n{print $2; exit}' "$work/owners")
  if [ -z "$got" ]; then
    echo "FAILED: the lock pins $name $pinned and the payload no longer carries it." >&2
    status=1
    continue
  fi
  [ "$got" = "$pinned" ] && continue
  newest=$(printf '%s\n%s\n' "$pinned" "$got" | sort -V | tail -1)
  if [ "$newest" = "$got" ]; then
    echo "the mirror serves $name $got where the lock pins $pinned: accepted and recorded."
    echo "$name $got" >> "$work/accepted"
    [ -n "$report" ] && echo "$name $pinned $got" >> "$report"
  else
    echo "FAILED: $name goes backwards: the lock pins $pinned and the payload carries $got." >&2
    status=1
  fi
done < "$work/lock"

if [ "$status" -ne 0 ]; then
  echo "FAILED: the payload does not match the lock, and this is not a mirror update." >&2
  echo "Do not refresh the package database to make this pass: that is how two builds diverged." >&2
  exit 1
fi

if [ -s "$work/accepted" ]; then
  if [ "$write" = yes ]; then
    awk -v rec="$work/accepted" '
      BEGIN { while ((getline line < rec) > 0) { split(line, a, " "); moved[a[1]] = a[2] } }
      { if ($1 in moved) print $1, moved[$1]; else print $1, $2 }
    ' "$work/lock" | sort > "$work/lock.new"
    tr -d '\r' < "$work/lock.new" > "$lock"
    echo "--- the lock now pins:"
    cat "$lock"
    echo "LOCK_CHANGED=yes" >> "${GITHUB_ENV:-/dev/null}"
  else
    echo "--- the lock would now pin:"
    awk -v rec="$work/accepted" '
      BEGIN { while ((getline line < rec) > 0) { split(line, a, " "); moved[a[1]] = a[2] } }
      { if ($1 in moved) print $1, moved[$1]; else print $1, $2 }
    ' "$work/lock" | sort
  fi
else
  echo "the payload matches engine/packages.lock exactly."
fi
