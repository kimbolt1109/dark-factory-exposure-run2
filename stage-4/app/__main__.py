"""Entry point: load durable state, then listen (so /health means ready)."""
import os
import signal
import sys

from . import config
from .api import App
from .server import make_server


def main():
    app = App(config.DATA_DIR, config.STRATEGY)
    # Every response is already durable when sent, so stopping needs no cleanup.
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    server = make_server(app, config.PORT)
    sys.stderr.write("listening on %d\n" % config.PORT)
    sys.stderr.flush()
    server.serve_forever()


if __name__ == "__main__":
    main()
