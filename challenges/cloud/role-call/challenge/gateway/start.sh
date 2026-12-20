#!/bin/sh
set -eu

# Floci runs its ready.d seed after the API is listening. Do not accept
# player traffic until that seed has completed, otherwise a fast team can
# hit an empty bucket and conclude the instance is broken.
i=0
until wget -qO- http://floci:4566/_floci/init 2>/dev/null \
    | grep -q '"ready"[[:space:]]*:[[:space:]]*true'; do
  i=$((i + 1))
  if [ "$i" -gt 180 ]; then
    echo "floci did not become ready" >&2
    exit 1
  fi
  sleep 1
done

exec nginx -g 'daemon off;'
