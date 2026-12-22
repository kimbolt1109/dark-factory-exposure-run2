# Stage 1: a shared counter

Run this from `stage-1/` on a Linux host with Docker. It builds the image and starts the
service on <http://127.0.0.1:8080>. Press Ctrl+C to stop it.

```sh
docker build -t toy-counter-stage-1 . && docker run --rm -p 8080:8080 toy-counter-stage-1
```

- The service listens on `0.0.0.0`, on the port in `PORT` (8080 when unset).
- The counter is kept in memory and starts at 0.
- Endpoints: `GET /health`, `GET /counter`, `POST /counter/increment`, `POST /_test/reset`.
- Dependencies: the Go standard library only (BSD-3-Clause). The build pulls
  `golang:1.26-alpine`; the running image holds just the compiled program.
