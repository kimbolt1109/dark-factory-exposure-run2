#!/bin/bash
# usage: rep3.sh IMAGE NAME   -- three repeats of the stage-3 volume runs against one image, host load noted; STRAT env selects PLANNER_STRATEGY
IMG=$1; NAME=$2
export MSYS_NO_PATHCONV=1
docker rm -f $NAME >/dev/null 2>&1
docker run -d --name $NAME --cpus 2 --memory 3g --network none -e PORT=8080 ${STRAT:+-e PLANNER_STRATEGY=$STRAT} $IMG >/dev/null
sleep 5
run() { docker run --rm --name vrp-$NAME --network container:$NAME -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' "$1" python -I "${@:2}" 2>&1 | grep -E "HEAVY|^  export|import \(max|plan 1000|as_of|profile|FAIL|exposures|summary|GET"; }
for i in 1 2 3; do
  echo "##### repeat $i load: $(powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average')"
  echo "== stage-3 typical"; run python:3.12-slim /v/stage-3/heavy3.py --base http://127.0.0.1:8080 --profile typical --out /out/r3-$NAME-t.json
  echo "== stage-3 adversarial"; run python:3.12-slim /v/stage-3/heavy3.py --base http://127.0.0.1:8080 --profile adversarial --out /out/r3-$NAME-a.json
done
docker rm -f $NAME >/dev/null
echo ALLDONE
