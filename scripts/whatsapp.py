"""
Switch the WhatsApp bot on and off, and link a phone by QR code, from your own computer.

    python scripts/whatsapp.py status   # is it on? is a phone linked?
    python scripts/whatsapp.py on       # start answering WhatsApp messages
    python scripts/whatsapp.py off      # stop (messages sent while off are never answered)
    python scripts/whatsapp.py qr       # show the QR code in your browser and wait until the phone is linked
    python scripts/whatsapp.py unlink   # log the phone out of the gateway (and switch the bot off)
    python scripts/whatsapp.py watch    # live view: status every 5 s + the laptop gateway's latest activity

    python scripts/whatsapp.py laptop-start  # run the gateway on THIS computer and point the AWS app at it
    python scripts/whatsapp.py laptop-stop   # bot off, app back to the server gateway, laptop gateway stopped

Why a laptop: WhatsApp refuses to link a device that connects from a datacenter (AWS) address, but links fine
from a home or mobile connection. laptop-start runs the gateway (Evolution API + its Postgres) and a Cloudflare
quick tunnel in Docker on this computer; nothing is published on the local network. The tunnel URL changes
each time the tunnel restarts (e.g. after a reboot): just run laptop-start again. The phone stays linked.

It talks to the live site as the admin officer, exactly like the officer dashboard does. The admin password
is read from SSM Parameter Store with your AWS CLI login (run `aws login` first), or from the
SAATHI_ADMIN_PASSWORD environment variable. Standard library only: no pip install needed.

Options: --url (or SAATHI_URL) to target another server, e.g. --url http://localhost:8000
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser

DEFAULT_URL = "https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com"
ADMIN_EMAIL = os.environ.get("SAATHI_ADMIN_EMAIL", "admin@sca.gov.in")
SSM_PASSWORD = "/rural-advisor/DEMO_ADMIN_PASSWORD"
REGION = os.environ.get("AWS_REGION", "ap-south-1")
QR_WAIT_SECONDS = 600
SSM_EVOLUTION_KEY = "/rural-advisor/EVOLUTION_API_KEY"
EVOLUTION_IMAGE = "evoapicloud/evolution-api:v2.3.8"
NET, DB, GW, TUNNEL = "saathi-wa", "saathi-wa-db", "saathi-wa-gateway", "saathi-wa-tunnel"


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.token = None

    def call(self, method: str, path: str, body=None, timeout: int = 35, retries: int = 0):
        """JSON request. On a dropped connection, retry `retries` times (5 s apart) before giving up."""
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(retries + 1):
            req = urllib.request.Request(self.base + path, data=data, method=method)
            req.add_header("Content-Type", "application/json")
            if self.token:
                req.add_header("Authorization", f"Bearer {self.token}")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as res:
                    return json.loads(res.read() or b"{}")
            except urllib.error.HTTPError as e:
                try:
                    detail = json.loads(e.read()).get("detail")
                except Exception:
                    detail = None
                sys.exit(f"Error {e.code} from {path}: {detail or e.reason}")
            except (urllib.error.URLError, OSError) as e:  # includes dropped connections and timeouts
                if attempt == retries:
                    sys.exit(f"Cannot reach {self.base}: {getattr(e, 'reason', e)}")
                print(f"Network hiccup ({getattr(e, 'reason', e)}), retrying...")
                time.sleep(5)

    def login(self, password: str):
        self.token = self.call("POST", "/auth/login", {"email": ADMIN_EMAIL, "password": password})["access_token"]


def ssm_secret(name: str, env_override: str) -> str:
    if os.environ.get(env_override):
        return os.environ[env_override]
    try:
        out = subprocess.run(["aws", "ssm", "get-parameter", "--with-decryption", "--region", REGION,
                              "--name", name, "--query", "Parameter.Value", "--output", "text"],
                             capture_output=True, text=True, timeout=60, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    except FileNotFoundError:
        sys.exit(f"AWS CLI not found. Set {env_override} instead.")
    if out.returncode != 0:
        sys.exit(f"Could not read {name} from SSM. Run `aws login` first, or set {env_override}.\n" + out.stderr.strip())
    return out.stdout.strip()


def admin_password() -> str:
    return ssm_secret(SSM_PASSWORD, "SAATHI_ADMIN_PASSWORD")


# ---------- gateway on this laptop ----------
def docker(*args, check=True, env=None) -> str:
    out = subprocess.run(["docker", *args], capture_output=True, text=True, env=env)
    if check and out.returncode != 0:
        sys.exit(f"docker {' '.join(args[:2])} failed: {out.stderr.strip()}")
    return out.stdout.strip()


def container_state(name: str) -> str:
    """'running', 'exited', ... or '' when the container does not exist."""
    return docker("inspect", "-f", "{{.State.Status}}", name, check=False)


def ensure_container(name: str, run_args: list, env=None) -> bool:
    """Start the container (creating it if needed). True if it was not already running."""
    state = container_state(name)
    if state == "running":
        return False
    if state:
        docker("start", name)
    else:
        docker("run", "-d", "--name", name, "--network", NET, "--restart", "unless-stopped", *run_args, env=env)
    print(f"  {name}: started")
    return True


def tunnel_url(since: str, wait_seconds: int = 90) -> str:
    """The tunnel's public URL, from its log lines since `since` (a restarted tunnel gets a new URL)."""
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        logs = subprocess.run(["docker", "logs", "--since", since, TUNNEL], capture_output=True, text=True)  # cloudflared logs to stderr
        found = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", logs.stdout + logs.stderr)
        if found:
            return found[-1]
        time.sleep(3)
    sys.exit("The Cloudflare tunnel did not report a URL. See: docker logs " + TUNNEL)


