# Addendum to VERDICT PASS d6b5310e263db43ef2d46caf01a61a6966c017cb: import after the change (lead's point b)

Verifier, 12:30. Probe: `verify/stage-3/import3.py` (run by a one-shot script against `exposure-s3:d6b5310e`, 2 CPUs, 3 GiB, no network; fresh probe container; restart with `docker restart`, kill with `docker kill` then `docker start`). A quarter with requirements, history, a yank, a freeze, a plan and three keyed answers (a 201, a 409 and a 200) is exported, then each variant is imported into a service reset to another world.

| variant | answer | check |
|---|---|---|
| exact export | 204 | every as_of read, the present, deployments equal the exported state; export of the imported state is the same text byte for byte; keyed answers replay exactly; stale_time uses the imported day |
| reformatted with indent; trailing newline; leading space | 204 | same state as the exported one |
| keys reordered and spaced (digest is over the payload text) | 422 digest mismatch | state left as it was; same as the BLOCK revision |
| payload tampered (digest kept), digest tampered, truncated, doubled, text after the document, payload as a string, extra key, missing digest, digest not a string, payload null, `{}`, `[]`, not JSON, empty body, other format | 422 validation_failed | state of the service left as it was (fingerprint equal before and after) |
| compact head, spaced payload, digest made over that text | 204 | self-consistent; the state equals the exported one; export then import is stable |
| payload text with a duplicated key, digest made over that text | 204 | not an export; the parse (last key wins) is what is imported, export then import is stable, no 5xx |

Restart and kill after the exact import: fingerprint of all reads (as_of 0..top+2, present, deployments), stored answers and stale_time unchanged. Failures: none.

Disclosure: the two self-consistent forged documents (spaced payload, duplicated key) were 422 on the BLOCK revision and are accepted now; the state they produce is the parse of what the document says, never a mixture, and stays stable under export and import. Not a problem for the spec (it names only documents the service exported).
