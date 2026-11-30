# Build Summary: Gram Udyam Saathi on AWS

**Live prototype:** https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/ · **Telegram bot:** https://t.me/Rural_Advisor_Bot · **Code:** https://github.com/amoghsamji/Rural-Advisory-AWS · **Region:** ap-south-1 (Mumbai)

---

## 1. Architecture

```
 Entrepreneur (Telegram voice / text;              Field officer / judges (browser)
 WhatsApp feasibility pilot)                                │ HTTPS
            │                                       Amazon API Gateway (HTTP API)
            ▼                                               ▼  HTTP :80 (Elastic IP)
 ┌──────────────────────── Amazon EC2 (t3.small, Amazon Linux 2023, Docker) ────────────────────────┐
 │  FastAPI app                                                                                     │
 │   ├─ Telegram long-polling worker ── conversation state machine (5 languages, voice mode)        │
 │   ├─ WhatsApp gateway (Evolution API + Postgres, private containers) ── feasibility pilot        │
 │   ├─ Deterministic finance engine (PMEGP / NSFDC / NBCFDC / NSTFDC / MUDRA rules, instalments)   │
 │   ├─ Embedded Qdrant + FastEmbed search over NABARD / MoMSME / NSO source documents             │
 │   ├─ DPR PDF generator (ReportLab) · SQLite applications database                               │
 │   └─ Public website + SCA field-officer portal                                                   │
 └───────┬──────────────────┬──────────────────┬──────────────────┬──────────────────┬──────────────┘
         ▼                  ▼                  ▼                  ▼                  ▼
  Amazon Bedrock      Amazon Polly        Amazon S3       SSM Parameter Store   CloudWatch Logs
  (Nova Lite, APAC    (neural Hindi /     (encrypted DPR   (bot token, keys,     (app + gateway
   inference profile)  Indian English)     archive)         officer passwords)    container logs)
                   ── all accessed through one IAM instance role; no access keys anywhere ──
```

## 2. AWS services used, and why

| Service | What it does here | Why this choice |
|---|---|---|
| **Amazon EC2** (t3.small, AL2023) + **Elastic IP** | Runs the Dockerised app: Telegram worker, WhatsApp gateway, vector search, finance engine, website and officer portal | The bot holds a long-poll connection and keeps a local vector index, embedding model and SQLite file. One always-on instance suits that better than per-request functions. The Elastic IP keeps the address stable through Demo Day. |
| **Amazon API Gateway** (HTTP API) | Public **HTTPS** endpoint for the website and officer portal, proxying every path to the instance | A TLS-secured AWS URL with no certificate or domain to manage. Officer logins never travel over plain HTTP. |
| **Amazon Polly** (neural voice *Kajal*, hi-IN / en-IN) | Spoken replies for Hindi and English users, including the welcome, every question and the DPR confirmation | Many target users prefer listening to reading. Neural voices sound natural. Polly has no Kannada, Telugu or Marathi voices yet, so those languages use gTTS. |
| **Amazon Bedrock** (Amazon Nova Lite, `apac.` cross-region inference profile) | Primary model for understanding free-form answers and writing conversational replies | Low cost per call, multilingual, called from Mumbai with the instance role, so there is no API key to manage. It never produces a number that reaches the DPR. *(Status: see §6.)* |
| **Amazon S3** | Private, encrypted (SSE-S3) archive of every generated DPR | Reports survive instance replacement. Public access is blocked at the bucket level. |
| **AWS Systems Manager**: Parameter Store and Session Manager | SecureString storage for the Telegram token, the fallback AI key, the session-signing key, the WhatsApp gateway key and randomly generated officer passwords. Session Manager gives shell access. | No secrets in the repo, the image or the boot script; the instance reads them at boot through its role. Session Manager means no SSH port is open. |
| **Amazon CloudWatch Logs** | Container logs from the app (`/rural-advisor/app`) and the WhatsApp gateway (`/rural-advisor/evolution`) | Debugging the live bot without logging in to the server. |
| **AWS IAM** | One least-privilege instance role: Bedrock invoke, Polly synthesize, get/put on one bucket, read one SSM path, write two log groups | No long-lived access keys anywhere. The role cannot even list the bucket. |

