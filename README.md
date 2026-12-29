# DocMind by Saiteja

Upload a PDF or image, ask questions, and get streamed answers with source references. DocMind uses React, FastAPI, ChromaDB, and Gemini. [Current public demo](https://docmind-mocha.vercel.app/)

## Builder tools and self-hosting

Start with the [self-hosting guide](SELF_HOSTING.md) for the Compose setup, backups, recovery, optional payments and evaluation.

- Select a file to focus search. New chat resets focus to all files in your account. Returning to a chat restores its selection when available. Deleting a file removes all indexed chunks for that filename after confirmation. Chat copies and snapshots have a separate lifecycle.
- New uploads reject duplicate filenames or identical file bytes within your account. Older files have no content digest until re-uploaded. Hybrid search combines keyword and vector evidence. Weak matches can return a no-evidence response.
- Open **BOQ & Excel** after signing in. Download the sample, replace its rows with plain values, calculate totals and export the comparison. Enter one supplier per row with item, unit, quantity and INR rate. Totals round each line to the nearest paise. A winner is shown only for identical sets of items, units and quantities. Check taxes, freight and specifications separately. The workbook is processed independently of the AI index.
- Share short answers on WhatsApp after review. Configure the optional team demo link in the self-hosted build.

## Agent mode

See [agent operations](AGENT_OPERATIONS.md) for SQL rate queries, router fine-tuning, Langfuse, RAGAS and Kubernetes.

See [two-file comparisons and agent metrics](AGENT_REVIEW.md) for the comparison workflow, optional Azure inference, and PostgreSQL migration.

Sign in and turn on **Agent mode** beside **BOQ & Excel**. Select one quote to restrict the search or leave the file selection empty to search your account. Try “Find the cement rate per bag in the quote and calculate the cost of 50 bags.” For arithmetic alone, try “50 bags at ₹400 each. What is the total?” Open **Agent activity** below the answer to check the searches and calculated totals. Starting or opening another chat switches the mode off.

The optional `agent: true` field works on both `POST /ask` and `POST /ask-stream`. The JSON response includes `steps`. The stream adds `step` events with a `label` before the usual answer. Ordinary chat remains the default. Each agent request uses one question from the existing quota. LangGraph asks Gemini for up to three tool decisions and then requests a final answer when there is evidence. This can take longer and increase provider costs. Each decision may send recent chat context and earlier tool results to Gemini.

- **Document search** uses the signed-in account and selected file. Gemini can change the search terms after a weak result. Repeated calls stop the loop.
- **BOQ total** multiplies up to 20 quantity and INR rate pairs per call and rounds each line to paise before summing. The server checks that the numbers occur in the current question or retrieved text. Check the item, unit and rate pairing against the quote before relying on a total. The separate Excel calculator still handles workbook uploads.
- Tools are read-only. They cannot delete files, contact suppliers, share answers or make payments. The graph keeps no cross-request state.

Run `python -m pytest tests/test_agent.py -q` from `backend/` for offline checks with scripted Gemini responses. For a live check, use a test account and a non-sensitive PDF containing “Cement costs ₹400 per bag.” Ask the first question above, then verify the source page and a ₹20,000 calculator result. This needs a configured Gemini key.

## Access

| Role | Features |
|---|---|
| Guest | Five questions per guest session about a built-in sample library guide. Guest chats live in the open tab. |
| Registered user | Private indexing of uploaded PDFs, page references, and saved chat history available after signing back in. |
| Admin | A user list with registered emails, roles, signup dates, and last activity. Counts include accounts, accounts active in the last 24 hours, and guest sessions. A guest session is a visit session and may represent a repeat visitor. |

Chat and document access is scoped to the authenticated account on the backend. The admin endpoint returns account metadata and counts. Passwords are stored as salted PBKDF2 hashes, and sign-out revokes the current session. The browser stores the session token in tab storage and keeps chat content out of browser local storage.

Uploaded files are processed in memory. The index persists extracted text, image descriptions, embeddings, file names, and PDF page numbers. Gemini receives JPG, PNG, and WebP images and scanned PDF pages for visual extraction. It also receives text for embeddings and matching excerpts and chat context when generating an answer. Each file can be up to 10 MiB. A PDF can contain up to 100 pages, including at most 12 scanned pages, and up to 1,000 chunks. Encrypted PDFs are unsupported. Upload counts depend on the account plan. Existing shared and anonymous indexes are excluded because their files cannot be mapped safely to signed-in accounts. Account owners should upload their source files again.

## Plans

Signed-in accounts start on Free. Free allows 10 questions and 3 PDFs per day, 1 PDF per upload, and up to 1,000 indexed text chunks. Pro costs ₹600 for 30 days and allows 100 questions and 25 PDFs per day, 5 PDFs per upload, and 5,000 indexed text chunks. Both plans include private PDFs and saved chats. Shared service quotas also apply.

With online checkout disabled, users request Pro in **Plans**. Requests appear first in the **Admin** dashboard. After receiving and confirming payment outside DocMind, select **Activate Pro**. DocMind records the expiration date. The account returns to Free after 30 days and keeps its previously indexed PDFs and chat history. Optional Razorpay checkout supports single payments with verified webhooks. Automatic renewal is not included.

## Local setup

From `backend/`, create a Python 3.12 virtual environment, install `requirements.txt`, and copy `.env.example` to `.env`. Set `GEMINI_API_KEY`, then run `uvicorn main:app --reload`.

From `frontend/`, run `npm ci` and `npm start` with Node 22. Open http://localhost:3000. The local API uses http://localhost:8000.

## Deployment

The public demo runs on Render Free. A restart, idle spin-down, or redeploy clears registered accounts, sessions, saved chats, and the PDF index.

For a deployment that retains accounts and documents, configure a single API instance and one worker with durable storage for both `DOCMIND_DB_PATH` and `CHROMA_PATH`. Set both paths under the actual mounted directory. For a disk mounted at `/var/data`, use `/var/data/docmind.sqlite3` and `/var/data/chroma`. Use a fresh per-account index and back up both stores. SQLite holds account, session, chat, and usage data. Chroma holds the private PDF index.

Set `CORS_ORIGINS` to the exact HTTPS frontend origin and configure the frontend's `REACT_APP_API_URL` with the HTTPS API base URL. Keep provider API keys in backend environment settings.

In the running backend shell, from the directory containing `accounts.py`, run `python accounts.py` to create the admin account on the persistent database. The password prompts are hidden. Use a separate admin email if that address already has a registered account. Sign in with the admin account and open **Admin** in the header.

The current beta uses email addresses supplied during registration. Email verification is still pending. Self-service password recovery for regular email accounts requires SMTP configuration. The API enforces daily quotas for guest starts, authentication, questions, and upload requests. Configure provider quotas and gateway request-size limits before broad rollout. Counts start with the new deployment's database.

## Mobile chat and preferences

- Choose a photo, camera capture or PDFs from **+**. Upload progress covers data transfer. Reading the file includes text extraction, visual recognition where needed, and indexing for search. The API prepares its clients at startup and embeds identical chunks once per upload while retaining the page references. A sleeping host or a scanned document can still take longer.
- When a file is ready, Send works with an empty message. It requests a summary of the selection or a description of a selected image. Select a file to narrow the search. A follow-up under the latest answer fills the draft for review before sending.
- **Settings → Personalize replies** enables style and language defaults and coarse interests inferred from repeated questions in this account's recent chats. Turn this off to omit these hints. Chat deletion removes that chat from the inference. Only validated category names are added to the model request for this feature. No model weights are trained. Settings are per account in this browser.
- **Keep me signed in with Google** lets Firebase remember the identity in the same browser and site. The API verifies a fresh Firebase ID token when reopening a workspace. Turn it off on shared devices. Logout removes the remembered sign-in. Clearing browser data or losing Google authorization may require signing in again. Signing in again after temporary storage resets opens a new, empty workspace.

## Google sign-in

1. Create or select a Firebase project, register a web app, enable **Google** in Firebase Authentication, and add the frontend hostname under **Authorized domains**. For the public demo, use `docmind-mocha.vercel.app`.
2. The public DocMind deployment uses `dockmind-4780f`. For other deployments, set `DOCMIND_FIREBASE_PROJECT_ID` on the API and the matching `REACT_APP_FIREBASE_*` frontend variables shown in `frontend/.env.example`. The project IDs must match. The API verifies tokens against Firebase public signing keys.
3. Deploy the API first, then rebuild and deploy the frontend. Verify Google sign-in, sign-out, and workspace isolation on the authorized HTTPS domain.

Google sign-in creates or reopens a workspace by verified Firebase identity. Existing email/password accounts continue to use their original login. Google sign-in rejects a matching email until an explicit account-linking flow is available.

## Validation

- Backend. Run `python -m pytest -q` from `backend/` with pytest and httpx installed. Isolation tests use a temporary database and mock Gemini.
- Frontend. Run `CI=true npm test -- --watchAll=false` and `CI=true npm run build` from `frontend/`.
- After deployment, use a sample PDF and two regular accounts to verify the second account cannot see the first account's documents or chats. Check guest limits and admin access separately.

Author: Sai Teja Golla · [GitHub](https://github.com/iamsaiteja) · [LinkedIn](https://www.linkedin.com/in/golla-saiteja)
