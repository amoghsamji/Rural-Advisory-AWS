# Idea Brief: Gram Udyam Saathi

**Techfest 2026-27 · Campus to Cloud Hackathon sponsored by AWS**

**Live prototype:** https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/ · **Telegram bot:** https://t.me/Rural_Advisor_Bot · **Code:** https://github.com/amoghsamji/Rural-Advisory-AWS

> **In one line:** a villager sends a voice note in their own language, and Gram Udyam Saathi turns their business idea into a bank-ready project report, matched to the government credit schemes they qualify for.

---

## 1. The problem

India funds village businesses generously on paper:
- **PMEGP** gives a capital subsidy of up to **35%** to rural special-category applicants (guidelines of 07-12-2023; the scheme's approved period ended on 31-03-2026 and no continuation had been published by 15-12-2026, so Saathi flags these terms).
- **MUDRA** gives collateral-free loans up to ₹20 lakh.
- **National finance corporations** (NSFDC, NBCFDC, NSTFDC), lending through State Channelizing Agencies (SCAs), lend at **4–10%** a year, depending on the corporation, scheme and loan size.

The people these schemes are meant for rarely reach them. To apply, a dairy farmer, goat rearer or kirana owner needs a **Detailed Project Report (DPR)**: project cost against official unit costs, the loan structure, repayment terms and eligibility under each scheme. It's written in formal English and judged against benchmarks (such as NABARD unit costs) that the applicant has never seen.

So they do one of two things:
- **pay an agent** to prepare the paperwork, often a large share of the subsidy, or
- **borrow informally**: in rural Karnataka, **58.8%** of debt owed to non-institutional lenders carries **20% a year or more** (NSO AIDIS 2019, Statement 10).

The gap is measurable. NSO's All-India Debt & Investment Survey (NSS 77th round) found that **33.8%** of rural households' outstanding cash debt is still owed to non-institutional lenders. In Karnataka, **48.1%** of rural households are in debt, against 35.0% nationally.

## 2. Who it is for

| User | What they need | What they have |
|---|---|---|
| **Rural micro-entrepreneurs**: dairy, poultry, sheep and goat rearing, fisheries, beekeeping, sericulture, flour mills, kirana | A scheme they qualify for, and a report a bank will accept | A phone and voice notes, often in Kannada, Hindi, Telugu or Marathi rather than English |
| **SCA field officers** | Pre-checked applications they can verify on site and sanction | Paper files and manual checks today |

Our first deployment targets **Karnataka**, because the official NABARD unit-cost booklet the engine uses (2026-27) is Karnataka's. The scheme rules (PMEGP, MUDRA, national corporations) are national.

## 3. How it works

1. **Speak.** The user opens the Telegram bot, picks one of five languages and sends a voice note, for example *"मैं बेलगावी में दो गायों की डेयरी शुरू करना चाहती हूँ"* (I want to start a two-cow dairy in Belagavi). The bot replies by voice too.
2. **Answer.** Saathi asks only for what is still missing (project cost, age, social category, village or town, income, own money), a few related questions at a time. It never guesses a number, and it reads every detail back for the user to confirm.
3. **Match.** A deterministic finance engine applies official scheme rules: PMEGP subsidy slabs, the national corporations' loan tiers and income limits, and MUDRA categories. It checks the cost against the **NABARD Karnataka Unit Cost Booklet 2026-27** and flags large deviations.
4. **Receive.** The user gets a **DPR PDF** with their profile, the NABARD cost check, the concessional loan terms (amount, interest, instalments, moratorium), the other schemes they qualify for, and the **official source behind every number**. A spoken summary follows in their language.
5. **Verify.** The application reaches the **SCA field-officer portal**. The officer reviews it, captures the site's GPS location during the visit, verifies the applicant's own contribution, and approves, sends back or rejects it. The applicant is notified in the chat.

**AI for language, code for money.** The AI only understands what people say and writes the conversational replies. Every rupee comes from tested code and cited government sources. Where no official figure exists (for example a trade's expected income, needed for a 5-year cash flow), the report says *"not computed"* instead of inventing one.

## 4. A real example (from the live system)

A 32-year-old woman from an OBC family in a Belagavi village wants a 2-cow dairy costing ₹2,29,000. Saathi:
- confirms the cost matches the **NABARD unit cost** for 2 crossbred cows (₹2,29,000, booklet page 41)
- finds an **NBCFDC loan** of ₹1,94,650 at 8% (27 quarterly instalments of ₹9,400)
- finds a **PMEGP subsidy of ₹80,150** (35%, special category, rural)
- finds that she is eligible for a collateral-free **MUDRA** (Kishore) loan
- generates the DPR and archives it, encrypted, in Amazon S3

## 5. Impact

- **Cost:** removes the agent's fee for preparing a DPR.
- **Access:** voice-first, in five Indian languages, inside an app people already use. No forms and no English.
- **Cheaper credit:** a well-formed report with an official benchmark check is easier for a bank or SCA to sanction, which moves borrowers from informal loans (58.8% of that debt in rural Karnataka costs 20% a year or more) to concessional credit at 4–10% and subsidies.
- **Faster sanction:** officers receive structured, pre-checked proposals with a document checklist and GPS-tagged verification, instead of paper files.
- **Trust:** every figure is traceable to a government source, so neither the applicant nor the officer has to take an AI's word for a number. A weekly job re-checks each official page; if a figure disappears, that scheme's figures are withheld until re-verified.

## 6. Why most people should care

Most Indians either run a small business, depend on someone who does, or know someone who borrowed at a ruinous rate because the formal route was too hard. The government money for these people already exists. Gram Udyam Saathi is the missing last mile: it turns that money into something a farmer can actually claim, by talking to them in their own language.

## 7. What's next

- **WhatsApp:** the same engine already runs over WhatsApp as a feasibility pilot. Next is the official WhatsApp Business Platform, since most rural users are on WhatsApp.
- **More states:** add each state's NABARD unit-cost booklet and SCA rules.
- **Income benchmarks:** add official income norms, so the DPR can include DSCR and a 5-year cash flow from sourced figures.
- **Bank integration:** send the DPR straight to the lending branch or JanSamarth.
