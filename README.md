# Daily Brew — Tech Intern Take-Home Assignment

This repository contains:
- **Part B (Mandatory):** [baseline.py](baseline.py) vs. optimized [brew_buddy.py](brew_buddy.py) AI customer assistant over `/kb` and `/eval`.
- **Part C (Chosen Track):** [order-finder](order-finder/) — an internal "Where is my order?" support CLI backed by indexed SQLite over ~1,000 orders.
- **AI Workflow Artifacts:** [AGENTS.md](AGENTS.md), [AI_NOTES.md](AI_NOTES.md), and [ai-logs/](ai-logs/).
- **Video Walkthrough (5 min max):** https://drive.google.com/file/d/1tCHCVPpnkjATPhdMS6ikWuKWPwHHE6ii/view?usp=sharing

---

## Quick Setup (Under 5 Minutes)

### 1. Prerequisites
- Python 3.11+
- An Anthropic API key (`ANTHROPIC_API_KEY`) for Part B (Part C runs 100% offline with Python standard library).

### 2. Install Dependencies & Configure Environment
```powershell
pip install anthropic python-dotenv
Copy-Item .env.example .env
```
Open `.env` and replace the placeholder with your real key:
```env
ANTHROPIC_API_KEY=your_anthropic_api_key_here
```

### 3. Run Part B (Brew Buddy Baseline vs. Optimized)
Run from the repository root so relative `kb/*` and `eval/questions.txt` paths resolve cleanly:
```powershell
python baseline.py
python brew_buddy.py
```
Outputs are saved to `results_baseline.json` and `results_optimized.json`.

### 4. Run Part C (Order Finder Support CLI)
```powershell
python order-finder/support_tool.py
```
Direct CLI shortcuts are also supported:
```powershell
python order-finder/support_tool.py --search DL883201 --as-of 2026-12-10
python order-finder/support_tool.py --flags --list-tickets --as-of 2026-12-10
```

---

## Part B: Brew Buddy Results & Optimization

### Measured Comparison (16 Evaluation Questions)

| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (₹) | Avg latency (s) | Good answers (out of 16) |
|---|---:|---:|---:|---:|---:|
| Baseline (`baseline.py`) | 1545.25 | 163.81 | ₹406.66 (`$4.7286`) | 2.15 | 15 / 16 |
| Mine (`brew_buddy.py`) | 280.69 (`-81.8%`) | 109.69 (`-33.0%`) | ₹27.94 (`$0.3249`, `-93.1%`) | 1.09 (`-49.3%`) | 16 / 16 |

> **Notes on scoring & dataset:**
> - [eval/questions.txt](eval/questions.txt) contains **16** test questions (covering medical, off-topic, angry, Hinglish, order-status, and unanswerable prompts).
> - In `baseline.py`, 1 answer (Q12) was truncated mid-sentence at `max_tokens=300`; raising `max_tokens=450` in `brew_buddy.py` yielded 16/16 complete answers.
> - [eval/expected.md](eval/expected.md) lists Q12 (*ongoing offers*) as not in the KB, though `kb-012.txt` and `kb-013.txt` define `BREW15` and shipping offers; both models answered accurately from the KB.

### Cost Formula
Using Anthropic list pricing and `₹86 = $1`:
- **`claude-sonnet-5-5`:** `$2.00 / 1M` input tokens, `$10.00 / 1M` output tokens
- **`claude-haiku-5-5`:** `$0.10 / 1M` input tokens, `$0.50 / 1M` output tokens
- **Skip route (`none`):** `$0.00` (`0` tokens)

$$\text{Cost per 1,000 Qs (₹)} = \left(\frac{1000}{N} \sum_{i=1}^{N} \frac{\text{in}_i \cdot P_{\text{in},i} + \text{out}_i \cdot P_{\text{out},i}}{1{,}000{,}000}\right) \times 86$$

- **Baseline (`N=16`, all Sonnet):** `((1545.25 * 2 + 163.8125 * 10) / 1,000,000) * 1000 * 86 = ₹406.66`
- **Mine (`N=16`: 11 Haiku, 2 Sonnet, 3 Skipped):** `$0.3249 * 86 = ₹27.94`

### Optimizations Implemented (and Why)
1. **Skip the LLM for order-status queries (`check_order_status_skip`):** Brew Buddy has no live order database, so queries mentioning `DB\d+` or delivery delays (`Q4`, `Q7`, `Q13`) get an immediate empathetic template asking for the order number and handing off to support — **0 tokens, ~0.00s latency**.
2. **BM25 top-3 KB retrieval + Hinglish aliases (`retrieve_kb`):** Replaces pasting all 15 KB files (~1,545 input tokens) with only the top 3 matching chunks (and `"No relevant knowledge base entries found."` for off-topic queries like IPL/France). A lightweight `HINGLISH_ALIASES` map (`kitne din`, `chalega`, `kaise`, etc.) ensures Hindi/Hinglish customer queries still match English KB entries.
3. **Model routing (`choose_model`):** Uses fast, low-cost `claude-haiku-5-5` for standard KB/off-topic questions (11/16) and routes sensitive medical/angry queries (`Q3`, `Q10`, or non-skipped angry messages) to `claude-sonnet-5-5`.

