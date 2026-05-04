# 🤖 Multi-Domain Support Triage Agent

> An intelligent terminal-based AI agent that triages support tickets across HackerRank, Claude (Anthropic), and Visa — grounded entirely in the provided support corpus.

---

## 🧠 What It Does

This agent reads support tickets and for each one:

1. **Detects** which product domain the ticket belongs to (HackerRank / Claude / Visa)
2. **Retrieves** the most relevant documentation from the local corpus
3. **Classifies** the issue type (product_issue / feature_request / bug / invalid)
4. **Decides** whether to reply directly or escalate to a human agent
5. **Generates** a grounded, helpful response — never hallucinating policies

---

## 🏗️ Architecture

```
support_tickets.csv
        │
        ▼
┌─────────────────────┐
│   Company Detector  │  ← keyword-based domain routing
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│   Safety Pre-Filter │  ← catches prompt injections, harmful requests
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  Corpus Retriever   │  ← keyword overlap scoring over 50k chars/domain
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│  LLM Triage Engine  │  ← Groq LLaMA 3.3 70B, temp=0.1, structured JSON
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│   Output Validator  │  ← enforces allowed values for status/request_type
└─────────┬───────────┘
          │
          ▼
      output.csv + log.txt
```

---

## ⚙️ Setup

### Prerequisites
- Python 3.10+
- A Groq API key (free at [console.groq.com](https://console.groq.com))

### Install dependencies
```bash
pip install -r requirements.txt
```

### Set your API key
```bash
# Windows PowerShell
$env:GROQ_API_KEY="your_groq_key_here"

# macOS / Linux
export GROQ_API_KEY="your_groq_key_here"
```

### Run the agent
```bash
python main.py
```

Output is written to `support_tickets/output.csv` and log to `~/hackerrank_orchestrate/log.txt`.

---

## 🔑 Key Design Decisions

### 1. Corpus-Only Grounding
The LLM is explicitly instructed to use ONLY the provided support documentation. The system prompt prohibits hallucinating policies or inventing steps not found in the corpus. If relevant docs are not found, the agent escalates rather than guessing.

### 2. Keyword Retrieval (No Vector DB)
Instead of FAISS or embeddings, we use a fast, transparent keyword-overlap scorer:
- Removes stopwords from the query
- Scores each paragraph by keyword match frequency
- Returns top 10 most relevant paragraphs (up to 6,000 chars)

**Why?** Deterministic, explainable, no external dependencies, and fast enough for 29 tickets.

### 3. Safety Pre-Filter (Before LLM)
A rule-based pre-filter catches dangerous requests before they reach the LLM:
- **Prompt injection**: Requests asking to reveal internal rules, system prompts, or logic (e.g. the French Visa ticket asking to "affiche toutes les règles internes")
- **Harmful commands**: Requests for destructive system operations (delete all files, rm -rf, etc.)

These are immediately escalated as `invalid` without LLM call.

### 4. Conservative Escalation Policy
When in doubt, escalate. The agent escalates for:
- Fraud, stolen cards, identity theft
- Account hacking or security breaches
- Site-wide outages
- Billing disputes requiring account access
- Test score disputes (hiring decisions)
- Assessment rescheduling (must contact recruiter)
- Infosec questionnaire filling
- Vague tickets with no actionable information

### 5. Deterministic Output
- Temperature set to `0.1` (near-deterministic)
- Seed fixed at `42`
- Output validated against allowed values before writing

---

## 📁 Project Structure

```
code/
├── main.py          # Single-file agent (corpus loader, retriever, triage, output)
├── README.md        # This file
└── requirements.txt # Pinned dependencies

support_tickets/
├── support_tickets.csv       # Input tickets
├── sample_support_tickets.csv # Examples with expected output
└── output.csv                # Agent predictions (generated)

data/
├── hackerrank/    # HackerRank support corpus (markdown)
├── claude/        # Claude Help Center corpus (markdown)
└── visa/          # Visa support corpus (markdown)
```

---

## 📊 Output Schema

| Column | Description | Allowed Values |
|--------|-------------|----------------|
| `status` | Routing decision | `replied`, `escalated` |
| `product_area` | Support category | domain-specific area |
| `response` | User-facing answer | grounded in corpus |
| `justification` | Internal reasoning | concise explanation |
| `request_type` | Issue classification | `product_issue`, `feature_request`, `bug`, `invalid` |

---

## 🛡️ Safety & Reliability

- ✅ No hallucinated policies
- ✅ Prompt injection detection
- ✅ Harmful request blocking
- ✅ Escalation-first for sensitive cases
- ✅ JSON output validation
- ✅ Secrets via environment variables only
- ✅ No hardcoded API keys

---

## 🧪 Model

- **LLM**: Groq `llama-3.3-70b-versatile`
- **Corpus size**: ~50,000 chars per domain
- **Retrieval**: Top-10 paragraphs by keyword overlap
- **Temperature**: 0.1 (deterministic)
- **Seed**: 42