set -eu
export PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 REQUIRE_TWO_SUBNETS=1
runstage() { name=$1; shift; f=/tmp/d4-full-$name.log; "$@" >"$f" 2>&1 || { tail -c 1180 "$f"; exit 1; }; echo "$name PASS lines $(grep -c ^PASS "$f")"; }
runstage integration make -s test-integration
runstage sanitize make -s test-sanitize
runstage webkit bash /tmp/ps5webkit.K2QUsu/local.sh tests/verify_webkit.py
runstage reliability make -s test-reliability