**Cost:** one t3.small, a 20 GB gp3 disk, an Elastic IP, and pay-per-request API Gateway, Polly and S3. That's roughly US$20–25 a month, covered by the account's AWS Free Tier credits.

## 3. What users can do today, and why it falls short

We looked at how a rural entrepreneur gets a scheme-linked loan today before deciding what to build:

| Existing route | What it offers | Why it falls short for our users |
|---|---|---|
| **Agents and consultants** who prepare DPRs | A ready report | They charge a fee or a cut of the subsidy, and the applicant can't check the numbers. |
| **Government portals** (KVIC PMEGP portal, Udyamimitra, JanSamarth) | Official applications for the schemes | Long forms, mostly in English or Hindi. They assume the applicant already has a project report and knows which scheme fits. |
| **Bank branch visits** | Direct application | Multiple trips, and the branch still asks for a DPR. Scheme matching depends on the staff member. |
| **Generic AI chatbots** | Conversational help in many languages | They can't apply scheme rules reliably and can invent subsidy amounts or interest rates. That's unacceptable in a loan document. |

What none of them combines: **voice in the user's language + correct scheme rules + a report a bank accepts + a hand-off to the verifying officer.** That combination is what we built.

## 4. Options we weighed for the build

| Decision | Options considered | What we chose, and why |
|---|---|---|
| **User channel** | Native app · web form · SMS/IVR · WhatsApp (official API) · WhatsApp (linked-device gateway) · Telegram | **Telegram as the live channel:** free bot API, voice notes built in, no business approval, and judges can try it immediately. **WhatsApp as a feasibility pilot** through a linked-device gateway, to prove the flow works on the app most rural users have. The official WhatsApp Business Platform is the production path, and the webhook already parses its format. |
| **Compute** | AWS Lambda · ECS Fargate · Elastic Beanstalk · EC2 | **EC2:** the long-poll worker, embedded vector index and embedding model need an always-on process with local disk. Lambda would mean cold starts and package-size limits for the embedding model; Fargate adds cost and complexity for a single service. |
| **HTTPS front door** | Amazon CloudFront · Application Load Balancer + ACM · Let's Encrypt on the instance · API Gateway | **API Gateway HTTP API:** an HTTPS AWS URL with no domain or certificate to manage, and pay per request. (CloudFront was our first choice but was unavailable while AWS verified our new account; ALB+ACM needs a custom domain and has a fixed hourly cost.) |
| **Language model** | Bedrock (Nova Lite, Claude) · Gemini API · self-hosted open model | **Bedrock Nova Lite as primary,** for low cost, multilingual output and IAM-based access. **Gemini as automatic fallback,** then fixed templates, so the bot always answers. A self-hosted model would not fit the instance or the budget. |
| **Speech output** | Amazon Polly · gTTS · other cloud TTS | **Polly** neural voices for Hindi and English. **gTTS** for Kannada, Telugu and Marathi, which Polly doesn't cover yet. |
| **Speech input** | Amazon Transcribe · Gemini audio · on-device | **Gemini audio** for voice notes, because it transcribes short Indic-language notes synchronously. Amazon Transcribe streaming is on the roadmap. |
| **Who does the money maths** | LLM-generated figures · rules in code | **Rules in code.** Loan caps, subsidy slabs, instalments and eligibility are computed in Python and covered by automated tests. With `REAL_DATA_ONLY=true`, a figure without an official source is reported as "not available", never estimated. |
| **Knowledge retrieval** | Amazon OpenSearch Serverless · Bedrock Knowledge Bases · embedded Qdrant | **Embedded Qdrant + FastEmbed:** the source corpus is small (government booklets and guidelines). Embedded search costs nothing extra; OpenSearch Serverless has a minimum capacity charge. |
| **Database** | Amazon RDS (Postgres) · DynamoDB · SQLite on EBS | **SQLite on an encrypted EBS volume** for the prototype (one writer, low volume). The data layer is SQLAlchemy, so moving to RDS is a configuration change. |
| **Secrets** | Secrets Manager · Parameter Store · environment files | **Parameter Store SecureStrings:** free for standard parameters, IAM-scoped, read at boot. |
| **Infrastructure as code** | CloudFormation / CDK · Terraform · AWS CLI script | **One idempotent AWS CLI script** (`deploy/aws/deploy.sh`), fastest to write and review within the hackathon. It creates the bucket, secrets, IAM role, security group, instance, Elastic IP and API Gateway, and can be re-run safely. CDK is the next step. |

