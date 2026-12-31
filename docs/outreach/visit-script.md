# Cafe visit script

One page for walking into a cafe. Everything here matches the business plan (`docs/business-plan.md`): the price is quoted out loud only (never on the website, flyer or in writing yet), and no POS link or online payment is promised.

**Goal of a visit:** a 10-minute demo and the owner's email or phone. Not a sale.

## Before you go
- Pick a quiet time (mid-morning after the rush, or mid-afternoon). Never the morning rush.
- **Demo Cafe set up (see "The demo" below):** iPad charged, signed in as admin on the Counter screen, Auto-Lock set to Never; phone charged, Demo Cafe installed and signed in as the customer. Delete leftover test orders on the iPad. Open both a minute before you walk in (the first load after a quiet spell is slow). Flyer printed.
- Follow the cafe on Instagram a few days before, so the name rings a bell.
- Order a coffee while you are there. Be a customer first.

## Ask about phone and text orders (every owner, same words, write down the answers)
This is the core of the pitch: staff should make coffee, not take orders. Ask, then listen:
1. "How many orders do you take by phone or text on a normal morning?"
2. "How much time does that take your staff?"
3. "What would it be worth to stop?"
4. "When customers phone or text, do they pay when they collect?" (At Prego they all do.) If yes: "Nothing changes about how you get paid. Your phone orders just arrive on a screen instead of on the phone."
Write the numbers and their exact words in your tracker (`visit-tracker.md`, git-ignored). Then say: "That's what this is for. Customers order from their phone, your staff just make the coffee, and regulars grab their usual in one tap." If they take no phone or text orders, move on to the queue question below.

## Ask the queue question first
Before you demo, ask: **"Do you get a rush where people walk out because of the line?"** (or "Is there a time of day the queue is out the door?")
- **Yes:** the app solves a real problem for them. Go ahead with the demo.
- **No / "we're quiet" / "our regulars like to chat":** still worth showing, but pitch it differently. Skip the queue and talk about the counter and the regulars: fewer mistakes from mishearing orders, less time spent taking orders, "my usual" in one tap, and the loyalty card. Be honest that customer sign-ups will build slowly, and that it works best when the staff mention it at the counter and sign people up while the coffee is made. (Lesson from Prego, 2026-12-29: regulars who text their order have no reason to switch unless the cafe gives them one.)
- Best fits: stations, universities, offices, school runs, busy strips, anywhere with a real morning rush.

## Who to visit (best fits first)
Go at 7:30 to 8:30am on a weekday. A line out the door or people walking off is your cafe. Then ask the queue question, and come back mid-morning for the demo.
1. **Takeaway-heavy cafes near stations and tram stops.** Commuters, a rush, and orders from the platform.
2. **Near hospitals, universities, TAFEs and big workplaces.** Fixed breaks, so a long queue means a walk-out.
3. **Office clusters and business parks.** A morning rush and a lunch rush, with repeat customers.
4. **School-run strips.** Parents want a quick coffee before or after drop-off.
5. **Kiosks, coffee carts and walk-up windows.** All takeaway, one person on the counter.
6. **Independent drive-through coffee places.** The queue of cars is the problem. Pitch it as "order before you leave home or work", never while driving. Skip chain and franchise drive-throughs.
7. **Owner-run cafes that are short-staffed at peak.** Ask whether they struggle to cover the counter.

