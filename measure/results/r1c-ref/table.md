# MEASURE round r1c-ref

Loss: lower is better. Score: supplied `quarter_score` against the starting policy's loss on the same seed (the measurement's own reference build). 'change' = target loss minus baseline loss, same seed.

## Profile default

| seed | start loss (ref build) | base loss | base score | base audit/det | change vs base |
|---|---|---|---|---|---|
| 199360875 | 73,534,202 | blocked | 0.0 | blocked | None |
| 256930079 | 70,100,526 | blocked | 0.0 | blocked | None |
| 263702882 | 60,117,474 | blocked | 0.0 | blocked | None |
| 293852126 | 93,808,064 | blocked | 0.0 | blocked | None |
| 35474683 | 54,170,039 | blocked | 0.0 | blocked | None |
| 384403561 | 65,507,551 | blocked | 0.0 | blocked | None |
| 64036601 | 65,208,515 | blocked | 0.0 | blocked | None |
| 944693011 | 65,723,780 | blocked | 0.0 | blocked | None |

## Response times (all requests, seconds; first play)

| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |
|---|---|---|---|---|---|---|---|---|---|

## Problems

- base default 263702882: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 384403561: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 199360875: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 35474683: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 64036601: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 256930079: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 944693011: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

- base default 293852126: player failed: n: quarter_score)
    ^^^^^^^^^^^
  File "/t/held.py", line 18, in <module>
    KEY = pathlib.Path(__file__).resolve().parents[3] / \
          ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "/usr/local/lib/python3.12/pathlib.py", line 282, in __getitem__
    raise IndexError(idx)
IndexError: 3

