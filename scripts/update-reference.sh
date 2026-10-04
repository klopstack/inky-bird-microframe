#!/usr/bin/env bash
# Clone or refresh the untracked reference repositories under reference/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REF="$ROOT/reference"
SNAP="$REF/SNAPSHOT.md"

declare -A REPOS=(
  [inky]="https://github.com/pimoroni/inky"
  [inky-bird-frame]="https://github.com/veteranbv/inky-bird-frame"
  [el133-pico-driver]="https://github.com/dmellok/el133-pico-driver"
  [esp32-el133]="https://github.com/bortsov5/EL133UF1-13.3inch_e-Paper_E-esp32"
  [avianvisitors]="https://github.com/Twarner491/AvianVisitors"
)

mkdir -p "$REF"
{
  echo "# Reference snapshot — $(date -Is)"
  echo
} > "$SNAP"

for name in "${!REPOS[@]}"; do
  dir="$REF/$name"
  if [[ -d "$dir/.git" ]]; then
    git -C "$dir" fetch --depth 1 origin
    git -C "$dir" reset --hard origin/HEAD
  else
    rm -rf "$dir"
    git clone --quiet --depth 1 "${REPOS[$name]}" "$dir"
  fi
  sha="$(git -C "$dir" rev-parse HEAD)"
  desc="$sha ${REPOS[$name]}"
  printf -- '- `%s` @ %s\n' "$name" "$desc" >> "$SNAP"
done

sort -o "$SNAP" "$SNAP"
echo "snapshot written to $SNAP"
