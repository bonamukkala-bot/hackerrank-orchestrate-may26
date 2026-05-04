# Support Triage Agent

## Install
pip install -r requirements.txt

## Run
$env:GROQ_API_KEY="your_key"   # Windows
python main.py

## Architecture
- Corpus: Markdown files from data/ (hackerrank, claude, visa)
- Retrieval: Keyword overlap scoring per ticket
- LLM: Groq LLaMA 3.3 70B, temp=0.1 for determinism
- Escalation: Explicit rules for fraud, security, billing, outages
- Output: support_tickets/output.csv + log.txt