"""HTTP side of the stage 1 probes. Stdlib only.

Usage: python - <probe> <host> <port>   (prints one JSON result line)
"""
import json
import socket
import sys
import threading
import time

HOST = "127.0.0.1"
PORT = 8080
problems = []
notes = []
slowest = {"request": 0.0, "reset": 0.0}
lock = threading.Lock()


def bad(text):
    with lock:
        if len(problems) < 25:
            problems.append(text)


class Conn:
    def __init__(self, port=None, timeout=12):
        self.sock = socket.create_connection((HOST, port or PORT), timeout=timeout)
        self.buf = b""

    def close(self):
        self.sock.close()

    def _more(self):
        chunk = self.sock.recv(65536)
        if not chunk:
            raise ConnectionError("connection closed early")
        self.buf += chunk

    def _line(self):
        while b"\r\n" not in self.buf:
            self._more()
        line, self.buf = self.buf.split(b"\r\n", 1)
        return line.decode("latin-1")

    def _take(self, n):
        while len(self.buf) < n:
            self._more()
        data, self.buf = self.buf[:n], self.buf[n:]
        return data

    def read(self):
        status = int(self._line().split()[1])
        headers = {}
        while True:
            line = self._line()
            if not line:
                break
            key, _, value = line.partition(":")
            headers[key.strip().lower()] = value.strip()
        if status == 100:
            return self.read()
        body = b""
        if status in (204, 304):
            pass
        elif headers.get("transfer-encoding", "").lower() == "chunked":
            while True:
                size = int(self._line().split(";")[0], 16)
                if size == 0:
                    while self._line():
                        pass
                    break
                body += self._take(size)
                self._take(2)
        elif "content-length" in headers:
            body = self._take(int(headers["content-length"]))
        else:
            try:
                while True:
                    self._more()
            except ConnectionError:
                pass
            body, self.buf = self.buf, b""
        return status, headers, body

    def send(self, method, path, headers=(), body=b"", length=True):
        lines = [f"{method} {path} HTTP/1.1", f"Host: {HOST}:{PORT}"]
        lines += [f"{k}: {v}" for k, v in headers]
        if length is True and (body or method == "POST"):
            lines.append(f"Content-Length: {len(body)}")
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode() + body)


def call(method, path, headers=(), body=b"", length=True, conn=None):
    start = time.monotonic()
    own = conn is None
    c = conn or Conn()
    try:
        c.send(method, path, headers, body, length)
        status, hdrs, data = c.read()
    finally:
        if own:
            c.close()
    took = time.monotonic() - start
    kind = "reset" if path == "/_test/reset" else "request"
    with lock:
        slowest[kind] = max(slowest[kind], took)
    return status, hdrs, data


def value_of(answer, where):
    status, _, data = answer
    if status != 200:
        bad(f"{where}: expected 200, got {status} {data[:200]!r}")
        return None
    try:
        obj = json.loads(data)
        v = obj["value"]
    except Exception:
        bad(f"{where}: body is not {{\"value\":n}}: {data[:200]!r}")
        return None
    if type(v) is not int or set(obj) != {"value"}:
        bad(f"{where}: expected only an integer value, got {data[:200]!r}")
        return None
    return v


def expect(where, got, want):
    if got != want:
        bad(f"{where}: expected {want!r}, got {got!r}")


def read(conn=None):
    return value_of(call("GET", "/counter", conn=conn), "GET /counter")


def inc(headers=(), body=b"", length=True, conn=None):
    return value_of(call("POST", "/counter/increment", headers, body, length, conn), "increment")


def reset(n=None, raw=None, ctype="application/json", conn=None):
    body = raw if raw is not None else json.dumps({"value": n}, separators=(",", ":")).encode()
    status, hdrs, data = call("POST", "/_test/reset", [("Content-Type", ctype)], body, conn=conn)
    if status != 204 or data:
        bad(f"reset {body!r}: expected 204 with empty body, got {status} {data[:200]!r}")
    return status, hdrs, data


def health():
    status, hdrs, data = call("GET", "/health")
    try:
        obj = json.loads(data)
    except Exception:
        obj = None
    if status != 200 or obj != {"status": "ok"}:
        bad(f"GET /health: expected 200 {{\"status\":\"ok\"}}, got {status} {data[:200]!r}")
    return status, hdrs, data


