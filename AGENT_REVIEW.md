# Compare two files

Sign in. Upload two quotes separately, select the first file, enable **Agent mode** and choose the second under **Compare with**. Ask about one line item, for example “What is the cement rate per bag?” Try a first document with “Cement per bag ₹400” and a second with “Cement per bag ₹430”. If both lines are selected and judged comparable, B minus A is ₹30.00. The existing BOQ spreadsheet is better for full schedules.

The JSON and SSE endpoints accept the same body with the usual bearer token.

```json
{"question":"What is the cement rate per bag?","agent":true,"document":"a.pdf","compare_with":"b.pdf"}
```

The server binds both searches to the authenticated account. A comparison counts as one agent question, including blocked prompts. Two LangGraph reader nodes select lines independently. A third model call pairs them. Server code checks IDs, supplies original indexed text and pages, and computes the difference only for identical line templates with one simple INR or ₹ amount per side and a positive equivalence assessment. The comparison does not use conversation history. Search is bounded, OCR or chunk boundaries can distort text, and line selection can be wrong. Check original pages. An incomplete response means at least one reader had no usable evidence.

## Providers and monitoring

Gemini is the default. To use an Azure deployment supporting chat completions and JSON object responses for the three comparison calls, set these backend environment variables in your secret manager.

- DOCMIND_REVIEW_PROVIDER=azure
- AZURE_CHAT_COMPLETIONS_URL with the full trusted HTTPS endpoint including the API version if needed
- AZURE_CHAT_KEY and AZURE_CHAT_DEPLOYMENT

Embedding, image extraction and the other modes still use Google. Enabling Azure shares selected excerpts and the question with that provider. Do a smoke test on non-sensitive files first. Pattern checks on comparison requests and excerpts catch some instruction overrides, emails and numeric identifiers. They cannot guarantee redaction, detect every attack or establish regulatory compliance. Existing upload, chat and backup storage still apply.

Admins can open **Agent metrics** or GET /admin/agent-metrics. The separate SQLite event log contains mode, coarse topic, outcome, time, latency, model label, policy version and available comparison token totals. No raw prompts or filenames are written to this log. At each write it prunes to 30 days and 10,000 events. Snapshots have their own retention. Reporting uses up to 200 events. Topic drift is total variation distance between the most recent 50 topics and the preceding 50. The alert threshold is 0.30. This measures changes in keyword categories, not model accuracy. Logging is best effort and excludes ordinary chat.

## Optional pgvector

Keep one API worker and one instance. SQLite still owns accounts and chats. Start with a separate test database, enable the vector extension as DBA and grant the application role table creation in its own schema. Use a private connection with TLS for remote deployments. Configure DOCMIND_POSTGRES_DSN in backend secrets. The adapter uses exact squared L2 and the existing account-scoped hybrid ranking.

1. Stop writers and make a trusted logical snapshot with the existing backup tools. Keep the original database and index together.
2. From backend run `python pg_store.py /path/to/snapshot.zip` against an empty target. Check the imported count. If interrupted, discard the partial test target and use a new empty one.
3. Set DOCMIND_VECTOR_STORE=postgres and restart with the matching SQLite account database. Verify lookup and deletion using disposable accounts before accepting writes.
4. To roll back before accepting writes, remove the setting and restart. After writes, take a fresh logical snapshot and restore both stores offline with backups.py into a new directory. That restore produces Chroma. Import the same snapshot into a new pgvector database if switching back.

Run `python -m pytest -q` from backend. Set DOCMIND_TEST_DSN only to a disposable pgvector instance for the integration test. Never commit credentials.
