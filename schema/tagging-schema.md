# Discovery engine: tagging schema (draft v0.1)

Author: Syed Ibrahim Quadri. Product: Splitwise (Google Pay and PhonePe kept only as light comparison).

Each collected item (review, Reddit post or comment, YouTube comment) gets one structured record from the LLM.
Every field maps to one of the brief's guiding questions (Q1 to Q9). Anything the item doesn't say is `unknown`, never guessed.

## 1. Gate fields (decide if the item counts at all)

| Field | Values | Why |
|---|---|---|
| `relevant` | true / false | Is it about sharing or settling money in a group? Off-topic items (UPI outage, KYC, cashback) are dropped and counted. |
| `item_kind` | `episode` (tells what happened with a real expense) / `opinion` (general view or advice) / `product_feedback` (feature, bug, price) | Episodes are the strongest evidence; product complaints are the most biased. Themes are reported per kind. |
| `settlement_story` | `fast` (settled within about a week) / `slow` (open for weeks or more) / `never` / `ongoing_tab` (rolling balance, e.g. flatmates) / `none` | The core split for the metric: what differs between fast and slow stories. |

## 2. Context (Q5, Q8)

| Field | Values |
|---|---|
| `group_type` | trip, flatmates, couple, colleagues, family, friends_general, event_or_party, hostel_or_campus, unknown |
| `group_size` | 2, 3-5, 6-10, 11+, unknown |
| `amount_band` | small (under Rs 500), medium (500 to 5,000), large (over 5,000), unknown |
| `expense_kind` | one_off (single dinner, cab), trip_bundle (many expenses over days), recurring (rent, bills, groceries), unknown |
| `speaker_role` | the payer who is owed, the one who owes, the tracker/organiser who adds expenses, observer, unknown |
| `self_described_role` | verbatim phrase if the person labels themselves ("I'm always the one who pays"), else empty |

## 3. Journey (Q1 to Q4, Q6, Q7)

| Field | Values | Question |
|---|---|---|
| `add_reason` | keep_fair_record, avoid_asking_directly, too_many_small_expenses, memory_aid, someone_else_added, unknown | Q1 why add |
| `expected_next` | others_pay_soon, settle_at_end (of trip or month), just_track_no_payment, unknown | Q1 what they expect |
| `between_add_and_settle` | list: waiting_for_all_expenses, waiting_for_salary, forgot, felt_awkward_to_ask, asked_and_ignored, disputed_amount, balance_kept_changing, netting_against_future, nobody_owns_settling, other | Q2, Q3 |
| `speed_drivers` | list of things that made it faster or slower, each with direction `+` (faster) or `-` (slower) | Q3 |
| `settle_method` | in_app_payment, upi_direct, cash, adjusted_in_next_expense, not_settled, unknown | Q4 |
| `after_settle` | recorded_in_app, forgot_to_record, recorded_twice, someone_else_recorded, unknown | Q4 what they do after |
| `balance_trust` | trusts, checks_itemisation, doubts_simplify_debts, doubts_missing_or_edited_entries, doubts_rounding_or_currency, unknown | Q6 |
| `offapp_talk` | list: whatsapp_reminder, joke_or_tease, direct_ask, avoids_asking, argument, unknown | Q7 |
| `emotion` | awkward, frustrated, resentful, guilty, indifferent, satisfied, unknown | context for root cause |
| `unmet_need` | one short phrase in the person's own framing, or empty | Q9 |
| `product_friction` | list: paywall_or_daily_limit, ads, sync_or_bug, no_upi_link, confusing_balances, onboarding_others, none | product feedback only |

## 4. Quality fields

| Field | Rule |
|---|---|
| `evidence_quote` | Verbatim span copied from the item that supports the main tags. Checked by code: if it is not an exact substring, the record is flagged. |
| `confidence` | high / medium / low. Low-confidence records are excluded from counts and sampled for manual review. |

## How the engine handles the two biases the brief calls out

**Complaint bias (public posts over-represent unhappy people).**
1. Themes are counted separately per source and per `item_kind`, never pooled into one number. A theme that only shows up in 1 and 2 star reviews is labelled "complaint-only".
2. Store reviews are re-weighted to the app's published star distribution, so a flood of 1 star reviews doesn't dominate.
3. Upvotes and likes are kept as a light "others agree" signal, reported next to raw counts.
4. Product-feature complaints (paywall, ads) are reported but kept apart from settling behaviour, since they say little about why money stays owed.

**Silent settlements (quick settles leave no trace).**
1. `settlement_story = fast` items are tagged and analysed on purpose: what fast groups do that slow groups don't (positive-deviance contrast).
2. Collection queries include "how we split on trips / in our flat" advice threads and 4 to 5 star reviews, which describe what works.
3. The engine can't estimate how many expenses settle quietly. That base rate is handed to primary research (survey asks about the last few expenses, settled ones included) and stated as a limitation.

## Opportunity comparison (proposal, Syed Ibrahim Quadri to decide)

For each candidate driver of slow settling:
- **Prevalence**: share of relevant episodes that mention it.
- **Slow-vs-fast contrast**: how much more often it appears in slow or never stories than in fast ones.
- **Within the brief's rules**: can it be addressed without reminders to debtors, rewards, or changing payments (yes / partly / no).

Drivers that are common, clearly tied to slow settling, and fixable within the rules rank highest. Final weighting is Syed Ibrahim Quadri's call.
