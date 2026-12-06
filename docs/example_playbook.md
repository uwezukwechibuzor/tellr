# FlowCRM Master Sales Playbook — Q1 2026
**Owner:** Revenue Operations & Sales Enablement  
**Audience:** SDRs, Account Executives (AEs), Sales Managers  
**Version:** 4.2 (Internal Onboarding & Reference Edition)  

> **Tellr chunking note:** This file uses `##` and `###` headings to mark section boundaries.
> Tellr's markdown-aware chunker splits on those headings first — each section becomes its own
> chunk. Sections longer than 150 words are sub-chunked with a 30-word overlap, and every
> sub-chunk is prefixed with its heading so the LLM always knows which section it came from.
> Keep each section focused on one topic to get the most precise coaching tips.

---

## 1. Company & Org Context

### Mission & Positioning
FlowCRM is the operating system for mid-market B2B sales teams (10–200 reps) that have outgrown spreadsheets and Pipedrive, but refuse to spend $100k+ and six months implementing Salesforce. We deliver pipeline visibility, automated AI deal scoring, and accurate revenue forecasting in 24 hours.

### Revenue Team Structure
* **SDRs (Sales Development Reps):** Outbound prospecting and inbound lead qualification. Quota: 18 SQLs (Sales Qualified Leads) per month.
* **Mid-Market AEs (10–50 seats):** Full-cycle closing for Starter and Growth tiers. Quota: $65,000 ARR per quarter.
* **Commercial AEs (51–200 seats):** Full-cycle closing for Growth and Enterprise tiers. Quota: $120,000 ARR per quarter.
* **Solutions Engineers (SEs):** Join calls for accounts >40 seats or custom API/SSO requirements.
* **Customer Success Managers (CSMs):** Own onboarding (1-day setup) and renewals post-signature.

### Territories & Lead Routing
* **Inbound Leads:** Assigned round-robin via Chili Piper based on company headcount (<50 seats -> MM AE; 50+ seats -> Commercial AE). SLA: Must contact within 5 minutes.
* **Outbound Accounts:** Named account lists assigned quarterly in CRM. Account ownership locks for 90 days after logged activity.

### Compensation & Discount Escalation
* **Base/Variable Split:** 50/50 OTE (On-Target Earnings).
* **Commission Accelerators:** 1.25x commission rate once 100% of quarterly quota is hit; 1.5x above 125%.
* **Discount Approval Matrix:**
  * *Standard Annual Discount (20% off):* Pre-approved for all AEs.
  * *10% Additional Discretionary Discount:* Requires Sales Manager approval in Slack (`#deal-desk`).
  * *>30% Total Discount or Custom Payment Terms:* Requires VP of Sales + Finance sign-off.

---

## 2. Full Sales Methodology (MEDDPICC)
Every opportunity in Stage 2 or higher must have all MEDDPICC fields populated in our CRM before forecasting.

* **M — Metrics:** Quantifiable business impact (e.g., *"Save 3 hrs/rep/week on admin"* or *"Increase win rate by 18%"*).
* **E — Economic Buyer (EB):** The person with budget authority (typically VP of Sales, CRO, or CFO). Must engage before Stage 4.
* **D — Decision Criteria:** Technical, financial, and vendor requirements (e.g., SOC2 Type II, native Slack sync, <1 week rollout).
* **D — Decision Process:** Exact steps from demo to signature (Security review -> Pilot -> Legal redlines -> Board/CFO sign-off).
* **P — Paper Process:** Order form review, MSA redlines, vendor onboarding portal, and payment method (ACH vs. Credit Card).
* **I — Identify Pain:** The specific operational failure costing them revenue today (e.g., *"Forecasts miss by 30% every quarter"*).
* **C — Champion:** An internal advocate who sells FlowCRM when you aren't in the room.
* **C — Competition:** Who else is in the deal (Salesforce, HubSpot, Pipedrive, or "Do Nothing").

---

## 3. End-to-End Sales Process & Stage Gates

| Stage | Name | Probability | Required Exit Criteria (Before Moving Forward) |
| :--- | :--- | :--- | :--- |
| **1** | **Discovery** | 10% | Completed 30-min discovery call; Pain & Metrics identified; Next meeting booked. |
| **2** | **Technical Demo** | 25% | Tailored demo delivered to Champion; Decision Criteria documented; SE engaged (if >40 seats). |
| **3** | **Trial / Validation** | 50% | 14-day sandbox trial launched with at least 3–5 client reps; Economic Buyer identified. |
| **4** | **Proposal / Negotiation** | 75% | Pricing & Order Form sent; Economic Buyer attended live readout; Paper Process confirmed. |
| **5** | **Closed Won** | 100% | Signed DocuSign received; Accounting notified; CS Handoff Form submitted. |

### Customer Success Handoff Protocol
Within **4 hours** of a deal moving to Closed Won, the AE must complete the `CS Handoff Tab` in CRM (recording key pain points, promised timeline, and technical stack) and introduce the dedicated Onboarding Manager via email within 24 hours.

---

## 4. Discovery & Live Call Execution

