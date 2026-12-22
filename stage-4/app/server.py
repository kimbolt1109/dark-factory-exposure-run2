"""Threaded HTTP/1.1 front end. One write per response, no Nagle delay."""
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .api import Req, parse_query, err_body

_MAX_BODY = 1 << 29


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    app = None

    def log_message(self, *args):
        pass

    def _read_body(self):
        te = self.headers.get("Transfer-Encoding", "")
        if "chunked" in te.lower():
            chunks = []
            while True:
                size_line = self.rfile.readline(65537)
                size = int(size_line.split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while True:
                        line = self.rfile.readline(65537)
                        if line in (b"\r\n", b"\n", b""):
                            break
                    break
                chunks.append(self.rfile.read(size))
                self.rfile.readline(65537)
            return b"".join(chunks)
        length = self.headers.get("Content-Length")
        if length is None:
            return b""
        n = int(length)
        if n < 0 or n > _MAX_BODY:
            raise ValueError("bad length")
        return self.rfile.read(n)

    def _serve(self):
        try:
            body = self._read_body()
        except ValueError:
            self.close_connection = True
            self._send(400, err_body("validation_failed", "bad request"))
            return
        raw = self.path
        path, _, qs = raw.partition("?")
        req = Req(self.command, path, parse_query(qs), self.headers, body)
        status, text, ctype = self.app.handle(req)
        self._send(status, text, ctype)

    def _send(self, status, text, ctype="application/json"):
        reason = HTTPStatus(status).phrase if status in HTTPStatus._value2member_map_ else "Status"
        head = "HTTP/1.1 %d %s\r\n" % (status, reason)
        if text is None:
            data = b""
            head += "Connection: %s\r\n\r\n" % ("close" if self.close_connection else "keep-alive")
        else:
            data = text.encode("utf-8")
            head += ("Content-Type: %s\r\nContent-Length: %d\r\n"
                     "Connection: %s\r\n\r\n") % (
                ctype, len(data), "close" if self.close_connection else "keep-alive")
        self.wfile.write(head.encode("latin-1") + data)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _serve


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 512
    allow_reuse_address = True


def make_server(app, port):
    Handler.app = app
    return Server(("0.0.0.0", port), Handler)
