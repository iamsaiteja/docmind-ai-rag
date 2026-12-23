import hmac
import io
import json
import sqlite3
from threading import Lock

import pytest
from openpyxl import load_workbook

import backups
import billing
import estimates
import main
import recovery
import search
from test_privacy import client, headers


def test_rank_keyword_rescue_threshold_and_rerank():
    corpus = {'documents': ['cement rate', 'Steel TMT500 rate', 'Flower garden'],
              'metadatas': [{'source': 'doc', 'page': p} for p in (1, 2, 3)]}
    hits = {'documents': [['cement rate', 'Flower garden']], 'distances': [[.7, 1.95]],
            'metadatas': [[corpus['metadatas'][0], corpus['metadatas'][2]]]}
    assert [m['page'] for _, m in search.rank('TMT500 rate', corpus, hits, 2)] == [2, 1]
    hits['distances'] = [[1.9, 1.95]]
    assert search.rank('Swimming pool?', corpus, hits, 4) == []


def test_no_match_and_empty_question(client, monkeypatch):
    auth = headers(client)
    monkeypatch.setattr(main, 'retrieve_context', lambda *a: (None, []))
    monkeypatch.setattr(main, 'generate', lambda *a, **kw: pytest.fail('No evidence'))
    for path in ['/ask', '/ask-stream']:
        assert client.post(path, headers=auth, json={'question': '  '}).status_code == 422
        result = client.post(path, headers=auth, json={'question': 'Swimming pool?'})
        assert 'Not found' in result.text


def test_document_lifecycle_and_restore(client, tmp_path, monkeypatch):
    import chromadb
    coll = chromadb.PersistentClient(path=str(tmp_path / 'index')).get_or_create_collection(backups.COLLECTION)
    monkeypatch.setattr(main, 'get_collection', lambda: coll)
    monkeypatch.setattr(main, 'extract_chunks', lambda data, name: list(search.chunks('steel', name, 3)))
    monkeypatch.setattr(main, 'get_embeddings', lambda: type('Embed', (), {'embed_documents': lambda self, docs: [[1., 0.]]})())
    first = headers(client)
    second = headers(client, 'other@example.com')
    def upload(key, name='a.pdf', data=b'%PDF-a'):
        return client.post('/upload-pdf', headers=key, files={'files': (name, data)})
    assert upload(first).status_code == 200
    assert upload(first, 'renamed.pdf').status_code == 409
    assert upload(first, data=b'%PDF-b').status_code == 409
    assert client.delete('/documents?filename=a.pdf', headers=second).status_code == 404
    assert upload(second).status_code == 200
    assert client.delete('/documents?filename=a.pdf', headers=first).status_code == 200
    assert client.get('/documents', headers=first).json()['files'] == []
    assert client.get('/documents', headers=second).json()['files'] == ['a.pdf']
    assert client.post('/ask', headers=first, json={'question':'Steel?', 'document':'a.pdf'}).status_code == 404
    archive = backups.snapshot(tmp_path / 'backup', lambda: coll, Lock())
    dst = tmp_path / 'restored'
    backups.restore(archive, dst)
    db = sqlite3.connect(dst / 'docmind.sqlite3')
    assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 2
    assert db.execute('SELECT count(*) FROM sessions').fetchone()[0] == 0
    db.close()
    restored = chromadb.PersistentClient(path=str(dst / 'chroma')).get_collection(backups.COLLECTION)
    assert restored.get()['documents'] == ['steel']
    with pytest.raises(FileExistsError):
        backups.restore(archive, dst)


