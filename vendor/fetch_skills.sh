#!/usr/bin/env bash
# Preuzima skillove iz vendor/skills.lock TAČNO na zaključani commit.
# Upotreba: vendor/fetch_skills.sh [odredište]   (default: vendor/plugins)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
dest="${1:-$here/plugins}"
mkdir -p "$dest"

grep -vE '^\s*(#|$)' "$here/skills.lock" | while read -r name repo commit; do
  target="$dest/$name"
  rm -rf "$target"
  git init -q "$target"
  git -C "$target" remote add origin "$repo"
  git -C "$target" fetch -q --depth 1 origin "$commit"
  git -C "$target" checkout -q FETCH_HEAD
  actual="$(git -C "$target" rev-parse HEAD)"
  if [ "$actual" != "$commit" ]; then
    echo "GREŠKA: $name je na $actual, očekivano $commit" >&2
    exit 1
  fi
  # Ne trebaju nam za rad: testovi, slike za README, instalacioni skripti, git historija
  rm -rf "$target/.git" "$target/tests" "$target/screenshots" "$target/.github" \
         "$target/install.sh" "$target/install.ps1"
  echo "OK  $name @ ${commit:0:12}"
done
