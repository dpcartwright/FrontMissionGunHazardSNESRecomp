#!/usr/bin/env python3
"""Play server for the Gun Hazard browser build (from cybernator-recomp web/).

    python3 web/server/serve.py --rom vanilla/gh-agtp.sfc --dist web/dist \
        --data sessions [--http 8480] [--https 8481] [--user-header NAME]

On the LAN it has one player and no auth. Behind an authenticating proxy (Cloudflare Access:
--user-header Cf-Access-Authenticated-User-Email, --https 0) every request must carry that header,
else 403, and each user gets their own tree: <data>/users/<user>/ with the layout below, so
Continue and the save slots are per player. /healthz needs no header and returns no data.

Serves the page (web/client), the module (web/dist: sim.js + sim.wasm from
tools/build-web.sh) and the ROM, and stores what the page records:

    sessions/<sid>/meta.json    start_frame, parent session, browser, times
    sessions/<sid>/inputs.bin   one little-endian u16 pad word a frame from start_frame
    sessions/<sid>/checks.txt   "FRAME HASH" after every 60th frame (web/src/sim.c)
    sessions/resume.snap|.json  the latest snapshot, for "Continue"
    sessions/states/slotN.snap|.json  save-state slots 1-3 (the page's F2/F4)

web/build-native/gh-verify replays a chain of session directories from
power-on and checks every hash. HTTPS (self-signed, generated into the data
directory) exists because browsers only expose gamepads to secure pages.

AI runs (tools/agentplay, ADR 0002), loopback clients only (403 from anywhere else), with
--ai-host local (this machine) or remote (a helper command, --ai-helper or GH_AI_HELPER, that
accepts `run CMD` and `pull PATH` for another machine holding the repo); off by default:

    GET  /api/ai/runs                 agent runs (live status) and agent sessions in the data dir
    GET  /api/ai/<sid>/progress       server-sent events: the run's status until it ends
    POST /api/ai/start                {"chain": [...], "start": S, "frames": N, "policy": ..., "seed": K}
    POST /api/ai/<sid>/stop           the run finishes its macro, writes and verifies its session
    POST /api/ai/<sid>/fetch          copy a finished remote session into the data dir

The browser protocol above is unchanged.
"""

import argparse
import json
import os
import re
import secrets
import ssl
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
CLIENT = HERE.parent / "client"
SID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{6}$")
USER_RE = re.compile(r"^[a-z0-9._+-]{1,64}@[a-z0-9.-]{1,190}$")
LOCK = threading.Lock()
SLOTS = (1, 2, 3)
REPO = HERE.parent.parent
AGENT = "tools/agentplay/agentplay.py"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".wasm": "application/wasm",
         ".css": "text/css", ".sfc": "application/octet-stream"}


def slot_of(query):
    """The ?slot= value if it names a slot, else None."""
    try:
        n = int(query.get("slot", ["0"])[0])
    except ValueError:
        return None
    return n if n in SLOTS else None


def user_dir(base, value):
    """<base>/users/<user> for an authenticated address, or None if it is not one."""
    v = (value or "").strip().lower()
    if not USER_RE.match(v) or ".." in v:
        return None
    return base / "users" / v.replace("@", "_at_")


def ai_helper(args):
    """The remote AI host helper (--ai-host remote); a command taking `run CMD` and `pull PATH`."""
    return args.ai_helper


def ai_cmd(args, cmd, timeout=60):
    """Run an agentplay command on the AI host; returns stdout."""
    if args.ai_host == "local":
        return subprocess.run(["python3", AGENT, *cmd], cwd=REPO, capture_output=True, text=True,
                              timeout=timeout).stdout
    quoted = " ".join("'" + c.replace("'", "") + "'" for c in cmd)
    return subprocess.run([ai_helper(args), "run", f"python3 {AGENT} {quoted}"], cwd=REPO,
                          capture_output=True, text=True, timeout=timeout).stdout


def ai_runs(args):
    try:
        return json.loads(ai_cmd(args, ["list", "--json"]) or "[]")
    except (ValueError, subprocess.TimeoutExpired):
        return []