def test_recovery(client, monkeypatch):
    auth = headers(client)
    for var in ('SMTP_HOST', 'SMTP_FROM', 'SMTP_USER', 'SMTP_PASSWORD'):
        monkeypatch.setenv(var, 'test')
    sent = []
    monkeypatch.setattr(recovery, 'send_code', lambda email, code: sent.append(code))
    for email in ['nobody@example.com', 'first@example.com']:
        assert client.post('/auth/forgot', json={'email': email}).json() == {'ok': True}
    assert len(sent) == 1
    payload = {'code': sent[0], 'password': 'new-passphrase-for-test'}
    assert client.post('/auth/reset', json=payload).status_code == 200
    assert client.post('/auth/reset', json=payload).status_code == 400
    assert client.get('/auth/me', headers=auth).status_code == 401
    assert client.post('/auth/login', json={'email': 'first@example.com', 'password': payload['password']}).status_code == 200


def test_boq(client):
    auth = headers(client)
    data = client.get('/boq/template', headers=auth).content
    def check(data, export=False):
        return client.post('/boq', params={'export': export}, files={'file': ('test.xlsx', data)}, headers=auth)
    report = check(data).json()
    assert report['lowest'] == ['Supplier B']
    assert report['totals'] == [['Supplier A', '26500.00'], ['Supplier B', '26250.00']]
    book = load_workbook(io.BytesIO(check(data, True).content))
    assert book['Comparison']['B3'].value == 26250
    book = load_workbook(io.BytesIO(data))
    for value in [49, '=50+2', -2]:
        book.active['D2'] = value
        buf = io.BytesIO()
        book.save(buf)
        result = check(buf.getvalue())
        if value == 49:
            assert result.json()['lowest'] == [] and not result.json()['comparable']
        else:
            assert result.status_code == 400


@pytest.mark.parametrize('mode', ['test', 'live'])
def test_payment_link_and_webhook(client, monkeypatch, mode):
    auth = headers(client)
    for k, v in {'RAZORPAY_KEY_ID': 'rzp_' + mode + '_fake', 'RAZORPAY_KEY_SECRET': 'fake',
                 'RAZORPAY_WEBHOOK_SECRET': 'fake', 'DOCMIND_DURABLE': 'yes',
                 'DOCMIND_ENABLE_LIVE_PAYMENTS': 'yes'}.items():
        monkeypatch.setenv(k, v)
    entity = {'id':'plink_mock', 'short_url':'https://rzp.io/test', 'currency':'INR', 'status':'paid',
              'amount':60000, 'amount_paid':60000}
    def fake(ref, expires):
        entity['reference_id'] = ref
        return entity
    monkeypatch.setattr(billing, 'payment_link', fake)
    for _ in range(2):
        assert client.post('/billing/link', headers=auth).json()['url'] == entity['short_url']
    def event(secret):
        body = json.dumps({'event':'payment_link.paid','payload':{'payment_link':{'entity':entity}}}).encode()
        sig = hmac.new(secret, body, 'sha256').hexdigest()
        return client.post('/billing/webhook', content=body, headers={'X-Razorpay-Signature':sig})
    assert event(b'bad').status_code == 400
    entity['amount_paid'] = 99
    assert event(b'fake').status_code == 400
    entity['amount_paid'] = 60000
    assert event(b'fake').status_code == 200
    plan = client.get('/auth/me', headers=auth).json()['plan']
    assert plan['tier'] == ('pro' if mode == 'live' else 'free')
    assert event(b'fake').status_code == 200
    assert client.get('/auth/me', headers=auth).json()['plan'] == plan


def test_offline_retrieval_evaluation():
    import evaluation
    assert all(case['retrieval_ok'] for case in evaluation.evaluate())


def test_google_client_multimodal_and_stream(monkeypatch):
    from unittest.mock import Mock
    service = Mock()
    monkeypatch.setattr(main, 'generation_client', lambda: service)
    main.generate(['Read', {'data': b'test', 'mime_type': 'image/png'}], 'test')
    assert service.models.generate_content.call_args.kwargs['contents'][1].inline_data.data == b'test'
    main.generate('question', 'test', stream=True, system_instruction='answer from the PDF')
    assert service.models.generate_content_stream.call_args.kwargs['config'].system_instruction == 'answer from the PDF'
