"""Durable append-only journal with group commit.

Each record is one line: 8 hex digits of CRC32, a space, compact JSON, newline.
A response is only sent after the journal holds every record the response
depends on (`wait`). A torn last line left by a kill is dropped at load: no
response was ever sent for it.
"""
import json
import os
import sys
import threading
import zlib

_BIN = getattr(os, "O_BINARY", 0)


def _encode(rec):
    return _line(json.dumps(rec, separators=(",", ":")))


def _line(text):
    """One journal line from compact JSON text (ASCII: ensure_ascii output)."""
    payload = text.encode("ascii")
    return b"%08x %s\n" % (zlib.crc32(payload), payload)


def _fsync_dir(path):
    try:
        fd = os.open(path, os.O_RDONLY | _BIN)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


class Journal:
    def __init__(self, directory):
        os.makedirs(directory, exist_ok=True)
        self.dir = directory
        self.path = os.path.join(directory, "journal.log")
        self.cv = threading.Condition()
        self.buf = []
        self.seq = 0
        self.durable = 0
        self.flushing = False
        self.fd = None

    def load(self):
        """Read every intact record, drop a torn tail, open for appending."""
        tmp = self.path + ".tmp"
        if os.path.exists(tmp):
            os.remove(tmp)
        records = []
        good = 0
        size = 0
        if os.path.exists(self.path):
            with open(self.path, "rb") as f:
                data = f.read()
            size = len(data)
            pos = 0
            while pos < size:
                nl = data.find(b"\n", pos)
                if nl < 0:
                    break
                line = data[pos:nl]
                try:
                    if len(line) < 10 or line[8:9] != b" ":
                        raise ValueError("bad line")
                    payload = line[9:]
                    if int(line[:8], 16) != zlib.crc32(payload):
                        raise ValueError("bad checksum")
                    records.append(json.loads(payload))
                except ValueError:
                    break
                pos = nl + 1
                good = pos
        if good != size:
            with open(self.path, "r+b") as f:
                f.truncate(good)
                f.flush()
                os.fsync(f.fileno())
        self.fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | _BIN, 0o600)
        os.fsync(self.fd)
        _fsync_dir(self.dir)
        return records

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def append(self, rec):
        """Queue a record; the caller holds the state lock so order is global."""
        line = _encode(rec)
        with self.cv:
            self.buf.append(line)
            self.seq += 1
            return self.seq

    def wait(self, seq):
        """Return once record number `seq` is on disk."""
        cv = self.cv
        cv.acquire()
        try:
            while self.durable < seq:
                if self.flushing:
                    cv.wait()
                    continue
                self.flushing = True
                chunk = b"".join(self.buf)
                self.buf = []
                target = self.seq
                cv.release()
                try:
                    view = memoryview(chunk)
                    while len(view):
                        n = os.write(self.fd, view)
                        view = view[n:]
                    os.fsync(self.fd)
                except BaseException as exc:  # cannot promise durability
                    sys.stderr.write("journal write failed: %r\n" % (exc,))
                    sys.stderr.flush()
                    os._exit(70)
                finally:
                    cv.acquire()
                self.durable = target
                self.flushing = False
                cv.notify_all()
        finally:
            cv.release()

    def replace(self, records):
        """Atomically make `records` the whole journal (reset / import)."""
        return self.replace_lines(b"".join(_encode(r) for r in records))

    def replace_text(self, text):
        """The same with one record already serialised as compact JSON."""
        return self.replace_lines(_line(text))

    def replace_lines(self, data):
        with self.cv:
            while self.flushing:
                self.cv.wait()
            tmp = self.path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | _BIN, 0o600)
            try:
                view = memoryview(data)
                while len(view):
                    n = os.write(fd, view)
                    view = view[n:]
                os.fsync(fd)
            finally:
                os.close(fd)
            os.close(self.fd)
            os.replace(tmp, self.path)
            _fsync_dir(self.dir)
            self.fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | _BIN, 0o600)
            self.buf = []
            self.seq += 1
            self.durable = self.seq
            self.cv.notify_all()
            return self.seq