def make_handler(args):
    base = Path(args.data)
    statics = {"/": CLIENT / "index.html", "/app.js": CLIENT / "app.js",
               "/sim.js": Path(args.dist) / "sim.js", "/sim.wasm": Path(args.dist) / "sim.wasm",
               "/game.sfc": Path(args.rom)}

    class Handler(BaseHTTPRequestHandler):
        server_version = "gh-play"

        def log_message(self, fmt, *a):
            if not self.path.startswith("/api/session/"):  # appends are every few seconds
                super().log_message(fmt, *a)

        def reply(self, code, body=b"", ctype="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 8 << 20:
                raise ValueError("body too large")
            return self.rfile.read(n)

        def bind_user(self):
            """Point self.data at this request's tree; False (after a 403) if it has no user."""
            if not args.user_header:
                self.data, self.user = base, None
                return True
            self.user = (self.headers.get(args.user_header) or "").strip().lower()
            self.data = user_dir(base, self.user)
            if self.data is None:
                self.reply(403, {"error": "not signed in"})
                return False
            self.data.mkdir(parents=True, exist_ok=True)
            return True

        def session_dir(self, sid):
            if not SID_RE.match(sid or ""):
                return None
            d = self.data / sid
            return d if d.is_dir() else None

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/healthz":
                return self.reply(200, b"ok\n", "text/plain")
            if not self.bind_user():
                return None
            if url.path.startswith("/api/ai/"):
                return self.ai_get(url)
            if url.path in statics:
                p = statics[url.path]
                if not p.is_file():
                    return self.reply(404, {"error": f"missing {p.name}"})
                return self.reply(200, p.read_bytes(), TYPES.get(p.suffix, "application/octet-stream"))
            if url.path == "/api/resume":
                meta = self.data / "resume.json"
                return self.reply(200, meta.read_bytes() if meta.is_file() else b"null")
            if url.path == "/api/states":
                out = {}
                for n in SLOTS:
                    meta = self.data / "states" / f"slot{n}.json"
                    if meta.is_file():
                        out[str(n)] = json.loads(meta.read_text())
                return self.reply(200, out)
            if url.path == "/api/state.snap":
                n = slot_of(parse_qs(url.query))
                snap = self.data / "states" / f"slot{n}.snap"
                if n is None or not snap.is_file():
                    return self.reply(404, {"error": "empty slot"})
                return self.reply(200, snap.read_bytes(), "application/octet-stream")
            if url.path == "/api/resume.snap":
                snap = self.data / "resume.snap"
                if not snap.is_file():
                    return self.reply(404, {"error": "no snapshot"})
                return self.reply(200, snap.read_bytes(), "application/octet-stream")
            return self.reply(404, {"error": "not found"})

        def loopback(self):
            # Behind an authenticating proxy the proxy itself may connect from loopback, so the AI
            # endpoints are off whenever --user-header is set.
            if self.client_address[0] in ("127.0.0.1", "::1") and args.ai_host != "off" and not args.user_header:
                return True
            self.reply(403, {"error": "AI endpoints answer loopback clients only"})
            return False

        def ai_get(self, url):
            if not self.loopback():
                return None
            if url.path == "/api/ai/runs":
                local = []
                for meta in sorted(self.data.glob("*/meta.json")):
                    try:
                        m = json.loads(meta.read_text())
                    except ValueError:
                        continue
                    if m.get("build") == "agentplay":
                        local.append({k: m.get(k) for k in ("sid", "start_frame", "parent", "agent")})
                return self.reply(200, {"live": ai_runs(args), "sessions": local})
            m = re.match(r"^/api/ai/([^/]+)/progress$", url.path)
            if m and SID_RE.match(m.group(1)):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while True:
                        st = next((r for r in ai_runs(args) if r.get("sid") == m.group(1)), None)
                        self.wfile.write(b"data: " + json.dumps(st).encode() + b"\n\n")
                        self.wfile.flush()
                        if st is None or not st.get("alive"):
                            return None
                        time.sleep(2)
                except OSError:
                    return None
            return self.reply(404, {"error": "not found"})

        def ai_post(self, url, payload):
            if not self.loopback():
                return None
            if url.path == "/api/ai/start":
                req = json.loads(payload or b"{}")
                chain = [str(c) for c in req.get("chain", ["sess/tas-rs"])]
                if any(".." in c or c.startswith("-") for c in chain):
                    return self.reply(400, {"error": "bad chain"})
                cmd = ["run", "--chain", *chain, "--start", str(int(req.get("start", 0))),
                       "--frames", str(int(req.get("frames", 3000))), "--seed", str(int(req.get("seed", 1))),
                       "--policy", "agent" if req.get("policy") == "agent" else "heuristic",
                       "--port", str(19400 + secrets.randbelow(500))]
                before = {r["sid"] for r in ai_runs(args)}
                line = "setsid nohup python3 " + AGENT + " " + " ".join(cmd) + " > /dev/null 2>&1 < /dev/null &"
                if args.ai_host == "local":
                    subprocess.Popen(["bash", "-c", line], cwd=REPO)
                else:
                    subprocess.run([ai_helper(args), "run", line], cwd=REPO, timeout=60)
                for _ in range(30):
                    new = [r for r in ai_runs(args) if r["sid"] not in before]
                    if new:
                        return self.reply(200, {"sid": new[0]["sid"]})
                    time.sleep(1)
                return self.reply(504, {"error": "the run did not appear within 30 s"})
            m = re.match(r"^/api/ai/([^/]+)/(stop|fetch)$", url.path)
            if m and SID_RE.match(m.group(1)):
                sid = m.group(1)
                if m.group(2) == "stop":
                    return self.reply(200, {"out": ai_cmd(args, ["stop", sid])})
                if (self.data / sid).exists():
                    return self.reply(409, {"error": "already here"})
                if args.ai_host == "local":
                    return self.reply(400, {"error": "local runs write to sessions/ directly"})
                if Path(args.data).resolve() != (REPO / "sessions").resolve():
                    return self.reply(400, {"error": "fetch lands in the repo's sessions/; this server uses another data dir"})
                subprocess.run([ai_helper(args), "pull", f"sessions/{sid}"], cwd=REPO, timeout=120)
                return self.reply(200 if (self.data / sid).exists() else 502, {"sid": sid})
            return self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.bind_user():
                return None
            try:
                return self.post()
            except (ValueError, TypeError, AttributeError) as e:  # malformed numbers or JSON
                return self.reply(400, {"error": f"bad request: {e}"})

        def post(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                payload = self.body()
            except ValueError as e:
                return self.reply(413, {"error": str(e)})
            if url.path.startswith("/api/ai/"):
                return self.ai_post(url, payload)
            if url.path == "/api/session":
                req = json.loads(payload or b"{}")
                start_frame = int(req.get("start_frame", 0))
                if start_frame < 0:
                    return self.reply(400, {"error": "bad session"})
                sid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
                d = self.data / sid
                d.mkdir(parents=True)
                meta = {"sid": sid, "start_frame": start_frame,
                        "parent": req.get("parent"), "build": req.get("build"),
                        "user_agent": self.headers.get("User-Agent"), "user": self.user,
                        "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
                (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
                (d / "inputs.bin").write_bytes(b"")
                (d / "checks.txt").write_text("")
                return self.reply(200, {"sid": sid})
            m = re.match(r"^/api/session/([^/]+)/(inputs|checks)$", url.path)
            if m:
                d = self.session_dir(m.group(1))
                if d is None:
                    return self.reply(404, {"error": "no such session"})
                with LOCK:
                    if m.group(2) == "inputs":
                        have = (d / "inputs.bin").stat().st_size // 2
                        frm = int(q.get("from", -1))
                        if frm != have:  # a lost or repeated chunk: tell the page where we are
                            return self.reply(409, {"expected": have})
                        with open(d / "inputs.bin", "ab") as f:
                            f.write(payload)
                        return self.reply(200, {"frames": have + len(payload) // 2})
                    with open(d / "checks.txt", "ab") as f:
                        f.write(payload)
                    return self.reply(200, {})
            if url.path == "/api/state":
                n, sid, frame = slot_of(parse_qs(url.query)), q.get("sid"), int(q.get("frame", -1))
                if n is None or self.session_dir(sid) is None or frame < 0 or len(payload) < 16:
                    return self.reply(400, {"error": "bad state"})
                with LOCK:
                    d = self.data / "states"
                    d.mkdir(exist_ok=True)
                    tmp = d / f"slot{n}.snap.tmp"
                    tmp.write_bytes(payload)
                    os.replace(tmp, d / f"slot{n}.snap")
                    (d / f"slot{n}.json").write_text(json.dumps(
                        {"sid": sid, "frame": frame, "saved": time.strftime("%Y-%m-%d %H:%M")}) + "\n")
                return self.reply(200, {})
            if url.path == "/api/resume":
                sid, frame = q.get("sid"), int(q.get("frame", -1))
                if self.session_dir(sid) is None or frame < 0 or len(payload) < 16:
                    return self.reply(400, {"error": "bad resume"})
                with LOCK:
                    tmp = self.data / "resume.snap.tmp"
                    tmp.write_bytes(payload)
                    os.replace(tmp, self.data / "resume.snap")
                    (self.data / "resume.json").write_text(json.dumps(
                        {"sid": sid, "frame": frame, "saved": time.strftime("%Y-%m-%d %H:%M")}) + "\n")
                return self.reply(200, {})
            return self.reply(404, {"error": "not found"})

    return Handler


def ensure_cert(data):
    cert, key = data / "tls-cert.pem", data / "tls-key.pem"
    if not cert.is_file():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-subj", "/CN=gh-play", "-keyout", str(key), "-out", str(cert)],
                       check=True, capture_output=True)
    return cert, key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", required=True)
    ap.add_argument("--dist", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--http", type=int, default=8480)
    ap.add_argument("--https", type=int, default=8481, help="0 = no HTTPS listener")
    ap.add_argument("--user-header", help="per-user trees keyed by this request header (fail closed)")
    ap.add_argument("--ai-host", choices=["remote", "local", "off"], default="off",
                    help="where /api/ai/* runs tools/agentplay (loopback clients only)")
    ap.add_argument("--ai-helper", default=os.environ.get("GH_AI_HELPER"),
                    help="remote AI host helper: a command taking `run CMD` and `pull PATH`")
    args = ap.parse_args()
    if args.ai_host == "remote" and not args.ai_helper:
        ap.error("--ai-host remote needs --ai-helper or GH_AI_HELPER")
    Path(args.data).mkdir(parents=True, exist_ok=True)
    handler = make_handler(args)
    servers = [ThreadingHTTPServer((args.bind, args.http), handler)]
    if args.https:
        s = ThreadingHTTPServer((args.bind, args.https), handler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(*ensure_cert(Path(args.data)))
        s.socket = ctx.wrap_socket(s.socket, server_side=True)
        servers.append(s)
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"gh-play: http :{args.http}, https :{args.https or 'off'}, data {args.data}"
          + (f", users by {args.user_header}" if args.user_header else ""), flush=True)
    servers[0].serve_forever()


if __name__ == "__main__":
    main()
