#!/bin/bash
# usage: concab.sh IMG4 -- the accepted stage-3 image and the stage-4 revision loaded at the same moment (adversarial), so outside load hits both alike; 2 rounds
IMG4=$1
export MSYS_NO_PATHCONV=1
for i in 1 2; do
  for who in s3 s4; do docker rm -f cab-$who >/dev/null 2>&1; done
  docker run -d --name cab-s3 --cpus 1 --memory 3g --network none -e PORT=8080 exposure-s3:4b9769a0 >/dev/null
  docker run -d --name cab-s4 --cpus 1 --memory 3g --network none -e PORT=8080 $IMG4 >/dev/null
  sleep 6
  echo "##### round $i load: $(powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average')"
  docker run --rm --name vab3 --network container:cab-s3 -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I /v/stage-3/heavy3.py --base http://127.0.0.1:8080 --profile adversarial --out /out/cab3.json > /c/bw/verify-work/cab-s3-$i.txt 2>&1 &
  docker run --rm --name vab4 --network container:cab-s4 -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I /v/stage-4/heavy4.py --base http://127.0.0.1:8080 --profile adversarial --out /out/cab4.json > /c/bw/verify-work/cab-s4-$i.txt 2>&1 &
  wait
  docker rm -f cab-s3 cab-s4 >/dev/null
done
echo ALLDONE
