#!/bin/bash
# usage: rep2.sh IMAGE NAME [candidate]   -- three repeats of the volume runs against one image, host load noted
IMG=$1; NAME=$2; CAND=$3
export MSYS_NO_PATHCONV=1
docker rm -f $NAME >/dev/null 2>&1
docker run -d --name $NAME --cpus 2 --memory 3g --network none -e PORT=8080 ${STRAT:+-e PLANNER_STRATEGY=$STRAT} $IMG >/dev/null
sleep 5
run() { docker run --rm --network container:$NAME -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I "$@" 2>&1 | grep -E "HEAVY|^  export|import \(max|plan 1000|profile|FAIL"; }
for i in 1 2 3; do
  echo "##### repeat $i load: $(powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average')"
  echo "== plain adversarial"; run /v/stage-1/heavy.py --base http://127.0.0.1:8080 --profile adversarial --out /out/r-$NAME-pa.json --strip-plain $CAND
  echo "== four-eco adversarial"; run /v/stage-2/heavy2.py --base http://127.0.0.1:8080 --profile adversarial --out /out/r-$NAME-fa.json $CAND
  echo "== plain typical"; run /v/stage-1/heavy.py --base http://127.0.0.1:8080 --profile typical --out /out/r-$NAME-pt.json --strip-plain $CAND
done
docker rm -f $NAME >/dev/null
echo ALLDONE
