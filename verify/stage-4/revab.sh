#!/bin/bash
# usage: revab.sh IMG_OLD IMG_NEW ROUNDS PROFILES -- interleaved same-moment A/B of two stage-4 images with heavy4 (default planner), host load noted before each
OLD=$1; NEW=$2; N=${3:-2}; PROFS=${4:-adversarial}
export MSYS_NO_PATHCONV=1
run() { docker run --rm --name vrv-ab --network container:$1 -v 'C:\bw\result\verify:/v:ro' -v 'C:\bw\verify-scratch\ko:/out' python:3.12-slim python -I /v/stage-4/heavy4.py --base http://127.0.0.1:8080 --profile $2 --out /out/rv-$1.json 2>&1 | grep -E "HEAVY|import \(max|export  |plan 1000|^  FAIL|profile|known|max"; }
load() { powershell -NoProfile -Command '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average'; }
for i in $(seq 1 $N); do
  for who in old new; do
    if [ $who = old ]; then IMG=$OLD; else IMG=$NEW; fi
    docker rm -f rv-$who >/dev/null 2>&1
    docker run -d --name rv-$who --cpus 2 --memory 3g --network none -e PORT=8080 $IMG >/dev/null; sleep 5
    for prof in $PROFS; do
      echo "##### round $i $who ($IMG) $prof load: $(load)"
      run rv-$who $prof
    done
    docker rm -f rv-$who >/dev/null
  done
done
echo ALLDONE
