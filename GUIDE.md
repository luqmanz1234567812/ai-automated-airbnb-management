# Running an Airbnb where AI does the work and you collect the payout

**The honest version:** software can take over nearly all the *screen work* (messages, scheduling, pricing, reports). It can't clean a bathroom, fix a leak at 2am, or take legal responsibility. A truly hands-off setup is **AI for the admin + a few people you pay per job + you for about an hour a week** of decisions. That's realistic, and it's how the best-run small hosts operate.

## The stack

| Layer | Who/what does it | Your options |
|---|---|---|
| Guest messages 24/7 | AI | **HostPilot** (this project, uses email), or an official Airbnb-connected tool with AI replies: Hospitable, Hostaway, Guesty, OwnerRez. Those connect through Airbnb's partner API, so they're more robust than email; they cost a monthly fee per listing. |
| Check-in | Smart lock | Keypad lock with a unique code per guest (many lock brands integrate with the tools above). Removes key handoffs, the #1 source of late-night messages. |
| Cleaning + restocking | A cleaner you pay per turnover | HostPilot emails them each job. To *find* cleaners, use a cleaning marketplace such as Turno. Ask them to restock supplies and send photos after each clean. |
| Pricing | Algorithm | HostPilot suggests prices. To have prices *applied automatically*, connect a dynamic-pricing tool (PriceLabs, Wheelhouse, Beyond); they sync straight to Airbnb. |
| Maintenance & emergencies | A local handyman + a backup person | Someone within 30 minutes who can handle a lockout, a leak or a broken AC. Many hosts pay a local co-host a percentage for this. |
| Noise/party prevention | Sensor | A privacy-safe noise monitor (no cameras inside, which Airbnb prohibits). |
| Reviews | AI + Airbnb scheduled messages | Templates from `hostpilot templates`. |
| Money | Airbnb pays out to your bank | Set payouts in Airbnb. Keep a separate bank account for the rental. |

## Your remaining job (~1 hour/week)

- Read the morning briefing email (2 minutes a day).
- Answer the escalations: refunds, damage claims, special requests (HostPilot drafts the reply).
- Approve or adjust price suggestions weekly (or let a pricing tool do it).
- Pay your cleaner and handyman.
- Quarterly: taxes, permit renewals, a deep clean, check reviews for patterns.

## Before you scale it up

- **Permits and rules:** many cities require a short-term rental license, limit nights per year, or ban non-owner-occupied rentals. Check yours first.
- **Taxes:** occupancy/tourist tax (Airbnb collects it in some places, not all) and income tax on payouts.
- **Insurance:** standard home insurance often excludes short-term rentals. Get a policy that covers it (Airbnb's AirCover isn't a substitute).
- **Unit economics:** payout - cleaning - supplies - software - utilities - mortgage/rent - repairs reserve (keep ~5-10%). If you're renting the unit to sublet ("rental arbitrage"), you need the landlord's written permission.

## Rollout plan

1. **Week 1:** run `python -m hostpilot demo`, then set up your real config in dry-run mode.
2. **Week 2:** read what it *would* have sent. Add anything missing to the property guide.
3. **Week 3:** turn on live replies at `min_confidence: 0.9`. Set up smart lock + scheduled messages.
4. **Week 4+:** lower the threshold if replies are good, add a pricing tool, line up a backup cleaner and a handyman.

Tool names above are examples, not endorsements; their prices and features change, so compare current plans before signing up.