### Discovery Rules (First 10 Minutes)
Never show slides or product UI before asking at least three diagnostic questions:
1. *"Walk me through how your team manages your pipeline today—what does a typical Monday pipeline review look like?"*
2. *"When a deal slips out of the quarter, how early do you usually see it coming?"*
3. *"How many hours a week are your reps spending manually logging notes instead of selling?"*
4. *"What triggered you to look at changing CRMs right now rather than six months from now?"*

### Pricing & Packaging Reference

| Plan | Annual Price | Monthly Price | Target Segment & Inclusions |
| :--- | :--- | :--- | :--- |
| **Starter** | $49/seat/mo | $61/seat/mo | 10–25 reps. Core pipeline, email sync, basic reporting. |
| **Growth** | $79/seat/mo | N/A (Annual only) | 25–100 reps. **Most Popular.** Adds AI Deal Scoring, forecasting, Slack alerts. |
| **Enterprise** | Custom | N/A (Annual only) | 100+ reps. Adds SSO/SAML, custom API limits, dedicated TAM, SLA guarantees. |

*Rule:* Anchor on ROI before sharing numbers. Never offer a discount on the first call.

### Competitive Battlecards & Objection Scripts
* **Objection: "Too expensive / Out of budget"**
  * *Pivot:* Acknowledge budget, then quantify admin waste. *"If 20 reps spend 3 hours/week on CRM hygiene, that's 60 hours/week of paid selling time lost. Eliminating 70% of that pays for Growth tier twice over. What's your current spend per seat?"*
* **Objection: "Revisit next quarter"**
  * *Pivot:* Uncover hidden risk and offer a zero-friction trial. *"If forecasting gaps cost you two slipped deals this quarter, waiting costs far more than the license. Let's run a free 14-day trial with 5 reps so you have hard ROI data before next quarter starts."*
* **Vs. Salesforce:** Emphasize **Speed & TCO**. $0 implementation vs. $50k–$150k; 1-day setup vs. 6 months; no full-time admin required.
* **Vs. HubSpot:** Emphasize **Outbound & Forecasting Depth**. Purpose-built for complex multi-stakeholder B2B deals without tier-upgrade price traps.
* **Vs. Pipedrive:** Emphasize **Scale & AI**. Native AI deal scoring and executive roll-up forecasting without needing third-party plugins.

---

## 5. Tech Stack & CRM Hygiene Rules

### Required Sales Stack
* **CRM:** FlowCRM (Internal Dogfooding Instance) — Source of truth for all pipeline data.
* **Call Recording:** Tellr — Auto-joins all Zoom/Google Meet calls; live playbooks enabled.
* **Outreach:** Apollo.io — Cold email sequences and LinkedIn task automation.
* **Contracting:** DocuSign + PandaDoc — Order forms and MSA redlines.

### Non-Negotiable Hygiene Standards
1. **No Next Step = Dead Deal:** Every open opportunity in Stages 1–4 must have a scheduled calendar event in the `Next Step Date` field. Deals without a future date are automatically flagged red in Friday pipeline reviews.
2. **Same-Day Logging:** Call summaries and updated MEDDPICC notes must be synced from Tellr within 2 hours of call completion.
3. **Forecast Categories:**
   * *Commit:* Signed order form in hand or verbal commit from EB with Paper Process scheduled this month.
   * *Best Case:* Trial successful, EB engaged, closing this quarter if legal finishes on schedule.
   * *Pipeline:* Active evaluation, closing next quarter or later.
4. **Friday Forecast Lock:** All deal amounts, close dates, and forecast categories must be updated every Friday by **2:00 PM EST** ahead of the Monday executive forecast roll-up.

---

## 6. Collateral, Proof & Templates

### Sales Enablement Asset Library
* **Case Study — SaaS (45 Reps):** *[AcmeCloud Migration]* — Cut Salesforce admin time by 72% and boosted win rates by 21% in 90 days. (`drive.flowcrm.internal/cs-acme`)
* **Case Study — FinTech (110 Reps):** *[LedgerPay Rollout]* — Deployed across 3 global offices in 36 hours; forecast accuracy improved from 64% to 91%. (`drive.flowcrm.internal/cs-ledger`)
* **Interactive ROI Calculator:** Live Google Sheet model to calculate admin hours saved + win-rate lift during Stage 2 calls. (`sheets.flowcrm.internal/roi-model`)
* **Trust & Security Portal:** Downloadable SOC2 Type II report, GDPR DPA, and penetration test summaries. (`https://flowcrm.com`)

### Standard Follow-Up Email Template (Post-Discovery)

> **Subject:** FlowCRM x [Company Name] — Recap & [Date] Demo
>
> Hi [First Name],
>
> Thanks for walking me through how your [Number]-person sales team currently manages pipeline in [Current Tool].
>
> **What I heard today:**
> * Reps are losing ~[X] hours/week manually updating deal stages.
> * Leadership lacks real-time visibility into which Q2 deals are genuinely at risk.
> * Goal is to have a cleaner forecasting process live before [Target Date] without hiring a dedicated CRM admin.
>
> **Next Steps:**  
> On **[Day, Date at Time]**, I'll show you how FlowCRM's AI Deal Scoring flags at-risk deals automatically and how teams your size go live in 24 hours.
>
> Ahead of that, here is a 2-minute overview of how [Similar Customer] made the switch: [Link].
>
> Best,  
> [Rep Name]
