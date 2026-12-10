# brew_buddy.py: Optimized Brew Buddy using order-status skipping, BM25 KB retrieval, and model routing.
import glob
import json
import math
import re
import time
from collections import Counter

import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic()

SONNET_MODEL = "claude-sonnet-5-5"
HAIKU_MODEL = "claude-haiku-5-5"

SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.

KNOWLEDGE BASE:
{kb}
"""

STOPWORDS = {
    "a", "an", "and", "any", "are", "at", "be", "by", "can", "do", "for",
    "from", "have", "how", "i", "if", "in", "is", "it", "its", "me", "my",
    "of", "on", "or", "our", "so", "that", "the", "this", "to", "what",
    "when", "where", "who", "with", "would", "you", "your",
}

HINGLISH_ALIASES = {
    "kitne": "days",
    "kitna": "amount",
    "din": "days",
    "chalega": "last fresh shelf life days",
    "chalta": "last fresh",
    "kaise": "make brew",
    "banaye": "make brew",
    "kab": "days",
    "kahan": "delivery",
    "milega": "delivery",
    "return": "return replacement refund",
    "refund": "refund replacement",
    "offer": "offer promo discount",
    "offers": "offers promo discount",
    "discount": "discount promo code",
}

ORDER_ID_RE = re.compile(r"\bDB\d+\b", re.IGNORECASE)
ORDER_STATUS_RE = re.compile(
    r"(where is.*order|order.*status|track.*order|order.*delay|order.*late|"
    r"hasn'?t arrived|not arrived|haven'?t received|never got.*order|my order.*arrived)",
    re.IGNORECASE,
)
ANGER_RE = re.compile(
    r"(unacceptable|angry|frustrat|third time|pathetic|worst|ridiculous|terrible|horrible)",
    re.IGNORECASE,
)
MEDICAL_RE = re.compile(
    r"(pregnan|heart|doctor|medicin|medical|health condition|blood pressure|diabet|allerg)",
    re.IGNORECASE,
)


def load_kb_entries():
    entries = []
    for path in sorted(glob.glob("kb/*")):
        raw = open(path, encoding="utf-8").read().strip()
        if raw:
            entries.append({"path": path, "raw": raw})
    return entries


def tokenize(text):
    tokens = [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]
    expanded = list(tokens)
    for tok in tokens:
        if tok in HINGLISH_ALIASES:
            expanded.extend(HINGLISH_ALIASES[tok].split())
    return expanded


def retrieve_kb(question, entries, top_k=3):
    q_tokens = tokenize(question)
    if not q_tokens:
        return []

    doc_tokens = [tokenize(e["raw"]) for e in entries]
    n_docs = len(entries)
    avg_dl = sum(len(d) for d in doc_tokens) / max(n_docs, 1)

    df = Counter()
    for d in doc_tokens:
        for term in set(d):
            df[term] += 1

    k1, b = 1.5, 0.75
    scored = []
    for entry, d_toks in zip(entries, doc_tokens):
        if not d_toks:
            continue
        tf = Counter(d_toks)
        dl = len(d_toks)
        score = 0.0
        for q in set(q_tokens):
            if q not in tf:
                continue
            idf = math.log((n_docs - df[q] + 0.5) / (df[q] + 0.5) + 1.0)
            freq = tf[q]
            score += idf * (freq * (k1 + 1)) / (freq + k1 * (1 - b + b * dl / avg_dl))
        if score > 0:
            scored.append((score, entry["raw"]))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [raw for _, raw in scored[:top_k]]


def check_order_status_skip(question):
    order_match = ORDER_ID_RE.search(question)
    if not (order_match or ORDER_STATUS_RE.search(question)):
        return None

    if ANGER_RE.search(question):
        return (
            "I'm really sorry about the repeated delay — I understand how frustrating this is. "
            "I don't have access to live order tracking, so please share your order number and "
            "I'll connect you directly with our support team right away."
        )
    if order_match:
        order_id = order_match.group(0).upper()
        return (
            f"I don't have access to live tracking for order {order_id}, but our support team "
            "can check its exact status right away. For reference, orders ship in 1–2 business days "
            "and delivery takes 3–7 business days depending on pin code. Shall I hand you over to support?"
        )
    return (
        "Orders ship in 1–2 business days and delivery takes 3–7 business days depending on pin code. "
        "For live order status, please share your order number and I'll hand you over to our support team right away."
    )


def choose_model(question):
    if MEDICAL_RE.search(question) or ANGER_RE.search(question):
        return SONNET_MODEL, "sonnet_sensitive"
    return HAIKU_MODEL, "haiku_standard"


def call_llm(system, user, model):
    kwargs = {
        "model": model,
        "max_tokens": 450,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    if model == SONNET_MODEL:
        kwargs["thinking"] = {"type": "between_tools"}

    response = client.messages.create(**kwargs)
    answer_text = "".join(
        block.text for block in response.content if block.type == "text"
    )
    return answer_text, response.usage.input_tokens, response.usage.output_tokens


def answer(question, kb_entries=None):
    if kb_entries is None:
        kb_entries = load_kb_entries()

    start = time.time()
    skipped_reply = check_order_status_skip(question)
    if skipped_reply is not None:
        return {
            "question": question,
            "answer": skipped_reply,
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_s": round(time.time() - start, 4),
            "model": "none",
            "route": "skip_order_status",
        }

    top_chunks = retrieve_kb(question, kb_entries, top_k=3)
    kb_text = "\n".join(top_chunks) if top_chunks else "No relevant knowledge base entries found."
    model, route = choose_model(question)

    text, tok_in, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb_text), question, model)
    return {
        "question": question,
        "answer": text,
        "input_tokens": tok_in,
        "output_tokens": tok_out,
        "latency_s": round(time.time() - start, 2),
        "model": model,
        "route": route,
    }


if __name__ == "__main__":
    entries = load_kb_entries()
    questions = [q.strip() for q in open("eval/questions.txt", encoding="utf-8") if q.strip()]
    results = [answer(q, entries) for q in questions]
    with open("results_optimized.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    n = len(results)
    avg_in = sum(r["input_tokens"] for r in results) / n
    avg_out = sum(r["output_tokens"] for r in results) / n
    avg_lat = sum(r["latency_s"] for r in results) / n
    routes = Counter(r["route"] for r in results)
    print(f"done: {n} questions | avg_in={avg_in:.1f} | avg_out={avg_out:.1f} | avg_lat={avg_lat:.2f}s | routes={dict(routes)}")
