from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os


CLIENT_DIR = Path(__file__).resolve().parent


class ClientHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(CLIENT_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        requested = CLIENT_DIR / self.path.lstrip("/")
        if self.path != "/" and requested.exists():
            return super().do_GET()

        self.path = "/index.html"
        return super().do_GET()


def main():
    host = os.getenv("CLIENT_HOST", "127.0.0.1")
    port = int(os.getenv("CLIENT_PORT", "8090"))
    server = ThreadingHTTPServer((host, port), ClientHandler)
    print(f"SoundConnect client: http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
