"""
Switch the WhatsApp bot on and off, and link a phone by QR code, from your own computer.

    python scripts/whatsapp.py status   # is it on? is a phone linked?
    python scripts/whatsapp.py on       # start answering WhatsApp messages
    python scripts/whatsapp.py off      # stop (messages sent while off are never answered)
    python scripts/whatsapp.py qr       # show the QR code in your browser and wait until the phone is linked
    python scripts/whatsapp.py unlink   # log the phone out of the gateway (and switch the bot off)

It talks to the live site as the admin officer, exactly like the officer dashboard does. The admin password
is read from SSM Parameter Store with your AWS CLI login (run `aws login` first), or from the
SAATHI_ADMIN_PASSWORD environment variable. Standard library only: no pip install needed.

Options: --url (or SAATHI_URL) to target another server, e.g. --url http://localhost:8000
"""
import argparse
import json
import os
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


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.token = None

    def call(self, method: str, path: str, body=None, timeout: int = 35):
        data = json.dumps(body).encode() if body is not None else None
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
        except urllib.error.URLError as e:
            sys.exit(f"Cannot reach {self.base}: {e.reason}")

    def login(self, password: str):
        self.token = self.call("POST", "/auth/login", {"email": ADMIN_EMAIL, "password": password})["access_token"]


def admin_password() -> str:
    if os.environ.get("SAATHI_ADMIN_PASSWORD"):
        return os.environ["SAATHI_ADMIN_PASSWORD"]
    try:
        out = subprocess.run(["aws", "ssm", "get-parameter", "--with-decryption", "--region", REGION,
                              "--name", SSM_PASSWORD, "--query", "Parameter.Value", "--output", "text"],
                             capture_output=True, text=True, timeout=60, env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    except FileNotFoundError:
        sys.exit("AWS CLI not found. Set SAATHI_ADMIN_PASSWORD instead.")
    if out.returncode != 0:
        sys.exit("Could not read the admin password from SSM. Run `aws login` first, or set SAATHI_ADMIN_PASSWORD.\n"
                 + out.stderr.strip())
    return out.stdout.strip()


def describe(status: dict) -> str:
    wa = status["whatsapp"]
    link = {"open": "phone linked", "connecting": "waiting for QR scan", "close": "no phone linked",
            None: "gateway unreachable"}.get(wa.get("link_state"), wa.get("link_state"))
    switch = "ON  (answering new messages)" if wa["running"] else "OFF (messages are ignored)"
    lines = [f"WhatsApp bot: {switch}", f"Gateway:      {link}"]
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
        res = api.call("GET", "/internal/whatsapp/qr")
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
    parser.add_argument("command", choices=["status", "on", "off", "qr", "unlink"])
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
    elif args.command == "qr":
        show_qr(api)
        status = api.call("GET", "/internal/bots")
    else:
        status = api.call("GET", "/internal/bots")
    print(describe(status))


if __name__ == "__main__":
    main()