def parallel(n, fn):
    def run(i):
        try:
            fn(i)
        except Exception as exc:
            bad(f"client {i}: {type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def wait_healthy():
    end = time.monotonic() + 60
    while True:
        try:
            if call("GET", "/health")[0] == 200:
                break
        except OSError:
            pass
        if time.monotonic() > end:
            bad("not healthy within 60 s")
            break
        time.sleep(0.05)
    slowest["request"] = 0.0


def first_read():
    expect("first read after start", read(), 0)


def first_inc():
    expect("first increment after start", inc(), 1)


def seed7():
    reset(7)
    expect("read after seed", read(), 7)


def closed_8080():
    try:
        Conn(port=8080, timeout=3).close()
        bad("port 8080 is still open although PORT names another port")
    except OSError:
        pass


def L7():
    reset(1000000)

    def work(i):
        for _ in range(5):
            read()
            inc()
            health()
            if i % 10 == 0:
                reset(1000000)

    parallel(100, work)
    held = Conn()
    call("GET", "/health", conn=held)
    silent = Conn()
    try:
        health()
        read()
        inc()
        reset(3)
    except OSError as exc:
        bad(f"request while other connections are open failed: {type(exc).__name__}: {exc}")
    finally:
        held.close()
        silent.close()


def L9():
    health()
    reset(1)
    expect("read", read(), 1)
    expect("increment", inc(), 2)


def L10():
    for method, path in (("GET", "/health"), ("GET", "/counter"), ("POST", "/counter/increment")):
        ctype = call(method, path)[1].get("content-type", "")
        parts = [p.strip().lower() for p in ctype.split(";") if p.strip()]
        ok = parts[:1] == ["application/json"] and all(
            p.replace('"', "") == "charset=utf-8" for p in parts[1:])
        notes.append(f"{method} {path}: {ctype}")
        if not ok:
            bad(f"{method} {path}: Content-Type is {ctype!r}")


def L11():
    reset(5)
    for _ in range(3):
        health()
    expect("value after health calls", read(), 5)


def L12():
    reset(42)
    for _ in range(20):
        expect("repeated read", read(), 42)


def L13():
    reset(5)
    expect("increment from 5", inc(), 6)
    reset(1000000)
    expect("first increment past cap", inc(), 1000001)
    expect("second increment past cap", inc(), 1000002)


def L14():
    reset(3)
    c = Conn()
    c.send("POST", "/_test/reset", [("Content-Type", "application/json")], b'{"value":7}')
    status, hdrs, data = c.read()
    expect("reset status", status, 204)
    c.sock.settimeout(0.5)
    extra = c.buf
    try:
        extra += c.sock.recv(100)
    except OSError:
        pass
    expect("bytes after the 204 headers", extra, b"")
    if hdrs.get("content-length", "0") != "0" or "transfer-encoding" in hdrs:
        bad(f"204 announces a body: {hdrs}")
    c.close()
    expect("read after reset", read(), 7)


def L15():
    start = 100
    reset(start)
    seen = []

    def work(i):
        for _ in range(10):
            v = inc([("User-Agent", f"client-{i}"), ("Cookie", f"who={i}")])
            with lock:
                seen.append(v)

    parallel(100, work)
    values = sorted(v for v in seen if v is not None)
    if values != list(range(start + 1, start + 1001)):
        bad(f"1000 concurrent increments from {start}: got {len(values)} values, "
            f"{len(set(values))} distinct, range {values[:1]}..{values[-1:]}")
    expect("read after concurrent increments", read(), start + 1000)


def L16():
    reset(7)
    expect("first", inc(), 8)
    expect("second", inc(), 9)
    expect("read", read(), 9)


def L17():
    json_type = [("Content-Type", "application/json")]
    form_type = [("Content-Type", "application/x-www-form-urlencoded")]
    chunked = [("Content-Type", "application/json"), ("Transfer-Encoding", "chunked")]
    cases = [
        ("Content-Length 0, no type", [], b"", True),
        ("Content-Length 0, JSON type", json_type, b"", True),
        ("Content-Length 0, form type", form_type, b"", True),
        ("no Content-Length, no type", [], b"", False),
        ("no Content-Length, JSON type", json_type, b"", False),
        ("no Content-Length, form type", form_type, b"", False),
        ("{} with JSON type", json_type, b"{}", True),
        ("{} without type", [], b"{}", True),
        ("{} chunked", chunked, b"2\r\n{}\r\n0\r\n\r\n", False),
    ]
    reset(10)
    want = 10
    for name, headers, body, length in cases:
        c = Conn(timeout=6)
        try:
            want += 1
            expect(name, inc(headers, body, length, conn=c), want)
            expect(f"{name}: next request on same connection", read(conn=c), want)
            want += 1
            expect(f"{name}: increment again on same connection", inc(headers, body, length, conn=c), want)
        except (OSError, ValueError, IndexError) as exc:
            bad(f"{name}: {type(exc).__name__}: {exc}")
        finally:
            c.close()
        want = read()


def L18():
    reset(0)
    headers = [("Idempotency-Key", "samekey"), ("X-Request-ID", "samerequest")]
    for i in range(1, 21):
        expect("identical increment", inc(headers, b"{}"), i)


def L19():
    a, b = Conn(), Conn()
    try:
        for i in range(500):
            n = (i * 7919) % 1000001
            reset(n, conn=a)
            got = read(conn=b)
            if got != n:
                bad(f"round {i}: seeded {n}, read {got}")
                break
    except (OSError, ValueError, IndexError) as exc:
        bad(f"reused connections failed: {type(exc).__name__}: {exc}")


def L20():
    for n in (0, 1, 999999, 1000000):
        reset(n)
        expect(f"read after seeding {n}", read(), n)
    reset(raw=b' { "value" : 1000000 } ')
    expect("read after spaced JSON", read(), 1000000)
    reset(raw=b'{\n  "value": 0\n}\n', ctype="application/json; charset=utf-8")
    expect("read after multi-line JSON", read(), 0)
    junk = [b"", b"{}", b"not json", b'{"value":"x"}', b'{"value":-1}', b"[1]", b'{"value":1.5}']
    requests = [("POST", "/_test/reset", j) for j in junk]
    requests += [("GET", "/nope", b""), ("DELETE", "/counter", b""), ("POST", "/counter/increment", b"zzz")]
    for method, path, body in requests:
        try:
            call(method, path, [("Content-Type", "application/json")], body)
        except (OSError, ValueError, IndexError) as exc:
            notes.append(f"{method} {path} {body!r}: {type(exc).__name__}")
    health()
    v = read()
    if type(v) is not int:
        bad(f"counter is not an integer after invalid requests: {v!r}")


def L21():
    for i in range(50):
        for seed in (1000000, 0, 500):
            reset(seed)
            expect(f"round {i} read after reset", read(), seed)
            inc()
    for i in range(3):
        parallel(100, lambda _: (inc(), inc()))
        reset(i)
        expect("read after reset following concurrent increments", read(), i)


def L22():
    for method, path in (("GET", "/health"), ("GET", "/counter"), ("POST", "/counter/increment")):
        status, hdrs, _ = call(method, path)
        if status in (401, 403) or "set-cookie" in hdrs or "www-authenticate" in hdrs:
            bad(f"{method} {path}: {status} {hdrs}")


def L23():
    reset(1000000)
    done = []

    def work(i):
        for k in range(10):
            v = read() if (i + k) % 2 else inc()
            if v is None or not 1000000 <= v <= 1001000:
                bad(f"unexpected value {v!r}")
            elif (i + k) % 2 == 0:
                with lock:
                    done.append(v)

    parallel(200, work)
    expect("increment answers distinct", len(set(done)), len(done))
    expect("final value", read(), 1000000 + len(done))


if __name__ == "__main__":
    probe, HOST, PORT = sys.argv[1], sys.argv[2], int(sys.argv[3])
    wait_healthy()
    try:
        if probe != "wait_healthy":
            globals()[probe]()
    except Exception as exc:
        bad(f"probe stopped: {type(exc).__name__}: {exc}")
    if slowest["request"] > 2.5:
        bad(f"slowest request took {slowest['request']:.2f} s (over 2.5 s)")
    if slowest["reset"] > 5:
        bad(f"slowest reset took {slowest['reset']:.2f} s (over 5 s)")
    print(json.dumps({"probe": probe, "ok": not problems, "problems": problems, "notes": notes,
                      "slowest": {k: round(v, 3) for k, v in slowest.items()}}))
