set -eu
bash /tmp/d4-full.sh
bash /tmp/d4-asan.sh > /tmp/d4-full-pad.log 2>&1 || { tail -c 735 /tmp/d4-full-pad.log; exit 1; }
echo "pad PASS lines $(grep -c ^PASS /tmp/d4-full-pad.log)"