**Lower priority:** quiet cafes where regulars chat (Prego's situation). Visit them, but pitch the counter and loyalty benefits and expect slow sign-ups.

**Skip:** chains and franchises, sit-down brunch places with table service, and anyone who wants a POS link or online payment before trying it.

## The opening (15 seconds)
"Hi, I run a small app called Pick Me Up. Cafes use it so customers order ahead from their phone and skip the queue. Prego in Bundoora has been using it for a while. Is the owner or manager around for five minutes? I'm not selling anything today, I'd just like to show them."

If the owner is not in: leave the flyer, ask for the best time to come back and an email. Write it in the sheet.

## The 2-minute demo (Demo Cafe: iPad as the counter, your phone as the customer)
Demo Cafe is our own demo shop, deployed to Google Cloud (set up 2026-12-30). It has prices, loyalty and a full menu switched on, so you can show everything without touching Prego's live shop.
- **Customer app (phone):** https://democafe-cdhr4bh5uq-km.a.run.app (installed on the Home Screen, signed in as your demo customer)
- **Counter screen (iPad):** https://democafe-cdhr4bh5uq-km.a.run.app/counter (signed in as `admin`, installed on the Home Screen)
- Admin password: `gcloud secrets versions access latest --secret=democafe-admin-password --project my-project-for-pas` (never write it in the repo).

1. **Customer side (phone):** open Demo Cafe, tap a drink, pick size and milk, tap Submit. "That's all the customer does. No app to download, no card."
2. **Staff side (iPad):** the order arrives on the Counter screen with the chime, even if the iPad was asleep. Hand them the iPad. "Your team sees it here, next to the machine. One tap on Ready." Then the owner benefit: "Your person on the counter just takes payment and hands out coffee, instead of taking orders." (It saves most when there's a rush, which is why we asked the queue question first.)
3. **My usual:** "Regulars reorder in one tap from the home page." Then the alerts: your phone has "buzz me" on, so press Ready on the iPad and let your phone buzz. Finish by showing the loyalty card.

After the visit: delete your test orders on the iPad so the next owner sees a clean screen.
4. **What it isn't:** "Customers pay at pick up as normal, so there are no card fees, and nothing changes in your till."

Say less than you want to. Let them tap it themselves.

## The offer
"First month free. I set it up for you with your menu and logo, I print your QR poster, and there's no contract. At the end of the month you decide whether to carry on." (Always say "first month free", it is in every message too. See `post-visit-messages.md`.)

If they ask about the price (they will): "Starter is $50 a month, Plus is $70 and adds prices and loyalty. One flat price per cafe, no per-order fees, first month free, and I'll confirm it in writing before anything is charged." Then stop talking and watch their reaction, and write it down after. Don't negotiate on the spot; if they hesitate, say "that's useful to know" and move on. Founding-cafe price (first 2 or 3 cafes only, offer it only if they hesitate): $40 a month locked for the first year, in return for a testimonial or an introduction.

## Keep the ask small (change is a big thing for a cafe)
Most owners say no to change, not to the app. So ask them to *try* something, not to switch.

**What the trial means for them (say it in these words):**
- "I set it up. I do the menu, your logo and the QR poster. I just need about 15 minutes."
- "You need one screen by the till: a spare phone or an old iPad, with alerts on."
- "Nothing else changes. Phone and walk-in orders carry on as now. This is an extra door, and only customers who want to use it will."
- "First month free, no card, no contract."
- "If it's a pain, tell me and I switch it off. There's nothing to undo."

**Words to use:** try, extra, see if, take it down. **Words to avoid:** switch, replace, system, change over.

**What to ask for:** the first month free as a trial, 15 minutes to set it up, and a second visit to look at it together. Don't ask for a decision on the day.

**If they say "no need to change anything":** that is usually said before they have seen it. Don't argue. Ask one question about their day ("How do you cope when it's busy?"), and if they have no pain, thank them, leave the flyer and move on.

## The ask
"Can I set it up for you? I'd need your logo, your menu and your opening hours. I can do that from a photo of the menu on WhatsApp." If yes, note the contact and book the go-live date. Also ask: "Which POS do you use?" and "Is Regular your smallest size?" (see `docs/new-shop-plan.md`). If not yet: "Can I email you the one-pager and check back next week?"

**Pickup time question (ask every owner, same words, and write down the answer):** "If a customer could choose a time, like 'ready for 8:30', would that help you? Would your customers use it?" This is an idea, not built yet. Be honest if they ask: it would only work if the counter screen stays on and staff alerts are switched on, so staff see the upcoming orders and hear them when they are due. Tally the answers in the tracker (yes, maybe, no) and build it only if several owners ask.

**Payments question (ask every owner, same words, and write down the answer):** "Would your customers want to pay in the app, or is paying at the counter fine?" We don't need a POS link to start; this question decides whether online payment is worth building. Tally it after each visit (wants in-app payment / counter is fine / doesn't matter). If most of the first 10 owners say they want in-app payment, revisit it after the Prego decision on 2027-03-03.

## Likely questions
| They ask | You say |
|---|---|
| "What does it cost?" | "$50 a month for Starter, $70 for Plus. First month free, confirmed in writing before any charge." Note their reaction. |
| "Does it connect to my POS?" | "Not yet. Orders appear on a screen your team makes from, and the customer pays at the counter as normal. If a link becomes important to you, tell me which POS you use." Do not promise a date. |
| "Can customers pay in the app?" | "No, deliberately. They pay at pick up, so you pay no card fees and there are no refunds to manage." |
| "What if we get slammed?" | "You can pause ordering with one switch, and set a message like 'back in 10'." |
| "What if the internet or the phone goes down?" | "Orders only come from customers who are online anyway, and it's a web page, so any phone or tablet works. A new order also pushes to staff phones." |
| "Who handles support?" | "Me, directly: email or message. I'm local." (Decide your reply-time promise first; see the plan.) |
| "Do I need to sign a contract?" | "No. Month to month, cancel any time." (Write the terms before the first paying shop.) |
| "Is it safe for my customers' details?" | "We keep a name, username and, if they choose, a mobile number so you can contact them. No card details are ever stored." |
| "What happens to my data if I stop?" | "Decide and write this down before you are asked (see plan, open questions)." |
| "I'll think about it." | "Of course. I'll leave the flyer. Can I send you the 18-second video so you can see it moving?" |

## If they said "not now" or you only have their Instagram
Use the messages in `docs/outreach/post-visit-messages.md`: section 5 (Instagram DM), section 6 (asking for menu photos on WhatsApp), section 7 (a cafe you've already set a demo up for). Never put the price in a message, quote it out loud.

## After the visit (same day)
1. Record in your tracker: visited date, demo date, what they said, what they said about price, next step and date.
2. Within two days: send a short message with the flyer PDF and the video link, and say what you'll do next.
3. If they said yes: ask for logo, menu, hours; book go-live; add `trial_ends` (go-live plus one month) when you deploy (see `docs/new-shop-plan.md`).
4. Ask every cafe, yes or no: "Do you know another owner who might like to see it?"

## Numbers to watch (from the plan, by 2027-03-31)
25 cafes visited or contacted, 12 demos, 5 trials started, 3 paying. Count them from your tracker.
