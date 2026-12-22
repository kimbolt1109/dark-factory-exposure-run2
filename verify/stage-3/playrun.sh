#!/bin/bash
# usage: playrun.sh IMAGE NAME PROFILE SEED [days] -- one service container (2 CPUs, 3 GiB, published port), one ${PLAYPY:-play3.py} quarter against it
IMG=$1; NAME=$2; PROF=$3; SEED=$4; DAYS=${5:-default}
export MSYS_NO_PATHCONV=1
OUT='C:\bw\verify-scratch\play'; mkdir -p /c/bw/verify-scratch/play
docker rm -f $NAME >/dev/null 2>&1
docker run -d --name $NAME --cpus 2 --memory 3g -p 127.0.0.1:0:8080 -e PORT=8080 ${STRAT:+-e PLANNER_STRATEGY=$STRAT} $IMG >/dev/null
PORT=$(docker port $NAME 8080/tcp | head -1 | sed 's/.*://')
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:$PORT/health && break; sleep 1; done
echo "## $NAME $PROF seed $SEED port $PORT load $(powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average')"
python -I C:/bw/result/verify/stage-3/${PLAYPY:-play3.py} --base http://127.0.0.1:$PORT --profile $PROF --seed $SEED --days $DAYS --out "$OUT/$NAME-${PROF//:/_}-$SEED.json" --plans "$OUT/$NAME-${PROF//:/_}-$SEED.plans.json"
echo "rc=$?"
docker rm -f $NAME >/dev/null
