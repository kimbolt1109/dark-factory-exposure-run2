#!/bin/bash
# usage: repab.sh   -- interleaved A/B: accepted stage-3 image (heavy3) and stage-4 revision (heavy4), 3 rounds, host load noted before each
IMG4=$1
export MSYS_NO_PATHCONV=1
run() { docker run --rm --name vrp-ab --network container:$1 -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I "${@:2}" 2>&1 | grep -E "HEAVY|import \(max|export  |plan 1000|^  FAIL|profile"; }
load() { powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average'; }
for i in 1 2 3; do
  for who in s3 s4; do
    if [ $who = s3 ]; then IMG=exposure-s3:4b9769a0; S=/v/stage-3/heavy3.py; else IMG=$IMG4; S=/v/stage-4/heavy4.py; fi
    docker rm -f ab-$who >/dev/null 2>&1
    docker run -d --name ab-$who --cpus 2 --memory 3g --network none -e PORT=8080 $IMG >/dev/null; sleep 5
    for prof in typical adversarial; do
      echo "##### round $i $who $prof load: $(load)"
      run ab-$who $S --base http://127.0.0.1:8080 --profile $prof --out /out/ab-$who.json
    done
    docker rm -f ab-$who >/dev/null
  done
done
echo ALLDONE
