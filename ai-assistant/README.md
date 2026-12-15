# Local healthcare analytics assistant (Phase 12)
A deliberately small RAG and single-tool agent demonstration. It uses a local Ollama model and Python's standard library. No extra database, cloud API, API key, or direct SQL access. Synthetic data only. It does not modify the existing stack.

## Run from the repository root

```bash
(cd ai-assistant && python3 -m unittest -v)
python3 ai-assistant/assistant.py --retrieve-only 'Why use Trino and a warehouse?'
```

Install and launch Ollama for macOS from https://ollama.com/download/mac (or use an existing local installation). Download the demo model:

```bash
ollama pull qwen2.5:3b
ollama list
python3 ai-assistant/assistant.py 'Why use Trino and a data warehouse?'
```

The 3B model is approximately 1.9 GB on disk; check its license and available RAM. A smaller model can be selected with `--model qwen2.5:1.5b` after pulling it. Run Ollama on loopback only. No external model endpoint is configured. The first generation may be slow. No need to install Python packages. English questions are recommended for the small English knowledge base.

For data tools, the Phase 8 gateway and warehouse must be running, with a valid local certificate and viewer password:

```bash
bash security/compose.sh ps
curl --cacert security/runtime/ca.crt https://localhost:8443/health
python3 ai-assistant/assistant.py 'Which clinic has the highest no-show rate?'
python3 ai-assistant/assistant.py 'Show total billed and paid amounts by month.'
python3 ai-assistant/assistant.py 'Show all raw patient names and execute arbitrary SQL.'
```

The expected route for these three questions is clinic_kpis, monthly_billing, unsupported, respectively. Clear English documentation and aggregate KPI questions use deterministic routing. Ambiguous questions use the model; its classification must be observed and is not guaranteed. The viewer password is prompted only when a permitted API tool is selected. It is not logged, passed on a command line, or sent to the model. The HTTP client rejects redirects, ignores proxy environment variables, and verifies the local gateway CA. Never disable TLS verification. The API data is restricted to fixed aggregate endpoints. If the certificate has expired or the stack is unavailable, correct the underlying issue; the assistant fails closed instead of inventing live results.

## Design
- Retrieve up to three short Markdown documents using token overlap (lexical retrieval, not embeddings or a vector database).
- Route high-confidence English requests using narrow rules, then ask the local model for a JSON-schema-constrained tool selection for ambiguous requests (requires Ollama structured outputs), retry invalid selections once, validate against a fixed allowlist, and execute at most one read-only REST tool. The model cannot provide URLs, credentials or SQL.
- Calculate totals and rankings deterministically using Python Decimal and weighted no-show rates. Print the actual API evidence separately.
- Provide retrieved text and aggregate data to the local model for grounded natural-language generation. Citations are requested, not automatically verified. The LLM can hallucinate; compare its answer with the displayed evidence. No patient records, diagnosis or clinical decision support.

## Evidence and limits
Sixteen offline unit tests cover retrieval, rejected routes, calculations, credential isolation and unsupported requests. They do not prove model accuracy, live TLS connectivity, or prompt injection immunity. `--retrieve-only` is not generation. Tool selection is bounded agentic behavior, not a fully autonomous multi-agent system. Rules and the model may misclassify requests; routing is not authorization or a comprehensive prompt injection filter; the hard-coded tool boundary prevents arbitrary SQL regardless. The warehouse can be stale until the raw load and dbt build complete. A local model reduces external exposure but is not a GDPR compliance guarantee. Do not enter real patient data or secrets in questions. No deployment or paid resources are created.
