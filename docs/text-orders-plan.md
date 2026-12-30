# Plan: text orders (idea, 2026-12-30, nothing built)

Status: **an idea to test, not a decision.** Do not build the full feature until a one-week test shows how many texts
there really are and how messy they look (step 1).

## The problem

Many Prego customers order by text message to the shop phone. Staff read each text, type the order into Prego and wait
for the customer to come in and pay. The typing is the slow part.

## How it works today, and what stays the same

- The shop phone is used only for orders and Prego, nothing else (so reading its texts is not a privacy problem).
- Customers text the shop phone's own number only.
- The shop never replies. Staff read the text, process the order, the customer comes in and pays at the counter.
- Pay at pickup is already how Prego works, so there is no payment step to build.

## The idea in one line

A forwarding app on the shop phone sends each incoming text to Prego. Prego turns it into a **draft order** labelled
**TEXT ORDER**. Staff check it against the original wording, tap to accept, then make it as usual.

## Can the app read texts? (the first question)

- **Prego itself cannot.** Browsers and Home Screen web apps have no access to the SMS inbox on Android or iPhone.
- **A separate app on the shop phone can** (Android only; the owner's phone is Android). Android lets an app with SMS
  permission read incoming texts. Google Play restricts that permission, so this works when installed directly on the
  shop phone, not as a public store app.

## Where the forwarder lives: it is NOT built into Prego

The forwarder is a small separate Android app on the shop phone. Two ways to get one:

1. **Use an existing automation app** (Tasker, MacroDroid, or an "SMS forwarder" app). It is set to send each incoming
   text (sender number, message, time) to a web address on Prego. No Android app to build. **Recommended to start.**
2. **Build a tiny Android app of our own** later, only if the existing apps prove unreliable. More work, and we would
   look after it ourselves.

Prego's side is only a **new endpoint that receives the forwarded text** (a bit like the existing `/internal/...`
endpoints) plus the screens described below.

## What Prego needs (if the test is worth it)

1. **Receiving endpoint:** accepts the forwarded text, protected by a long secret token so strangers cannot post
   fake orders. Saves the raw text and the sender's number even if parsing fails.
2. **Known senders list:** a small number-to-name list (Prego keeps its own, rather than relying on the phone's
   contacts, so a forwarder update or a changed contact cannot break it). A text from a number **not** on the list
   shows as "Unknown number" for a human to look at and never becomes an order by itself.
3. **Reading the text:** turn "2 flat whites, one oat, for Sam, 8:15" into drinks, sizes, milks and a pickup time,
   matched against the shop's real menu. A language model can do this reasonably well; anything it is unsure of is
   flagged for staff, not guessed.
4. **Draft, then accept:** a parsed text becomes a draft, not a live order. The counter screen shows the original
   message next to the parsed order. Staff tap **Accept** (or edit, or **Reject**). Nothing is made until accepted.
5. **Clear label:** every text order carries a **TEXT ORDER** tag on the counter screen and the Orders page, like the
   green FREE DRINK tag, with the sender's name and number.
6. **No account needed:** a text order is a counter-style order under the sender's name. Optionally link a known
   number to that person's Prego account later so "my usual" in a text can use their favourites.

## Steps, smallest first

1. **One-week test (no parsing, no orders):** put a forwarder app on the shop phone and send each text to a private,
   secret page on Prego that only stores it. After a week, look at: how many texts a day, how many are real orders,
   how varied the wording is, how many senders are regulars. **Stop here if the numbers are small.**
2. **Known senders list and the TEXT ORDER draft screen,** with parsing by hand (staff read it, fill in the order from
   the text on one screen). This already saves time with no risk of a wrong guess.
3. **Automatic parsing** into a draft, still accepted by staff every time.
4. **Optional:** link known numbers to customer accounts for "my usual".

## Risks and open questions

- **Misreads:** the customer never hears back, so nobody can correct a wrong guess. Staff must always check the draft
  against the original text. This is why nothing is made until accepted.
- **Unknown senders and spam:** unknown numbers never create orders on their own.
- **Phone reliability:** the forwarder must keep running with the phone locked. On Android set its battery use to
  **Unrestricted**, the same advice as for Prego alerts.
- **Delivery gaps:** if the phone is offline or the forwarder is killed, texts are not forwarded. Staff still see the
  original text on the phone, so nothing is lost, only not automated.
- **Privacy:** the phone is shop-only, but customers should know texts are read automatically. Add a line to the
  shop's sign or website. Check this against the Australian Privacy Act with an accountant or adviser if it grows.
- **Cost:** receiving is free and the shop never replies, so there is no SMS cost. Reading texts with a language model
  has a small per-text cost (to be measured in step 3).
- **Other shops:** a shop whose phone is an iPhone cannot use this at all, because iPhones do not allow it.
- **Hosting:** more texts means a little more awake time on Cloud Run, but only at the moment each text arrives.

## Decision needed

Do the one-week test (step 1)? It needs only a forwarder app on the shop phone and a small receive-and-store page on
Prego. Nothing else changes.