### Part B Bonus: Supporting a Dubai Launch (AED + English/Arabic)
Instead of copy-pasting prompts and KB files, parameterize country settings via a small `locales/<country>.json` config (e.g., `in.json`, `ae.json`) containing:
- `currency`, `delivery_sla`, `support_hours`, and allowed `languages` (`["en", "ar"]`)
- A separate `kb/<country>/` folder (or metadata `country`/`lang` tag on KB entries) filtered by the customer's detected locale/language before running BM25/hybrid retrieval
- One shared `SYSTEM_PROMPT` template injecting `{country_sla}`, `{currency}`, and `{kb}`, plus a response-language instruction (`"Reply in the customer's language (English or Arabic)"`).

---

## Part C: Order Finder Support CLI

Located in [order-finder/](order-finder/):
- [generate_orders.py](order-finder/generate_orders.py) starts from the 4 PDF sample orders (`DB10231`–`DB10234`) and generates **1,000** realistic orders in [orders.csv](order-finder/orders.csv).
- [tickets.csv](order-finder/tickets.csv) keeps the 2 PDF sample tickets (`T501`, `T502`) plus `T503` so multi-open-ticket flagging is exercised.
- [support_tool.py](order-finder/support_tool.py) syncs the CSVs into SQLite (`support.db`) and provides:
  - **Search:** Lookup by `customer_phone`, `order_id`, or `awb`, returning all orders for that customer **newest first**.
  - **Open Tickets & Editable Replies:** Shows each open ticket's customer, latest order, active flags, and a status-based suggested reply (`packed`, `shipped`, `delivered`, `returned`) with `[A]ccept`, `[E]dit`, `[S]kip`, or `[Q]uit`. Sent replies are logged to `sent_replies.log` + SQLite and close the ticket (`--reset` resyncs fresh from CSV).
  - **Flags:** Highlights orders `shipped` > 7 days ago (`--as-of YYYY-MM-DD` supported) and customers with > 1 open ticket.

### Scalability Answer: What If There Were 1 Lakh (100,000) Orders?
**Yes, search would still be fast** (typically < 1–5 ms per lookup) because [support_tool.py](order-finder/support_tool.py) loads the CSVs into **SQLite** with **B-tree indexes**:
- `orders(order_id)` (`PRIMARY KEY` B-tree index)
- `idx_orders_phone_created` on `orders(customer_phone, created_at DESC)` — locates a customer's orders in $O(\log N)$ time **already sorted newest first** without a full sort.
- `idx_orders_awb` on `orders(awb)` and `idx_tickets_phone_status` on `tickets(customer_phone, status)`.

Without SQLite/indexes, scanning a 1,00,000-row CSV linearly per query would be $O(N)$ (~50–150 ms+ per lookup plus full re-parse overhead); with SQLite B-tree indexes (or an in-memory hash index if kept purely in Python), query time grows logarithmically ($O(\log N)$) or constant ($O(1)$) and remains instantaneous.

---

## Screenshots / Visual Walkthrough

> _Space reserved for adding project screenshots (save images under e.g. `docs/images/` and replace/uncomment the links below)._

- **Part B — Benchmark Run (`baseline.py` vs `brew_buddy.py`):**
  <!-- ![Part B Benchmark Comparison](docs/images/part-b-benchmark.png) -->
  _[Placeholder: add screenshot of Part B terminal output / token comparison here]_

- **Part C — Order Lookup & Flags (`support_tool.py --search` / `--flags`):**
  <!-- ![Part C Order Lookup and Flags](docs/images/part-c-search-flags.png) -->
  _[Placeholder: add screenshot of AWB/phone search and >7-day / multi-ticket flags here]_

- **Part C — Open Ticket Suggested Reply & Edit Flow (`support_tool.py --tickets`):**
  <!-- ![Part C Ticket Reply Flow](docs/images/part-c-ticket-reply.png) -->
  _[Placeholder: add screenshot of suggested reply editing and send confirmation here]_

---

## What I'd Do Next With Another Week

1. **Automated Eval & LLM-as-Judge CI:** Run assertions on `eval/questions.txt` (verify medical safety refusals, exact KB numbers, zero regressions on Hinglish) and clean up the `eval/expected.md` Q12 mismatch.
2. **Semantic / Hybrid Retrieval & Prompt Caching:** Combine BM25 with lightweight embeddings (or bilingual embeddings for Arabic/Hinglish) and add a `requirements.txt` + `pytest` suite.
3. **Connect Brew Buddy to Order Finder (`support.db`):** Replace the static order-status handoff with an authenticated verification step (phone + OTP or order ID + pin code) so Brew Buddy can safely answer *"Where is my order?"* live for verified customers.
4. **Incremental CSV/Webhook Sync & Audit Log for Support:** Expose a lightweight web dashboard on top of `support.db`, integrate live Delhivery/BlueDart webhook updates, and track agent response SLAs.
