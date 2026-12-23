"""Local ASGI load check. Isolated accounts and Chroma. No external API requests."""
import asyncio
import json
import os
import tempfile
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import accounts
import main


async def benchmark():
    import chromadb
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
        'DOCMIND_DB_PATH': str(Path(folder) / 'users.db'), 'ANONYMIZED_TELEMETRY': 'False'
    }):
        db = chromadb.EphemeralClient().create_collection('load_' + os.urandom(6).hex())
        ids = [f'demo{i}' for i in range(100)]
        with accounts.database() as sql:
            tokens = []
            for uid in ids:
                sql.execute('INSERT INTO users VALUES (?,?,?,?,0,?,?)',
                            (uid, uid + '@example.com', '', '', 0, int(time.time())))
                user = sql.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
                tokens.append(accounts.start_session(sql, user)['token'])
        db.add(ids=ids, embeddings=[[1., 0.]] * 100, documents=[f'Cement bags for {uid}' for uid in ids],
               metadatas=[{'owner': uid, 'source': uid + '.pdf', 'page': 1} for uid in ids])

        def generate(*args, **kwargs):
            time.sleep(.03)
            return SimpleNamespace(text='Sample only')

        async def ask(client, i):
            start = time.perf_counter()
            response = await client.post('/ask', json={'question': 'Cement bags?'},
                                         headers={'Authorization': 'Bearer ' + tokens[i]})
            elapsed = time.perf_counter() - start
            if response.status_code == 200:
                assert [s['source'] for s in response.json()['sources']] == [ids[i] + '.pdf']
            return response.status_code, elapsed

        with patch.object(main, 'get_collection', return_value=db), patch.object(main, 'generate', generate), \
                patch.object(main, 'get_embeddings', return_value=SimpleNamespace(embed_query=lambda q: [1., 0.])):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://test') as client:
                for total in (10, 50, 100):
                    samples = await asyncio.gather(*(ask(client, i) for i in range(total)))
                    status = Counter(code for code, _ in samples)
                    times = sorted(t for _, t in samples)
                    print(json.dumps({'users': total, 'responses': status,
                                      'p95_ms': round(times[int(.95 * total + .999) - 1] * 1000)}))


if __name__ == '__main__':
    asyncio.run(benchmark())
