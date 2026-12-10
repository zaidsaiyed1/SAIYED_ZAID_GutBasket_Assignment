# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
import glob, time, json
import anthropic
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic()

def load_kb():
    text = ""
    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"
    return text

SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you are not sure and offer to connect the customer to the support team.
Never give medical advice.

KNOWLEDGE BASE:
{kb}
"""

def call_llm(system, user):
    response = client.messages.create(
        model="claude-sonnet-5-5",
        max_tokens=300,
        thinking={"type": "between_tools"},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    answer_text = "".join(
        block.text for block in response.content if block.type == "text"
    )
    return answer_text, response.usage.input_tokens, response.usage.output_tokens

def answer(question):
    kb = load_kb()
    start = time.time()
    text, tok_in, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb), question)
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2)}

if __name__ == "__main__":
    questions = [q.strip() for q in open("eval/questions.txt", encoding="utf-8") if q.strip()]
    results = [answer(q) for q in questions]
    with open("results_baseline.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("done:", len(results), "questions")