## 5. Key engineering decisions

1. **AI for language, code for money.** The model understands answers and writes conversational text. It never produces a figure that reaches the DPR. Edge cases are tested, for example the ₹1,40,000 tier boundary, where a ₹1.25 lakh statutory cap overrides a naive 90% calculation.
2. **Cited sources only.** Unit costs come from the NABARD Karnataka Unit Cost Booklet 2026-27, and scheme rules from MoMSME PMEGP guidelines, NSFDC/NBCFDC/NSTFDC terms and PIB MUDRA notices. Every DPR lists the source of each figure.
3. **Ask, never assume.** The bot asks every required question, groups related questions, reads all details back, and only builds the DPR after the user confirms.
4. **Voice-first.** The welcome is always spoken. Once a user sends a voice note, every later reply is spoken too. Emoji and formatting are stripped before speech, so nothing odd is read aloud.
5. **Human in the loop.** A field officer verifies on site (GPS-tagged) and makes the decision. Saathi prepares the case; it doesn't approve loans.
6. **Secure by default.** HTTPS for the website and portal, no SSH port, IMDSv2 required, encrypted disk and bucket, random officer passwords in SSM, and one least-privilege role.
7. **Graceful degradation.** Bedrock → Gemini → templates for language, and Polly → gTTS for voice. The bot keeps working when a provider is unavailable.

## 6. Status and honest limits at submission

- **Live:** the website, officer portal and Telegram bot (text and voice, five languages); the DPR generation and S3 archive; Polly voice replies; and CloudWatch logging, all verified end to end on the deployed stack.
- **Amazon Bedrock:** the integration is built and was tested successfully from our account during setup. AWS then placed the new account under verification, which set its Bedrock quotas to zero. A support case and a quota request are open. Until access returns, the app falls back to Gemini automatically, so the bot keeps working, and it switches back to Bedrock with no code change.
- **WhatsApp:** a feasibility pilot through a linked-device gateway, not the official WhatsApp Business Platform yet.
- **5-year cash flow and DSCR:** the engine can compute them, but no official source publishes expected income per trade, so the DPR shows them as "not computed" rather than using guessed figures.
- **Coverage:** NABARD unit costs for Karnataka (8 allied activities plus a flour-mill model). Other trades get scheme matching but no benchmark check.

## 7. Quality

- **203 automated tests**: finance rules, scheme eligibility, conversation flow, voice handling, Telegram and WhatsApp parsing, DPR generation.
- **End-to-end runs on the deployed stack:** Hindi voice conversation → Polly voice replies → DPR → S3 archive.
- **Officer workflow tested:** review → GPS capture → sanction, with the applicant notified.

## 8. What we changed for this hackathon

- **Bedrock client** (Converse API) as the primary model, with Gemini and template fallbacks.
- **Amazon Polly** neural voice for Hindi and English; a spoken welcome; voice mode; emoji and markdown stripped before speech.
- **S3 archive** for every DPR.
- **AWS deployment automation** (`deploy/aws/`): EC2, Elastic IP, API Gateway HTTPS, SSM secrets, CloudWatch logs and the IAM role.
- **Public website** at `/`, with the officer portal at `/admin`.
- **WhatsApp feasibility pilot** on the same EC2 instance.
- **Conversation fixes:** Hindi statements were being treated as questions; replies now use chat-safe formatting.
