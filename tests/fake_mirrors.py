import io
import re
import socket
import threading
import zipfile
from pathlib import Path

from flask import Flask, Response, jsonify, make_response, request
from werkzeug.serving import make_server

from fixtures import libgen_sample as lg

FIXTURES = Path(__file__).parent / "fixtures"
AA_MD5 = "a" * 32
PAYLOAD_NAME = "moby-dick.epub"


def payload() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr("chapter.xhtml", "<p>Call me Ishmael.</p>" * 2000)
    return buf.getvalue()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def file_response() -> Response:
    resp = make_response(payload())
    resp.headers["Content-Type"] = "application/epub+zip"
    resp.headers["Content-Disposition"] = f'attachment; filename="{PAYLOAD_NAME}"'
    return resp


class FakeWorld:
    def __init__(self) -> None:
        self.hits: dict[str, int] = {}
        self.challenge_aa = False
        self.libgen_search_html = lg.SEARCH_HTML
        self.dead_url = f"http://127.0.0.1:{free_port()}"
        self._servers: list = []
        self.aa_url = self._start(self._aa_app())
        self.libgen_url = self._start(self._libgen_app())
        self.flaresolverr_url = self._start(self._flaresolverr_app())

    def hit(self, name: str) -> None:
        self.hits[name] = self.hits.get(name, 0) + 1

    def _start(self, app: Flask) -> str:
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._servers.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    def __enter__(self) -> "FakeWorld":
        return self

    def __exit__(self, *exc) -> None:
        for server in self._servers:
            server.shutdown()

    def _aa_app(self) -> Flask:
        app = Flask("aa")

        def gated() -> Response | None:
            if self.challenge_aa and request.cookies.get("cf_clearance") != "ok":
                resp = make_response(fixture("cf_challenge.html"), 403)
                resp.headers["cf-mitigated"] = "challenge"
                resp.headers["Server"] = "cloudflare"
                return resp
            return None

        @app.route("/search")
        def search():
            self.hit("aa_search")
            blocked = gated()
            if blocked is not None:
                return blocked
            return fixture("aa_search_results.html").replace("__QUERY__", "Moby Dick")

        @app.route("/md5/<md5>")
        def detail(md5):
            self.hit("aa_detail")
            blocked = gated()
            if blocked is not None:
                return blocked
            return fixture("aa_detail.html").replace("__MD5__", md5)

        @app.route("/slow_download/<path:rest>")
        def slow(rest):
            self.hit("aa_slow")
            blocked = gated()
            if blocked is not None:
                return blocked
            return (
                "<html><body><p>Slow partner server for your download. The file is ready and "
                "available for download below using this link, thank you for waiting.</p>"
                f'<a href="{request.host_url}file/{PAYLOAD_NAME}">\U0001f4da Download now</a>'
                "</body></html>"
            )

        @app.route(f"/file/{PAYLOAD_NAME}")
        def aa_file():
            self.hit("aa_file")
            return file_response()

        return app

    def _libgen_app(self) -> Flask:
        app = Flask("libgen")

        @app.route("/index.php")
        def index():
            self.hit("libgen_search")
            return self.libgen_search_html

        @app.route("/ads.php")
        def ads():
            self.hit("libgen_ads")
            md5 = request.args.get("md5", "")
            return lg.ADS_HTML.replace(lg.MD5_A, md5)

        @app.route("/get.php")
        def get():
            self.hit("libgen_get")
            if request.args.get("key") != lg.GET_KEY:
                return make_response("forbidden", 403)
            return file_response()

        return app

    def _flaresolverr_app(self) -> Flask:
        app = Flask("flaresolverr")

        @app.route("/v1", methods=["POST"])
        def v1():
            import requests

            self.hit("flaresolverr")
            body = request.get_json(silent=True) or {}
            url = body.get("url", "")
            upstream = requests.get(url, cookies={"cf_clearance": "ok"}, timeout=15)
            return jsonify(
                {
                    "status": "ok",
                    "message": "Challenge solved!",
                    "solution": {
                        "url": url,
                        "status": upstream.status_code,
                        "response": upstream.text,
                        "cookies": [
                            {"name": "cf_clearance", "value": "ok", "domain": "127.0.0.1"}
                        ],
                        "userAgent": "Mozilla/5.0 (test)",
                    },
                }
            )

        return app
