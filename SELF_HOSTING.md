# Self-host DocMind

This configuration runs React behind Caddy and one FastAPI worker with local SQLite and Chroma. The default binds only to the host machine. It starts a separate installation with empty volumes. It does not import accounts or files from Render.

## Local trial with Docker Compose v2

From the repository root, use a new directory or preserve your existing backend configuration.

```sh
test -f backend/.env || cp backend/.env.example backend/.env
chmod 600 backend/.env
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl -fsS http://localhost:8080/api/
```

Open [localhost:8080](http://localhost:8080). Registration and the Excel calculator work without external keys. Set GEMINI_API_KEY in backend/.env for document embeddings, visual extraction and answers. Use a key with access to the configured models. Never put API secrets in React variables. After changing backend/.env run `docker compose up -d --force-recreate api`. Set up an admin only when needed with `docker compose exec api python accounts.py`.

Test a sample account, one non-sensitive document and a saved chat. Run `docker compose restart api`, sign back in and verify all three. Run `docker compose stop` to stop the app. Preserve both data volumes and the original Compose project name. Removing the volumes destroys the stored data.

## Publishing on a server you control

Point DNS to the server, allow inbound TCP 80 and 443, and set these values in the repository root .env, replacing both example domains. Keep the API internal. Only Caddy publishes ports.

```dotenv
SITE_ADDRESS=documents.example.com
SITE_ORIGIN=https://documents.example.com
HTTP_BIND=80
HTTPS_BIND=443
```

Run the build command above. Caddy proxies /api/* to FastAPI and handles HTTPS. Verify the certificate, streaming, storage and recovery before accepting customer data. Only one API worker should write these volumes. When behind another proxy, configure trusted client addresses and test per-IP limits. Verify the application with two separate accounts. Review the Gemini data processing terms and get permission before uploading client material.

Optional public build settings in the root .env include REACT_APP_WHATSAPP_NUMBER (international digits only) and the four REACT_APP_FIREBASE_* values in frontend/.env.example. Rebuild web after changing these. Google login also needs the matching backend project and an authorized hostname. Without a number, the team demo link is hidden. Share on WhatsApp opens a draft after confirmation for answers up to 1,500 characters. The answer passes through the WhatsApp URL. Avoid sharing private information. The user chooses the recipient and sends the message.

## Backups and recovery

The API checks at startup and hourly for a snapshot at least 24 hours old. It saves up to seven snapshots in /backup. Each contains a SQLite copy without sessions or reset codes, plus Chroma documents, metadata, IDs and vectors. Previously saved chat text and backups may retain excerpts after an index deletion. Plan a separate retention policy. Files are sensitive, unencrypted at the application layer and on the same host. Use encrypted storage and copy snapshots off-host. Monitor logs for backup failures.

```sh
docker compose exec api ls -lt /backup
docker compose cp api:/backup/docmind-REPLACE.zip ./docmind-restore.zip
```

To restore a trusted snapshot, use a fresh directory with the same dependencies. The command refuses existing targets.

```sh
cd backend
python backups.py ../docmind-restore.zip ../recovered
```

Check the restored files in isolation with DOCMIND_DB_PATH pointing to recovered/docmind.sqlite3 and CHROMA_PATH to recovered/chroma. For Compose, stop the API and use a separate volume or bind mount the restored directory at /data with write access for the image's app user. Keep the old volume for rollback. Reconcile subsequent deletions, password changes and payments before switching over. Session tokens are discarded. Never expose backups to Caddy.

## Optional integrations

- For email recovery, set SMTP_HOST, SMTP_PORT, SMTP_FROM, SMTP_USER and SMTP_PASSWORD in backend/.env. Use implicit TLS, normally port 465. Test delivery with a controlled mailbox. A replacement code expires after 15 minutes, can be used once and signs out all sessions. Google and admin accounts are excluded.
- For [Razorpay Payment Links](https://razorpay.com/docs/api/payments/payment-links/), configure test credentials and a separate webhook secret in backend/.env. Register payment_link.paid at https://YOUR-HOST/api/billing/webhook. Use separate test and live databases and secrets. The server verifies the raw payload signature, amount, currency, reference and stored link ID. Replays are idempotent. Test events never grant Pro. Keep live mode off during testing.
- Only after confirming durable storage, real provider access, webhook delivery, backups and commercial approval, a deployment can deliberately enable live mode using live credentials, DOCMIND_DURABLE=yes and DOCMIND_ENABLE_LIVE_PAYMENTS=yes. One verified ₹600 payment buys 30 days of Pro. There is no auto-renewal, refund processing or ₹25,000 setup charge. Reconcile refunds and missed events separately. Without checkout configuration the existing manual flow remains available.

## Verification

From backend/ with dependencies installed, run the following commands.

```sh
python -m pytest -q
python evaluation.py
python benchmark.py
```

The offline evaluation uses four synthetic pages, six answerable questions and two absent facts. It uses deliberately unhelpful vectors to test lexical recovery. A separate ranking test checks semantic and keyword fusion. Optional `python evaluation.py --live` calls Gemini with synthetic data and may incur charges. Inspect generated answers and citations manually. A matching word alone cannot prove correctness.

The benchmark runs local ASGI bursts of 10, 50 and 100 isolated accounts, one chunk per account, stubbed embeddings and a 30 ms simulated generation. Real model latency, concurrent uploads, internet traffic and large indexes are excluded. Four answer slots and a short bounded wait protect login capacity. Monitor 503 responses under real workloads. Keyword retrieval scans the selected account or file and should be profiled with representative documents before expanding capacity.
