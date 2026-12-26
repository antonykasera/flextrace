# @file perfetto.py
# @brief Opens a trace in the Perfetto web page
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import http.server
import socketserver
import threading
import webbrowser

from .errors import ToolError

PAGE = "https://ui.perfetto.dev"
PORT = 9001  # the local port that Perfetto's security policy allows


class Server(http.server.ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer also looks up the host name, which can take 35 s on macOS
        socketserver.TCPServer.server_bind(self)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/trace.json":
            self.send_error(404)
            return
        self.reply(200, self.server.trace)
        self.server.loaded.set()

    def do_OPTIONS(self):
        self.reply(204, b"")

    def reply(self, status, body):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", PAGE)
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def show(parts):
    """Open Perfetto and serve the JSON text in parts until the page has loaded it."""
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        raise ToolError(f"Port {PORT} is in use, and Perfetto loads local traces from that port. "
                        f"Close the program that uses it, or open the .json file in {PAGE}."
                        ) from None
    server.trace = b"".join(part.encode() for part in parts)
    server.loaded = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"{PAGE}/#!/?url=http://127.0.0.1:{PORT}/trace.json"
    try:
        if webbrowser.open(url):
            print("Waiting for Perfetto to load the trace. Press Ctrl-C to stop.", flush=True)
        else:
            print(f"No browser could be started. Open {url} on this computer.", flush=True)
        # on Windows, Ctrl-C does not interrupt a wait without a timeout
        while not server.loaded.wait(0.2):
            pass
    finally:
        server.shutdown()
        server.server_close()
