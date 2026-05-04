import os, csv, json, glob, time
from pathlib import Path
from groq import Groq

# ── Config ────────────────────────────────────────────────────────────────────
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")  # set in env or paste here
DATA_DIR = Path("data")
TICKETS_PATH = Path("support_tickets/support_tickets.csv")
OUTPUT_PATH = Path("support_tickets/output.csv")
LOG_PATH = Path("log.txt")
MODEL = "llama-3.3-70b-versatile"

client = Groq(api_key=GROQ_API_KEY)

# ── Corpus Loader ─────────────────────────────────────────────────────────────
def load_corpus() -> dict[str, str]:
    """Load all markdown files from data/ into a dict keyed by domain."""
    corpus = {"hackerrank": [], "claude": [], "visa": []}
    for domain in corpus:
        domain_dir = DATA_DIR / domain
        for md_file in glob.glob(str(domain_dir / "**/*.md"), recursive=True):
            try:
                text = Path(md_file).read_text(encoding="utf-8", errors="ignore")
                corpus[domain].append(text[:8000])  # cap per file
            except Exception:
                pass
        # also top-level index.md
        index = DATA_DIR / domain / "index.md"
        if index.exists():
            corpus[domain].insert(0, index.read_text(encoding="utf-8", errors="ignore")[:5000])
    return {k: "\n\n---\n\n".join(v)[:50000] for k, v in corpus.items()}


# ── Simple keyword retrieval ──────────────────────────────────────────────────
def retrieve(issue: str, corpus_text: str, top_chars: int = 4000) -> str:
    """Return the most relevant slice of corpus based on keyword overlap."""
    issue_words = set(issue.lower().split())
    paragraphs = corpus_text.split("\n\n")
    scored = []
    for p in paragraphs:
        score = sum(1 for w in issue_words if w in p.lower())
        scored.append((score, p))
    scored.sort(key=lambda x: x[0], reverse=True)
    result = "\n\n".join(p for _, p in scored[:8])
    return result[:top_chars]


# ── Detect company from issue content ────────────────────────────────────────
def detect_company(issue: str, subject: str, company: str) -> str:
    if company and company.strip().lower() not in ("none", ""):
        return company.strip().lower()
    combined = (issue + " " + subject).lower()
    if any(w in combined for w in ["hackerrank", "assessment", "test", "candidate", "interview", "coding challenge"]):
        return "hackerrank"
    if any(w in combined for w in ["claude", "anthropic", "conversation", "artifact", "claude.ai"]):
        return "claude"
    if any(w in combined for w in ["visa", "card", "payment", "transaction", "chargeback", "traveller"]):
        return "visa"
    return "general"


# ── Core LLM call ────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a multi-domain support triage agent. You handle tickets for HackerRank, Claude (Anthropic), and Visa.

Your job for each ticket:
1. Identify the issue type
2. Classify the product area
3. Decide: reply directly OR escalate to a human
4. Generate a grounded response using ONLY the support corpus provided
5. Never hallucinate policies or make up information

ESCALATION RULES — escalate when:
- Fraud, stolen card, unauthorized transactions (Visa)
- Account hacking or security breach
- Site/service completely down (bug affecting all users)
- Legal or compliance issues
- Issue requires account verification you cannot do
- Billing disputes needing human review
- The corpus has NO relevant information

REQUEST TYPE RULES:
- product_issue: user asking how to use a feature or reporting a usage problem
- feature_request: user requesting a new capability
- bug: something is broken/not working as expected
- invalid: spam, out of scope, greetings, irrelevant

OUTPUT FORMAT — respond ONLY with valid JSON, no extra text:
{
  "status": "replied" or "escalated",
  "product_area": "<specific area like 'screen', 'billing', 'privacy', 'travel_support', etc>",
  "response": "<user-facing response, grounded in corpus. If escalating, explain why and say a human will follow up>",
  "justification": "<1-2 sentence internal explanation of your decision>",
  "request_type": "product_issue" or "feature_request" or "bug" or "invalid"
}"""


def triage(issue: str, subject: str, company: str, corpus: dict) -> dict:
    detected = detect_company(issue, subject, company)
    
    # Get relevant corpus
    if detected in corpus:
        relevant_docs = retrieve(issue + " " + subject, corpus[detected])
    else:
        # Search all corpora
        all_text = "\n\n".join(corpus.values())
        relevant_docs = retrieve(issue + " " + subject, all_text)

    user_msg = f"""SUPPORT TICKET:
Company: {company}
Subject: {subject}
Issue: {issue}

RELEVANT SUPPORT DOCUMENTATION:
{relevant_docs}

Triage this ticket and respond with JSON only."""

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg}
            ],
            temperature=0.1,
            max_tokens=800,
        )
        raw = response.choices[0].message.content.strip()
        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        result = json.loads(raw.strip())
        return result
    except json.JSONDecodeError:
        # Fallback: escalate
        return {
            "status": "escalated",
            "product_area": detected if detected != "general" else "unknown",
            "response": "We could not automatically process your request. A support agent will follow up shortly.",
            "justification": "JSON parse error from LLM; defaulting to escalation for safety.",
            "request_type": "product_issue"
        }
    except Exception as e:
        if "429" in str(e):
            print("     ⏳ Rate limited, waiting 30s...")
            time.sleep(30)
            return triage(issue, subject, company, corpus)
        return {
            "status": "escalated",
            "product_area": "general_support",
            "response": f"An error occurred. A support agent will follow up.",
            "justification": f"API error: {str(e)[:300]}",
            "request_type": "product_issue"
        }


# ── Main runner ───────────────────────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  Multi-Domain Support Triage Agent")
    print("=" * 60)

    if not GROQ_API_KEY:
        print("ERROR: Set GROQ_API_KEY environment variable!")
        return

    print("\n[1/3] Loading corpus...")
    corpus = load_corpus()
    for domain, text in corpus.items():
        print(f"  ✓ {domain}: {len(text):,} chars loaded")

    print("\n[2/3] Reading tickets...")
    tickets = []
    with open(TICKETS_PATH, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            tickets.append(row)
    print(f"  ✓ {len(tickets)} tickets loaded")

    print(f"\n[3/3] Processing tickets...\n")
    
    results = []
    log_lines = []

    for i, ticket in enumerate(tickets, 1):
        issue = ticket.get("issue", ticket.get("Issue", ""))
        subject = ticket.get("subject", ticket.get("Subject", ""))
        company = ticket.get("company", ticket.get("Company", "None"))

        print(f"  [{i}/{len(tickets)}] {issue[:60]}...")
        
        result = triage(issue, subject, company, corpus)
        
        # Log
        log_entry = (
            f"\n{'='*60}\n"
            f"TICKET {i}\n"
            f"Issue: {issue}\n"
            f"Subject: {subject}\n"
            f"Company: {company}\n"
            f"--- RESULT ---\n"
            f"Status: {result.get('status')}\n"
            f"Product Area: {result.get('product_area')}\n"
            f"Request Type: {result.get('request_type')}\n"
            f"Justification: {result.get('justification')}\n"
            f"Response: {result.get('response')}\n"
        )
        log_lines.append(log_entry)
        print(f"     → {result.get('status').upper()} | {result.get('product_area')} | {result.get('request_type')}")

        results.append({
            "issue": issue,
            "subject": subject,
            "company": company,
            "status": result.get("status", "escalated"),
            "product_area": result.get("product_area", "unknown"),
            "response": result.get("response", ""),
            "justification": result.get("justification", ""),
            "request_type": result.get("request_type", "product_issue"),
        })

        time.sleep(6)  # avoid rate limits

    # Write output CSV
    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        fieldnames = ["issue", "subject", "company", "status", "product_area", "response", "justification", "request_type"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    # Write log
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines))

    print(f"\n{'='*60}")
    print(f"✅ Done! {len(results)} tickets processed.")
    print(f"📄 Output: {OUTPUT_PATH}")
    print(f"📋 Log:    {LOG_PATH}")
    print("=" * 60)


if __name__ == "__main__":
    main()
