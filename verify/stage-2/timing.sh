#!/bin/bash
# usage: timing.sh IMAGE NAME "EXTRA heavy.py args"
IMG=$1; NAME=$2; EXTRA=$3; SCRIPT=${4:-/v/stage-1/heavy.py}
export MSYS_NO_PATHCONV=1
docker rm -f $NAME >/dev/null 2>&1
docker run -d --name $NAME --cpus 2 --memory 3g --network none -e PORT=8080 ${STRAT:+-e PLANNER_STRATEGY=$STRAT} $IMG >/dev/null
sleep 5
for prof in adversarial typical; do
  docker run --rm --network container:$NAME -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I $SCRIPT --base http://127.0.0.1:8080 --profile $prof --out /out/t-$NAME-$prof.json $EXTRA 2>&1 | grep -E "plan|export|import|HEAVY|FAIL" 
done
docker rm -f $NAME >/dev/null
