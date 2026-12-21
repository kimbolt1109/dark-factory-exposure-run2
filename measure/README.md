# measure/ (metrics seat)

Measures a stage 1 service's quarterly loss against the starting policy (spec §14), with the
supplied simulator, audit and scoring function imported read only from the supplied test folder.

- `refsvc.py`: the measurement's own in-memory build of the starting policy; passes the supplied audit.
- `reference_run.py`: plays seeds against it in-process; its loss is the start loss of a seed.
- `play.py` / `player_cli.py`: play a seed twice against a URL (audit, timings, plan digest, determinism).
- `orchestrate.py`: per round, fresh seeds (hash of the round name; a round name is used once),
  one container per quarter (2 CPUs, 3 GiB, internal network, no outbound), at most 4 at once,
  table in `results/<round>/table.md`.

Run inside WSL: `/root/venv/bin/python measure/orchestrate.py --round <new name> --seeds 3 --target base=<image> [--target cand=<image> --env cand:KEY=VALUE] --baseline base`.
Nothing here is copied into a service folder.
