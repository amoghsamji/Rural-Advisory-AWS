# Idea Brief: Gram Udyam Saathi

**Techfest 2026-27 · Campus to Cloud Hackathon sponsored by AWS**

**Live prototype:** https://gnq1a11oqi.execute-api.ap-south-1.amazonaws.com/ · **Telegram bot:** https://t.me/Rural_Advisor_Bot · **Code:** https://github.com/amoghsamji/Rural-Advisory-AWS

---

## The problem

India has generous credit schemes for village businesses: PMEGP (up to 35% capital subsidy in rural areas), MUDRA collateral-free loans, and concessional State Channelizing Agency loans at 6.5–8%. The people they are meant for rarely get them.

To apply, a dairy farmer, kirana owner, tailor or goat rearer needs a **Detailed Project Report (DPR)**: unit costs, a 5-year cash flow, EMI and a Debt Service Coverage Ratio (DSCR). These are written in formal English, prepared by chartered accountants or agents who charge for it, and judged against benchmarks (such as NABARD unit costs) that the applicant has never seen.

So they do one of two things:
- pay an agent, often a large share of the subsidy, or
- borrow from a money-lender at 36–60% a year.

NSO's All-India Debt & Investment Survey (NSS 77th round) shows the gap. About a third (33.8%) of rural households' outstanding cash debt is still owed to non-institutional lenders. In Karnataka, 48.1% of rural households are in debt, against 35.0% nationally.

## Who it is for

- **Rural micro-entrepreneurs** starting or growing an allied-agriculture or village business: dairy, poultry, sheep and goat rearing, fisheries, beekeeping, sericulture, flour mills.
- People who are comfortable with a phone and voice notes but **not with English forms**: Kannada, Hindi, Telugu, Marathi and English speakers.
- **Field officers** at State Channelizing Agencies, who verify applications on the ground and today do it on paper.

## How it works

1. **Speak.** The user opens the Telegram bot, picks a language and sends a voice note or text, for example: "I want to start a 2-cow dairy in Belagavi for 2 lakh." The same flow also runs on WhatsApp as a feasibility pilot, ahead of a move to the official WhatsApp Business Platform.
2. **Answer.** The bot asks only for what is missing (trade, district, project cost, age, social category) and never guesses a number.
3. **Match.** A deterministic Python finance engine applies official scheme rules: PMEGP subsidy ceilings, SCA loan tiers (for example, the ₹1.25 lakh cap on micro-finance loans), margin money and moratoriums. It compares the user's cost to the **NABARD Unit Cost Booklet 2026-27** and flags anything far off.
4. **Receive.** The bot sends back a **bank-ready DPR PDF** with a 5-year cash flow, EMI schedule and DSCR, plus a short spoken summary in the user's language.
5. **Verify.** The application appears on a field-officer dashboard for geo-tagged inspection and sanction.

**The AI handles the conversation, never the money.** Amazon Bedrock understands free-form answers in five languages and writes the advice. Every rupee figure comes from tested code grounded in cited government sources, so the model cannot invent a subsidy or an EMI.

## Impact

- **Cost:** removes the agent fee for preparing a DPR, which is often several thousand rupees or a cut of the subsidy.
- **Access:** voice-first, in the user's language, on an app they already use. No forms and no English.
- **Better loans:** a well-formed DPR with an official benchmark comparison is easier for a bank to sanction, which moves borrowers from money-lenders to 6.5–8% concessional credit.
- **Faster sanction:** field officers get structured, pre-checked proposals instead of paper files.

## Why it matters to most people

Most Indians either run a small business, depend on someone who does, or know someone who borrowed at a ruinous rate because the formal route was too hard. Government money for these people already exists. Gram Udyam Saathi is the missing last mile: it turns that money into something a farmer can actually claim, by talking to them in their own language.
