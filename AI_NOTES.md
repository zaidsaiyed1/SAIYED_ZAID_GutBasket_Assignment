# AI Collaboration Notes

## 3 Places Where the AI Got Something Wrong (or Sub-Optimal) & How It Was Fixed

### 1. Suggested an Unsupported Model ID (`claude-sonnet-4-20250514`)
- **What went wrong:** When integrating the Anthropic SDK into `baseline.py`, the AI initially hardcoded `model="claude-sonnet-4-20250514"`.
- **How it was caught:** Running `python baseline.py` failed immediately with an API model-not-found error on the configured key.
- **How it was fixed:** Queried `client.models.list()` against the live Anthropic API key to verify available models, then updated `baseline.py` and `brew_buddy.py` to use `claude-sonnet-5-5` (and `claude-haiku-5-5` for standard routed queries).

### 2. `ThinkingBlock` Assumption & Invalid `thinking={"type": "disabled"}` Parameter
- **What went wrong:** The AI first assumed the response text always lived in `response.content[0].text`. When `claude-sonnet-5-5` returned a `ThinkingBlock` before the `TextBlock`, it crashed with `AttributeError: 'ThinkingBlock' object has no attribute 'text'`. The AI then attempted `thinking={"type": "disabled"}`, which the API rejected with a `400` error.
- **How it was caught:** Caught during live `baseline.py` execution and an API smoke check.
- **How it was fixed:** Used `thinking={"type": "between_tools"}` (accepted by `claude-sonnet-5-5`) and replaced `response.content[0].text` with safe block filtering: `"".join(block.text for block in response.content if block.type == "text")`.

### 3. Windows `cp1252` Encoding Crash on `₹` Output
- **What went wrong:** The starter `baseline.py` opened `results_baseline.json` with `open("results_baseline.json", "w")` (defaulting to Windows `cp1252`) alongside `ensure_ascii=False`, and the initial integration kept that write call untouched.
- **How it was caught:** Running `baseline.py` end-to-end crashed at serialization time with `UnicodeEncodeError: 'charmap' codec can't encode character '\u20b9'` when LLM answers contained the `₹` symbol.
- **How it was fixed:** Updated the file write in `baseline.py` (and carried the fix into `brew_buddy.py`) to pass `encoding="utf-8"`.
  *(Additional manual audit catch: `baseline.py` hit `max_tokens=300` truncation mid-sentence on Q12, so `brew_buddy.py` raised `max_tokens` to `450`; also `eval/expected.md` Q12 was written before `kb-012.txt`/`kb-013.txt` added `BREW15` offers.)*

---

## 1 Decision Made Against the AI's Suggestion (and Why)

### Chose a Terminal CLI & Minimal `tickets.csv` Over the AI's Recommended Web UI
- **What the AI suggested:** During the Part C design review (`/grill-me`), the AI recommended building a local web interface (`http.server` + HTML/JS) and generating ~60 synthetic ticket rows in `tickets.csv`.
- **User decision:** Overruled both suggestions — chose a **command-line interface (`order-finder/support_tool.py`)** instead of a web UI, and kept `tickets.csv` minimal (the 2 PDF sample rows + 1 extra ticket to demonstrate the `> 1 open ticket` flag).
- **Why:**
  1. The assignment only asks for a storefront UI in Part A; Part C explicitly states *"A simple web page or command-line interface is fine."* A CLI runs faster, introduces zero frontend/server boilerplate, and keeps the codebase small and focused.
  2. Keeping `tickets.csv` minimal (3 open tickets instead of 60 synthetic ones) makes the interactive reply-editing flow and multi-open-ticket flag clear and easy to inspect during evaluation and the walkthrough.