def wait_for_gateway(url: str, wait_seconds: int = 90) -> bool:
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/", timeout=10) as res:
                if b"evolution" in res.read().lower():
                    return True
        except Exception:
            pass
        time.sleep(4)
    return False


def laptop_start(api: Api) -> None:
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        sys.exit("Docker is not running. Start Docker Desktop and try again.")
    key = ssm_secret(SSM_EVOLUTION_KEY, "SAATHI_EVOLUTION_KEY")  # same key the AWS app uses
    print("Starting the WhatsApp gateway on this computer...")
    docker("network", "create", NET, check=False)
    ensure_container(DB, ["-e", "POSTGRES_USER=evolution", "-e", "POSTGRES_PASSWORD=evolution",
                          "-e", "POSTGRES_DB=evolution", "-v", "saathi_wa_pg:/var/lib/postgresql/data",
                          "postgres:16-alpine"])
    ensure_container(GW, [
        "-e", "SERVER_URL=http://localhost:8080", "-e", "AUTHENTICATION_API_KEY",  # value from env, not argv
        "-e", "DATABASE_ENABLED=true", "-e", "DATABASE_PROVIDER=postgresql",
        "-e", f"DATABASE_CONNECTION_URI=postgresql://evolution:evolution@{DB}:5432/evolution?schema=public",
        "-e", "DATABASE_CONNECTION_CLIENT_NAME=saathi_laptop", "-e", "DATABASE_SAVE_DATA_INSTANCE=true",
        "-e", "DATABASE_SAVE_DATA_NEW_MESSAGE=false", "-e", "DATABASE_SAVE_MESSAGE_UPDATE=false",
        "-e", "DATABASE_SAVE_DATA_CONTACTS=false", "-e", "DATABASE_SAVE_DATA_CHATS=false",
        "-e", "CACHE_REDIS_ENABLED=false", "-e", "CACHE_LOCAL_ENABLED=true", "-e", "DEL_INSTANCE=false",
        "-e", "LOG_LEVEL=ERROR,WARN,INFO", "-v", "saathi_wa_instances:/evolution/instances", EVOLUTION_IMAGE,
    ], env={**os.environ, "AUTHENTICATION_API_KEY": key})
    since = "1970-01-01T00:00:00Z"
    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 2))
    if ensure_container(TUNNEL, ["cloudflare/cloudflared:latest", "tunnel", "--no-autoupdate",
                                "--protocol", "http2",  # TCP: QUIC (UDP) keeps dropping on home/mobile networks
                                "--url", f"http://{GW}:8080"]):
        since = started_at
    url = tunnel_url(since)
    print(f"Tunnel: {url}\nWaiting for the gateway to answer through the tunnel...")
    if not wait_for_gateway(url):
        # Often just this computer's DNS lagging after a network change: let AWS check the tunnel itself.
        print("Not reachable from this computer yet; asking the AWS app to check it instead...")
    for attempt in range(8):  # a brand-new tunnel address can take a minute or two to appear in DNS
        try:
            api.call("POST", "/internal/whatsapp/gateway", {"url": url, "webhook_url": api.base + "/webhook/whatsapp"}, retries=3)
            break
        except SystemExit:
            if attempt == 7:
                sys.exit(f"AWS could not reach the gateway at {url}. See: docker logs {TUNNEL} and docker logs {GW}")
            time.sleep(15)
    print("The AWS app now uses the gateway on this computer. Keep this computer on and online.")


def laptop_stop(api: Api) -> None:
    api.call("POST", "/internal/bots/whatsapp/stop")
    api.call("DELETE", "/internal/whatsapp/gateway")
    for name in (TUNNEL, GW, DB):
        if container_state(name) == "running":
            docker("stop", name)
    print("WhatsApp bot off; laptop gateway stopped (the phone stays linked for next time).")


