# 🌾 Gram Udyam Saathi: Rural Enterprise Advisor on AWS

[![AWS](https://img.shields.io/badge/AWS-ap--south--1%20(Mumbai)-FF9900.svg)](https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/)
[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-0088cc.svg)](https://t.me/Rural_Advisor_Bot)
[![Tests](https://img.shields.io/badge/Tests-203%20passed-brightgreen.svg)](#tests)

**Live site:** https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/ · **Try the bot:** https://t.me/Rural_Advisor_Bot

Built for the **Techfest 2026-27 Campus to Cloud Hackathon sponsored by AWS**.
📄 [Idea brief](docs/hackathon/IDEA_BRIEF.md) · 🛠️ [Build summary](docs/hackathon/BUILD_SUMMARY.md)

A villager sends a **voice note in their own language**. Gram Udyam Saathi asks only what it still needs, matches them to the **government credit schemes** they qualify for (PMEGP, MUDRA, and NSFDC / NBCFDC / NSTFDC loans through State Channelizing Agencies), checks the cost against **NABARD unit costs**, and sends back a **bank-ready Detailed Project Report (DPR)**. The application then reaches a **field-officer portal** for GPS-tagged verification and sanction.

**AI for language, code for money:** the model understands people. Every rupee comes from tested rules and cited government sources.

---

## ☁️ Running on AWS

| Service | Role |
|---|---|
| **Amazon EC2** + Elastic IP | Runs the Dockerised app: Telegram worker, WhatsApp webhook, vector search, finance engine, website, officer portal |
| **Amazon API Gateway** (HTTP API) | Public HTTPS endpoint for the website and officer portal |
| **Amazon Polly** | Neural Hindi and Indian-English voice replies |
| **Amazon Bedrock** (Nova Lite) | Primary language model, with automatic fallback to Gemini, then templates |
| **Amazon S3** | Encrypted, private archive of every DPR |
| **AWS Systems Manager** | Parameter Store for secrets, Session Manager for shell access (no SSH port) |
| **Amazon CloudWatch Logs** | App logs |
| **AWS IAM** | One least-privilege instance role, no stored access keys |

Everything runs in **ap-south-1 (Mumbai)** and deploys with one re-runnable script: [`deploy/aws/deploy.sh`](deploy/aws/deploy.sh).

## 📱 Channels

| Channel | Status |
|---|---|
| **Telegram** ([@Rural_Advisor_Bot](https://t.me/Rural_Advisor_Bot)) | Live for everyone: text and voice, 5 languages |
| **WhatsApp** | Ready: the same conversation (text and voice, 5 languages, DPR PDF) through a linked-device gateway (Evolution API) that delivers to the app on AWS. Switched on for live demos (see [WhatsApp](#whatsapp)). Production will use the official WhatsApp Business Platform. Not affiliated with or endorsed by WhatsApp or Meta. |
| **Officer portal** (`/admin`) | Live, login required |

## 🧭 How it works

1. **Speak.** Pick ಕನ್ನಡ, हिंदी, తెలుగు, मराठी or English and send a voice note or text. The welcome is read aloud, and after a voice note every reply is spoken too.
2. **Answer.** The bot asks for the missing details in small groups (business, district, project cost, age, category, village or town, income, own money). It never guesses, and it reads everything back for confirmation.
3. **Match.** The finance engine applies official rules: PMEGP subsidy slabs, national-corporation loan tiers and income limits, MUDRA categories, and the NABARD unit-cost check.
4. **Receive.** Type `GENERATE DPR` to get a PDF with the applicant profile, cost check, loan terms, other schemes and the source of every number. It is archived to S3.
5. **Verify.** A field officer reviews the application, captures GPS at the site visit, and sanctions, sends back or rejects it. The applicant is notified in the chat.

Where no official figure exists (for example a trade's expected income, needed for DSCR and a 5-year cash flow), the DPR says **"not computed"** instead of estimating.

## 🗂️ Repository layout

```
app/
  main.py               FastAPI app: website, officer portal, APIs, Telegram worker start-up
  dialogue/             conversation state machine, grouped intake, chat formatting
  finance/              deterministic engine: PMEGP, national corporations, MUDRA, benchmarks, instalments
  ai/                   Bedrock client (primary), Gemini client (fallback), extraction, advisory text
  voice/                transcription, Polly / gTTS speech, text cleaning for speech
  dpr/                  DPR PDF generator
  retrieval/            embedded Qdrant + FastEmbed search over official documents
  telegram/ whatsapp/   channel clients and webhook parsing
  storage/              local + S3 DPR storage
  templates/            landing page, login, officer portal
data/                   official source documents, scheme rule JSON, NABARD unit costs
deploy/aws/             deploy.sh (AWS CLI) and user-data.sh (EC2 first boot)
docs/hackathon/         idea brief and build summary
tests/                  203 automated tests
```

## 🚀 Deploy to AWS

Prerequisites: an AWS CLI login, and a local `.env` with `TELEGRAM_BOT_TOKEN` (and optionally `GEMINI_API_KEY`).

```bash
bash deploy/aws/deploy.sh             # creates S3, SSM secrets, IAM role, security group, EC2, Elastic IP, API Gateway
bash deploy/aws/deploy.sh --update    # rebuilds the latest commit on the same instance (keeps database, DPRs, WhatsApp link)
bash deploy/aws/deploy.sh --redeploy  # replaces the instance with one built from the latest commit (starts empty)
```

The script prints the HTTPS URL. The site is up about 5 minutes later, once the image has built on the instance. Officer passwords are generated into SSM (`/rural-advisor/DEMO_OFFICER_PASSWORD`, `/rural-advisor/DEMO_ADMIN_PASSWORD`).

## <a id="whatsapp"></a>📲 WhatsApp: link a phone, switch it on and off

The WhatsApp bot **starts switched off**: a linked number answers every private chat it receives, so it is on only when you need it. Messages sent while it is off are never answered later.

```bash
aws login                              # the script reads the admin password from SSM
python scripts/whatsapp.py qr          # opens the QR in your browser; scan it from WhatsApp > Linked devices
python scripts/whatsapp.py on          # start answering
python scripts/whatsapp.py off         # stop
python scripts/whatsapp.py status      # on/off, and whether a phone is linked
python scripts/whatsapp.py unlink      # log the phone out (also switches the bot off)
```

**Where the gateway runs.** WhatsApp refuses to link a device that connects from a datacenter address, so linking from the gateway on EC2 fails. For demos the gateway runs on a laptop on a home or mobile connection, in Docker, and reaches the AWS app through a Cloudflare quick tunnel. Nothing is opened on the local network:

```bash
python scripts/whatsapp.py laptop-start   # start the laptop gateway + tunnel and point the AWS app at it
python scripts/whatsapp.py qr             # link the phone (once; it stays linked)
python scripts/whatsapp.py on             # ...demo...
python scripts/whatsapp.py laptop-stop    # bot off, app back to the server gateway, laptop gateway stopped
```

The tunnel URL changes when the tunnel restarts (for example after a reboot); run `laptop-start` again. The app keeps the gateway's address in its database (`POST/DELETE /internal/whatsapp/gateway`, admin only), so it survives app restarts.

The officer dashboard (`/admin`, admin login) has the same controls: **Link phone (QR)**, **Start / Stop WhatsApp** and **Unlink phone**. While the bot is on and a phone is linked, the website shows an **Open on WhatsApp** button with that number; when it is off, the button disappears. The gateway reaches the app over the private Docker network, and the webhook only accepts posts carrying a secret token derived from `EVOLUTION_API_KEY`.

## 💻 Run locally

```bash
cp .env.example .env          # add TELEGRAM_BOT_TOKEN, optionally GEMINI_API_KEY
docker build -t rural-advisor .
docker run -p 8000:8000 --env-file .env rural-advisor
```

Open http://localhost:8000. Local demo logins are `officer.belagavi@sca.gov.in` / `Officer@123` and `admin@sca.gov.in` / `Admin@123`; deployed instances use random passwords from SSM.

## <a id="tests"></a>✅ Tests

```bash
docker run --rm -v "$PWD:/src" -w /src rural-advisor python -m pytest -q
```

1,390 tests (including 1,167 scheme-matrix cases) cover the finance rules, source freshness, scheme eligibility, conversation flow, voice handling, Telegram and WhatsApp parsing, and DPR generation. Tests switch off Bedrock, Polly and S3.

## 📚 Data sources

- NABARD Karnataka Regional Office, Unit Cost Booklet 2026-27
- Ministry of MSME, PMEGP Revised Guidelines dated 07-12-2023 (approved period ended 31-03-2026; flagged as expired)
- NSFDC, NBCFDC and NSTFDC loan and eligibility pages
- PIB / Ministry of Finance, PMMY (MUDRA) limits (29 Oct 2024)
- NSO, All-India Debt & Investment Survey, NSS 77th round
- RBI Priority Sector Lending Master Directions 2025 (context only)

The flour mill figure comes from a non-government 2020 project report and is labelled as such; retrieval never serves it as official evidence.

### Keeping the terms current

Each source in [`data/manifests/sources_manifest.json`](data/manifests/sources_manifest.json) records its exact official URL, a SHA-256 of the saved copy, an archive.org snapshot, and `watch_phrases`: the exact wording of the figures we use. Each rule file in `data/processed/schemes/` has a `verification` block: source date, `valid_until`, review interval, `last_verified_on` and a log of who verified it and when.

- **Weekly live check** (`SOURCE_CHECK_ENABLED=true`, on by default on AWS): re-downloads every official page and confirms each watched phrase is still there. Run it by hand with `python scripts/check_sources.py` (`--offline` checks the saved copies only, `--archive` refreshes the archive.org snapshots).
- **Status per scheme** (`app/sources/status.py`): `CURRENT`, `REVIEW_DUE` (not confirmed for 90 days), `EXPIRED` (past `valid_until`; shown with a warning) or `SOURCE_CHANGED` (a watched figure vanished; the scheme's figures are withheld until a person re-verifies them and the maintainer is alerted on Telegram via `SOURCE_ALERT_TELEGRAM_CHAT_ID`).
- Every bot answer, DPR and the website show the "terms checked on" date; the website's Sources section (`/#sources`) and `GET /api/sources/status` list each scheme's links, archived copies and verification log.
- `python scripts/scheme_matrix_report.py` runs 141,132 applicant combinations against an independent oracle typed from the official pages and writes [`docs/SCHEME_MATRIX_REPORT.md`](docs/SCHEME_MATRIX_REPORT.md).

**When a page changes:** compare the live page with the saved copy, update the rule file and saved copy, add a `verification_log` entry with your name and date, update the manifest hash and `watch_phrases`, then run `python scripts/check_sources.py` and the tests.

Source lineage is documented in [`docs/`](docs/). Earlier design notes from the original project are kept in [`docs/LEGACY_DESIGN_NOTES.md`](docs/LEGACY_DESIGN_NOTES.md).

> Advisory output is guidance, not a loan sanction. Final approval rests with the bank or agency.
