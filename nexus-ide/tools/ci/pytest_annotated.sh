#!/usr/bin/env bash
# Run pytest through uv and publish the useful failure lines as check-run
# annotations. Raw job logs require authentication on this repository, and a
# failing test that leaves no trace is not actionable. Preserve the exit code.
set +e
uv run pytest "$@" > pytest.log 2>&1
status=$?
tail -60 pytest.log
if [ "$status" -ne 0 ]; then
  grep -E '^(FAILED|ERROR)|AssertionError|^E   ' pytest.log | tail -25 | while IFS= read -r line; do
    echo "::error title=Pytest::$line"
  done
fi
exit "$status"
