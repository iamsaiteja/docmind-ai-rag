# Operating the DocMind agent

## Try a rate query

Sign in and upload two sample files separately. Put “Cement per bag ₹400” in the first and “Cement per bag INR 430” in the second. Enable **Agent mode**, clear the file focus and leave **Compare with** off. Ask “What is the average cement rate per bag?” Look for **SQL rate query** in Agent activity. The expected average for those two lines is ₹415.

The LangGraph planner can choose a rate query, search, calculation or finish. The SQL tool accepts an item, unit and an operation (min, max, average, count or list). The server supplies account and optional file scope. It copies matching format rows to request-local SQLite, sets query-only mode and binds parameters to fixed SQL. No generated SQL runs on the account database. Exact duplicate lines on the same page are counted once. The model sees at most ten source examples, plus aggregate data. Averages are unweighted. Only explicit single-line INR rates in the sample format are parsed. OCR, line wrapping, punctuation and comma-formatted prices can cause missed or partial data. Verify against original pages before use.

## Optional trained router

The **Fine-tune tool router** workflow trains the encoder and classification head of a small BERT model for three tool labels. It uses 210 synthetic examples, with 12 separate evaluation prompts. It freezes word embeddings. The initial score uses a new random classification head. This is a regression fixture, not a production benchmark. No customer files are used.

From the repository root in a separate Python 3.12 environment, install CPU PyTorch 2.8.0, then run

```sh
pip install -r training/requirements.txt pydantic
python training/train.py
PYTHONPATH=backend python training/smoke.py
```

The workflow keeps the tokenizer, weights and metrics.json as the docmind-router artifact for 30 days. To enable inference, install the same training dependencies alongside the backend and set DOCMIND_ROUTER_DIR to the absolute extracted model folder containing config.json. The loader reads only local safetensors. A confident prediction (at least 0.8) adds a suggestion to the planner. The existing tool validation remains in force. The default lightweight image omits PyTorch and model weights. Remove the setting and restart to disable hints.

## Evaluation and tracing

Use a separate environment with ragas==0.4.4. Run `python backend/evaluate_retrieval.py` for three small lexical ranking checks. For your own labelled searches use `python backend/evaluate_retrieval.py --jsonl cases.jsonl`. Each line contains a list of actual retrieved IDs and a list of human-approved reference IDs.

```json
{"retrieved_context_ids":["A:1","B:3"],"reference_context_ids":["A:1"]}
```

The report averages per-question ID precision and recall. Empty retrieval scores zero. These metrics measure retrieval, not generated answer quality. This evaluation requires no hosted judge.

Langfuse export is off by default. Configure DOCMIND_LANGFUSE=1, LANGFUSE_BASE_URL, LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY through backend secrets. Use a trusted project endpoint. Restart and issue one synthetic agent request. Look for docmind.agent or docmind.compare. Only operational metadata is attached, including policy, model, outcome, elapsed time and reported comparison tokens where available. No prompt, file, answer or user ID is attached. Test export uses a local in-memory sink. Production delivery requires a connected Langfuse project.

## Kubernetes

The **Kubernetes smoke** workflow creates a temporary kind cluster on a GitHub runner. It builds both images, loads them into kind, installs deploy/kubernetes.yaml, checks the UI and API, restarts the API, and checks the guest session again. The runner removes the cluster. deploy/smoke.sh is scoped to that disposable context. It creates no public endpoint.

For an existing cluster, use a dedicated namespace with a default storage class and a docmind-config Secret containing backend configuration, including GEMINI_API_KEY and CORS_ORIGINS. Publish both images to a registry accessible by the cluster. Replace both local image tags with immutable registry image references in a deployment copy. Review the selected context, namespace, PVC and any existing resource names before applying. Both Services are internal. Use a TLS ingress in front of web for external access. Keep the API at one replica while SQLite handles accounts. The data volume does not replace backups. Arrange separate snapshot storage before serving real users. This is a fresh installation and never imports Render data automatically.

## Live checks

The **Live provider checks** workflow makes one guest request to DocMind’s deployed Render endpoint, checks two expected facts, and logs the guest out. It exercises the deployed Gemini-backed path, not the unmerged branch. Azure uses the structured comparison client with synthetic lines and requires repository secrets AZURE_CHAT_KEY, AZURE_CHAT_COMPLETIONS_URL and AZURE_CHAT_DEPLOYMENT. Missing Azure configuration produces a skip warning. Only “Live Azure selection verified” confirms success. Re-run manually after configuration. Live calls may consume provider quota.