def watch(api: Api) -> None:
    """Live view until Ctrl+C: switch, link state, and the laptop gateway's recent message/webhook log lines."""
    pattern = re.compile(r"messages\.upsert|MESSAGES_UPSERT|webhook|error|warn|disconnect|close|open", re.I)
    ansi = re.compile(r"\x1b\[[0-9;]*m")
    while True:
        status = api.call("GET", "/internal/bots", retries=3)
        lines = [f"Gram Udyam Saathi: WhatsApp  ({time.strftime('%H:%M:%S')}, refreshes every 5 s, Ctrl+C to quit)",
                 "", describe(status), ""]
        if container_state(GW):
            logs = subprocess.run(["docker", "logs", "--since", "10m", GW], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
            recent = [ansi.sub("", l).strip()[:160] for l in (logs.stdout + logs.stderr).splitlines() if pattern.search(l)]
            lines += ["Laptop gateway, last 10 minutes (latest last):"] + (recent[-12:] or ["  (no message activity)"])
        os.system("cls" if os.name == "nt" else "clear")
        print("\n".join(lines), flush=True)
        time.sleep(5)


def describe(status: dict) -> str:
    wa = status["whatsapp"]
    link = {"open": "phone linked", "connecting": "waiting for QR scan", "close": "no phone linked",
            None: "gateway unreachable"}.get(wa.get("link_state"), wa.get("link_state"))
    switch = "ON  (answering new messages)" if wa["running"] else "OFF (messages are ignored)"
    where = wa.get("gateway") or {}
    place = f"external ({where.get('url')})" if where.get("where") == "external" else "AWS server"
    lines = [f"WhatsApp bot: {switch}", f"Gateway:      {link}, running on {place}"]
    if wa.get("changed_by"):
        lines.append(f"Last switched by {wa['changed_by']} at {wa.get('changed_at')}")
    if wa["running"] and wa.get("link_state") != "open":
        lines.append("Note: the bot is on but no phone is linked. Run: python scripts/whatsapp.py qr")
    return "\n".join(lines)


QR_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="4">
<title>Link WhatsApp: Gram Udyam Saathi</title>
<style>body{{font-family:system-ui,sans-serif;text-align:center;padding:30px;color:#143823}}
img{{width:320px;height:320px;image-rendering:pixelated}}ol{{display:inline-block;text-align:left}}</style></head>
<body><h2>Link a phone to the WhatsApp bot</h2>{body}</body></html>"""


def show_qr(api: Api) -> None:
    page = os.path.join(tempfile.gettempdir(), "saathi-whatsapp-qr.html")
    opened, deadline = False, time.time() + QR_WAIT_SECONDS
    print("Asking the gateway for a QR code...")
    while time.time() < deadline:
        res = api.call("GET", "/internal/whatsapp/qr", retries=12)
        if res.get("state") == "open":
            number = f" to +{res['number']}" if res.get("number") else ""
            with open(page, "w", encoding="utf-8") as f:
                f.write(QR_PAGE.format(body=f"<p style='font-size:60px'>✅</p><p>Linked{number}. You can close this tab.</p>"))
            print(f"Linked{number}.")
            return
        if res.get("qr"):
            code = f"<p>Or on the phone choose <i>Link with phone number</i> and enter <b>{res['pairing_code']}</b></p>" \
                if res.get("pairing_code") else ""
            with open(page, "w", encoding="utf-8") as f:
                f.write(QR_PAGE.format(body=(
                    "<ol><li>On the phone: WhatsApp → Settings → <b>Linked devices</b> → <b>Link a device</b></li>"
                    "<li>Scan this code (it refreshes by itself)</li></ol><br>"
                    f"<img alt='QR code' src='{res['qr']}'>{code}")))
            if not opened:
                if hasattr(os, "startfile"):  # Windows: default browser, also from a background shell
                    os.startfile(page)
                else:
                    webbrowser.open("file://" + page)
                print(f"QR code opened in your browser ({page}). Scan it from WhatsApp > Linked devices.")
                opened = True
        time.sleep(10)
    sys.exit("Timed out waiting for the scan. Run the command again for a new code.")


def main() -> None:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles: never crash on a non-ASCII character
        stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="WhatsApp bot on/off switch and QR linking")
    parser.add_argument("command", choices=["status", "on", "off", "qr", "unlink", "watch", "laptop-start", "laptop-stop"])
    parser.add_argument("--url", default=os.environ.get("SAATHI_URL", DEFAULT_URL))
    args = parser.parse_args()

    api = Api(args.url)
    api.login(admin_password())

    if args.command == "on":
        status = api.call("POST", "/internal/bots/whatsapp/start")
    elif args.command == "off":
        status = api.call("POST", "/internal/bots/whatsapp/stop")
    elif args.command == "unlink":
        status = api.call("POST", "/internal/whatsapp/unlink")
    elif args.command == "watch":
        try:
            watch(api)
        except KeyboardInterrupt:
            return
    elif args.command == "laptop-start":
        laptop_start(api)
        status = api.call("GET", "/internal/bots")
    elif args.command == "laptop-stop":
        laptop_stop(api)
        status = api.call("GET", "/internal/bots")
    elif args.command == "qr":
        show_qr(api)
        status = api.call("GET", "/internal/bots")
    else:
        status = api.call("GET", "/internal/bots")
    print(describe(status))


if __name__ == "__main__":
    main()
