# Build Summary: Gram Udyam Saathi on AWS

**Live prototype:** https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/ · **Code:** https://github.com/amoghsamji/Rural-Advisory-AWS · **Region:** ap-south-1 (Mumbai)

## Architecture

```
 Farmer (Telegram voice/text)            Judges / officers (browser)
            │                                       │
            │                                       ▼  HTTPS
            │                         Amazon API Gateway (HTTP API)
            ▼                                       ▼  HTTP :80 (Elastic IP)
 ┌──────────────────────── Amazon EC2 (t3.small, Amazon Linux 2023, Docker) ────────────────────────┐
 │  FastAPI app                                                                                     │
 │   ├─ Telegram long-polling worker ── dialogue state machine (5 languages)                        │
 │   ├─ Deterministic finance engine (PMEGP / SCA / MUDRA rules, EMI, DSCR, 5-yr cash flow)          │
 │   ├─ Embedded Qdrant + FastEmbed RAG over NABARD / MoMSME / NSO source documents                  │
 │   ├─ DPR PDF generator (ReportLab)                                                               │
 │   └─ Landing page + field-officer dashboard                                                      │
 └───────┬──────────────────┬──────────────────┬──────────────────┬──────────────────┬──────────────┘
         ▼                  ▼                  ▼                  ▼                  ▼
  Amazon Bedrock      Amazon Polly        Amazon S3       SSM Parameter Store   CloudWatch Logs
  (Nova Lite, APAC    (neural Hindi /     (encrypted DPR   (bot token, API key,  (container logs via
   inference profile)  Indian English)     archive)         officer passwords)    awslogs driver)
                    ── all accessed through one IAM instance role; no keys on disk ──
```

## AWS services used, and why

| Service | What it does here | Why this choice |
|---|---|---|
| **Amazon Bedrock** (Amazon Nova Lite via the `apac.` cross-region inference profile) | Understands farmers' free-form answers in Kannada, Hindi, Telugu, Marathi and English. Extracts trade, district and amounts as JSON, and writes the advisory text. | Low cost per call, strong Indic multilingual output, and called from Mumbai with no API key to manage. The model only handles language: all figures come from deterministic code, so model mistakes can't change the money. |
| **Amazon Polly** (neural voice Kajal, hi-IN / en-IN) | Spoken replies for Hindi and English users. | Many users prefer listening to reading. Neural voices sound natural. Kannada, Telugu and Marathi fall back to gTTS, because Polly does not yet offer those languages. |
| **Amazon EC2** (t3.small, AL2023) + **Elastic IP** | Runs the Dockerised FastAPI app, the Telegram polling worker, embedded Qdrant and the dashboards. | The bot holds a long-poll connection and keeps a local vector index and SQLite file, which suits one always-on instance better than per-request functions. The Elastic IP gives a stable URL through Demo Day. |
| **Amazon API Gateway** (HTTP API) | Public HTTPS endpoint for the landing page and officer dashboard, proxying every path to the instance. | Gives a TLS-secured AWS URL for officer logins without managing certificates on the box. |
| **Amazon S3** | Durable, encrypted (SSE-S3), fully private archive of every generated DPR PDF. | Reports survive instance replacement. Public access is blocked at the bucket level. |
| **AWS Systems Manager Parameter Store** | SecureString storage for the Telegram token, the fallback Gemini key, the session signing key and randomly generated officer passwords. | No secrets in the repo, the AMI or user-data. The instance reads them at boot through its role. |
| **AWS Systems Manager Session Manager** | Shell access to the instance. | No SSH port open. The security group allows only HTTP 80. |
| **Amazon CloudWatch Logs** | Container stdout/stderr in log group `/rural-advisor/app`. | Debugging the live bot without logging into the box. |
| **AWS IAM** | One least-privilege instance role: Bedrock invoke, Polly synthesize, put/get on one bucket, read one SSM path, write one log group. | No long-lived access keys anywhere. |

## Key engineering decisions

1. **LLM for language, code for money.** Loan caps, subsidies, EMI (reducing balance), DSCR and the 5-year projection are computed in Python and covered by automated tests, including edge cases such as the ₹1,40,000 tier boundary where the ₹1.25 lakh statutory cap overrides a naive 90% calculation. Bedrock never produces a number that reaches the PDF.
2. **Grounded in cited sources.** Unit costs come from the NABARD Karnataka Unit Cost Booklet 2026-27 and scheme rules from MoMSME PMEGP guidelines. Each DPR cites its source. With `REAL_DATA_ONLY=true`, trades without an official benchmark return "data not available" instead of a guess.
3. **Provider fallback.** Bedrock is primary. If a call fails, the app falls back to Gemini, then to deterministic templates, so the bot always answers.
4. **One-command, re-runnable deploy.** `deploy/aws/deploy.sh` creates the bucket, secrets, IAM role, security group, instance, Elastic IP and API Gateway HTTPS endpoint, and is safe to run again. `--redeploy` swaps in a fresh instance built from the latest commit.
5. **Free-plan friendly.** One small instance, a pay-per-call model and a few MB of S3, well within the AWS Free Plan credits.

## What changed for this hackathon

- Added an Amazon Bedrock client (Converse API) as the primary LLM, with Gemini kept as fallback (`app/ai/bedrock_client.py`, `app/ai/llm_client.py`).
- Added Amazon Polly neural voice for Hindi and English (`app/voice/voice_service.py`).
- Added an S3 archive for DPRs (`app/storage/local_storage.py`).
- Added a public landing page at `/`. The officer dashboard moved to `/admin`.
- Demo account passwords now come from SSM in production instead of hard-coded defaults.
- Added AWS deploy automation (`deploy/aws/`).
- **WhatsApp feasibility pilot:** the same conversation engine runs over WhatsApp through a linked-device gateway (Evolution API) in private containers on the EC2 instance. It shows the flow works on the channel most rural users already have. Production will move to the official WhatsApp Business Platform (Meta Cloud API or AWS End User Messaging Social); the webhook already parses the official format.
