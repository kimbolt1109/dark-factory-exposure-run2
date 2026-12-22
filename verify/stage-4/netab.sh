#!/bin/bash
# usage: netab.sh IMG NADV -- the same image with the default planner (net) and with PLANNER_STRATEGY=reference, loaded at the same moment (adversarial, NADV advisories: ~38k open exposures at 125, under net's 40,000 bound), 2 rounds
IMG=$1; NADV=${2:-125}
export MSYS_NO_PATHCONV=1
for i in 1 2; do
  docker rm -f nab-net nab-ref >/dev/null 2>&1
  docker run -d --name nab-net --cpus 1 --memory 3g --network none -e PORT=8080 $IMG >/dev/null
  docker run -d --name nab-ref --cpus 1 --memory 3g --network none -e PORT=8080 -e PLANNER_STRATEGY=reference $IMG >/dev/null
  sleep 6
  echo "##### round $i load: $(powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average')"
  for w in net ref; do
    docker run --rm --name vnab-$w --network container:nab-$w -e HEAVY4_NADV=$NADV -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I /v/stage-4/heavy4.py --base http://127.0.0.1:8080 --profile adversarial --out /out/nab-$w.json > /c/bw/verify-work/nab-$w-$i.txt 2>&1 &
  done
  wait
  docker rm -f nab-net nab-ref >/dev/null
done
echo ALLDONE
