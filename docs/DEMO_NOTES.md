# Demo Notes: Fintech Developer Tracker

Prepared for: First Round Capital / Josh Kopelman

---

## Value Proposition (30 seconds)

**The Problem:**
The best founders come from the best companies. But by the time they announce their startup, every VC is reaching out. You've lost the advantage.

**The Solution:**
We track 50+ fintech companies and detect the *signals* that someone is about to start something new - before they even know it themselves.

**The "Imagine If" Moment:**
*"Imagine if you'd reached out to the Stripe payments lead the week she changed her bio to 'building something new' - before she'd even picked a name for her company."*

---

## Demo Flow (5-7 minutes)

### 1. Start with the Alerts Feed (2 min)

**What to show:**
- Open the dashboard: `streamlit run src/fintech_tracker/dashboard.py`
- Navigate to "Alerts Feed"
- Show the filter options (type, status, date range)

**Key narrative:**

> "Let me show you what we caught this week. Here's Sarah Chen - she was a Senior Engineer at Stripe. Two weeks ago, we detected she left Stripe's GitHub organization. Then 2 days later, her bio changed from 'Senior Engineer @ Stripe' to 'Building something new in fintech.'
>
> That's exactly the pattern we're looking for. Someone leaves, updates their bio with startup language - they're probably about to start something."

**Demo developer to highlight:**
- **Sarah Chen (@sarahchen_dev)** - "The Stripe Refugee"
- Show both alerts: left_org + bio_changed
- Point out the relevance score (90/100)

### 2. Show a Strong Signal Pattern (1 min)

**What to show:**
- Expand Marcus Johnson's alerts
- Show all three signal types combined

**Key narrative:**

> "Here's an even stronger signal. Marcus was a Staff Engineer at Plaid - financial data infrastructure. He left 3 weeks ago, changed his bio to 'Stealth mode', and then created THREE new repositories with names like 'openbank-core' and 'finhub-api.'
>
> This isn't someone taking a break. This is someone building a company. Right now."

**Demo developer to highlight:**
- **Marcus Johnson (@marcus_payments)** - "The Stealth Founder"
- All three alert types: left_org + bio_changed + new_project
- Point out the repo names suggest fintech infrastructure

### 3. Show the Watch List (1 min)

**What to show:**
- Navigate to "Watch List"
- Show developers with notes

**Key narrative:**

> "When we see strong signals, we add them to our watch list with notes. Here's Marcus - we noted he's likely raising a seed round. And here's Priya from Coinbase - she's created 5 repos in one month, her SDK is getting real traction with 234 stars.
>
> This is your sourcing pipeline. These are people to reach out to NOW."

### 4. The "Imagine If" Example (1 min)

**What to show:**
- Scroll to Jessica Williams in Watch List
- Show her alerts history

**Key narrative:**

> "Here's why timing matters. Jessica Williams left Robinhood 45 days ago. Her bio changed to 'Founder & CEO @ FinanceFlow'. She's already raised, already building.
>
> But imagine if we'd caught her 45 days ago, when she first left Robinhood. Before she had a name. Before she had a deck. That's when you want to reach out."

**Demo developer to highlight:**
- **Jessica Williams (@jessica_founder)** - "The Returning Founder"
- This is the hindsight example

### 5. Show the Early Signal (30 sec)

**What to show:**
- Back to Alerts Feed
- Filter to "left_org" only
- Show David Park

**Key narrative:**

> "And here's someone we just caught. David Park left Affirm 7 days ago. No bio change yet. No new repos. But he's on our radar now.
>
> In two weeks, if he changes his bio or starts building, we'll know immediately."

**Demo developer to highlight:**
- **David Park (@david_lending)** - "The Quiet Departure"
- Early stage signal

### 6. Quick Look at Coverage (1 min)

**What to show:**
- Navigate to "Company Directory"
- Expand a few categories

**Key narrative:**

> "We track 50+ fintech companies across payments, banking, lending, crypto, and infrastructure. The biggest and best-funded companies in fintech.
>
> When someone leaves Stripe, Plaid, Coinbase, Affirm - we know about it."

---

## Handling Questions

### "How do you get this data?"

> "GitHub's public API. We track organization memberships, profile bios, and repository creation. It's all public data that founders forget is visible."

### "What about false positives?"

> "We have three levels of signals. Someone just leaving is a weak signal. Someone leaving AND changing their bio is medium. All three signals together - left, bio changed, creating new repos - that's a strong signal. We also have relevance scoring."

### "How many developers are you tracking?"

> "We can track the public members of any GitHub organization. For a typical company like Stripe, that's hundreds of engineers. We focus on the ones showing signals."

### "Can you add companies?"

> "Yes. Adding a new company takes 5 minutes. We just need their GitHub organization name."

### "What about LinkedIn?"

> "GitHub is earlier. People update GitHub before LinkedIn. And GitHub shows you what they're actually building, not just what they claim."

---

## Key Numbers

- **50+ companies** tracked across 7 categories
- **3 signal types**: left_org, bio_changed, new_project
- **Relevance scoring** 0-100 for bio changes
- **Daily detection** runs automatically
- **Watch list** with notes for tracking

---

## Demo Commands

```bash
# Seed demo data (run before demo)
python scripts/seed_demo_data.py --clear

# Start the dashboard
streamlit run src/fintech_tracker/dashboard.py

# Run detection (shows CLI capability)
python -m fintech_tracker detect --dry-run

# Show sync capability
python -m fintech_tracker sync --company stripe --limit 5 --dry-run
```

---

## Technical Differentiators

1. **Real-time signals** - Not just scraping, but detecting changes
2. **Pattern matching** - Bio analysis for startup keywords
3. **Activity tracking** - Repository creation shows what they're building
4. **Historical comparison** - Snapshots enable change detection
5. **Relevance scoring** - Prioritize the strongest signals

---

## Closing Pitch

> "Every founder was an employee first. The question is: can you reach them before they become a founder?
>
> This tool catches the transition. When someone leaves Stripe and starts building something new, you know about it before anyone else.
>
> That's your edge."

---

## Post-Demo Follow-up Items

- [ ] Send dashboard URL for self-exploration
- [ ] Offer to add specific companies of interest
- [ ] Discuss integration with existing CRM
- [ ] Schedule technical deep-dive if interested
