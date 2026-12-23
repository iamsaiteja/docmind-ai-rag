"""Exercise the real Gemini SDK against a local, scripted HTTP transport."""
import json
from types import SimpleNamespace

import httpx
import pytest
from google import genai
from google.genai import types

import doc_agent
import main
from test_privacy import client, headers


@pytest.fixture
def planner(monkeypatch):
    actions = []
    requests = []

    def reply(request):
        body = json.loads(request.content)
        requests.append(json.loads(body['contents'][0]['parts'][0]['text']))
        assert body['toolConfig']['functionCallingConfig']['mode'] == 'ANY'
        name, args = actions.pop(0)
        call = {'name': name, 'args': args}
        return httpx.Response(200, json={'candidates': [{'content': {
            'role': 'model', 'parts': [{'functionCall': call}]}}]})

    options = types.HttpOptions(client_args={'transport': httpx.MockTransport(reply), 'trust_env': False})
    with genai.Client(api_key='local-test', http_options=options) as sdk:
        monkeypatch.setattr(main, 'generation_client', lambda: sdk)
        yield actions, requests


def search(text):
    return 'search_documents', {'query': text}


def boq(quantity, rate):
    return 'boq_total', {'lines': [{'quantity': quantity, 'unit_rate': rate}]}


def test_search_then_calculate_with_account_and_file_scope(client, planner, monkeypatch, tmp_path):
    import chromadb
    actions, requests = planner
    auth, other = headers(client), headers(client, 'second@example.com')
    owner, other_id = [client.get('/auth/me', headers=h).json()['id'] for h in (auth, other)]
    coll = chromadb.PersistentClient(path=str(tmp_path / 'index')).get_or_create_collection('quotes')
    coll.add(ids=['a', 'b', 'c'], embeddings=[[1., 0.]] * 3,
             documents=['Cement per bag INR 400', 'Cement private price 200', 'Cement different file 300'],
             metadatas=[{'owner': who, 'source': name, 'page': 4}
                        for who, name in [(owner, 'a.pdf'), (other_id, 'a.pdf'), (owner, 'b.pdf')]])
    monkeypatch.setattr(main, 'get_collection', lambda: coll)
    monkeypatch.setattr(main, 'get_embeddings', lambda: SimpleNamespace(embed_query=lambda q: [1., 0.]))
    actions.extend([search('cement'), boq('50', '400'), ('finish', {})])
    prompts = []
    def answer(prompt, model, stream, system_instruction):
        assert stream
        prompts.append(prompt)
        return [SimpleNamespace(text='₹20,000'), SimpleNamespace(text=' (a.pdf, page 4)')]
    monkeypatch.setattr(main, 'generate', answer)
    res = client.post('/ask-stream', headers=auth, json={
        'agent': True, 'question': 'Cost of 50 bags?', 'document': 'a.pdf'})
    events = [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith('data: ')]
    assert [e['type'] for e in events] == ['step', 'step', 'sources', 'delta', 'delta', 'done']
    assert events[1]['label'].endswith('₹20000.00')
    assert events[2]['sources'] == [{'source': 'a.pdf', 'page': 4, 'snippet': 'Cement per bag INR 400'}]
    assert 'INR 400' in requests[1]['observations'][0]['result']['excerpts']
    assert requests[2]['observations'][1]['result']['total_inr'] == '20000.00'
    assert '20000.00' in prompts[0]
    for secret in ['private price', 'different file', owner, other_id]:
        assert secret not in str([events, requests, prompts])


def test_no_matches_replan_with_budget_and_no_hallucinations(client, planner, monkeypatch):
    actions, requests = planner
    actions.extend([search(s) for s in ['steel', 'rebar', 'TMT', 'fourth']])
    monkeypatch.setattr(main, 'retrieve_context', lambda *args: (None, []))
    monkeypatch.setattr(main, 'generate', lambda *a, **k: pytest.fail('no evidence'))
    res = client.post('/ask', headers=headers(client), json={'agent': True, 'question': 'steel?'})
    assert 'Not found' in res.json()['answer']
    assert len(res.json()['steps']) == len(requests) == 3
    assert len(actions) == 1


def test_calculator_without_index_and_duplicate_stop(client, planner, monkeypatch):
    actions, requests = planner
    actions.extend([boq('1.5', '10.01')] * 2)
    monkeypatch.setattr(main, 'get_collection', lambda: pytest.fail('no document lookup needed'))
    monkeypatch.setattr(main, 'generate', lambda *a, **k: [SimpleNamespace(text='₹15.02')])
    res = client.post('/ask', headers=headers(client),
                      json={'agent': True, 'question': '1.5 kg at ₹10.01 per kg?'})
    assert res.json()['steps'] == ['BOQ total · ₹15.02']
    assert res.json()['answer'] == '₹15.02'
    assert len(requests) == 2


def test_unverified_rate_requires_clarification(client, planner, monkeypatch):
    planner[0].extend([boq('10', '500'), ('finish', {})])
    monkeypatch.setattr(main, 'generate', lambda *a, **k: pytest.fail('invented rate'))
    res = client.post('/ask', headers=headers(client), json={'agent': True, 'question': '10 units?'})
    assert 'provide' in res.json()['answer']
    assert '500' not in res.text


@pytest.mark.parametrize('action', [('send_email', {}), ('search_documents', {'query': 'x', 'owner': 'x'}),
                                    boq('-1', '100'), boq('1', '2.123')])
def test_untrusted_tool_arguments_fail_closed(action, client, planner, monkeypatch):
    planner[0].append(action)
    monkeypatch.setattr(main, 'get_collection', lambda: pytest.fail('invalid search'))
    res = client.post('/ask', headers=headers(client), json={'agent': True, 'question': 'check'})
    assert res.status_code == 502
    assert 'owner' not in res.text


def test_agent_requires_login_and_honors_question_quota(client, monkeypatch):
    monkeypatch.setattr(main, 'generation_client', lambda: pytest.fail('must not reach Gemini'))
    guest = {'Authorization': 'Bearer ' + client.post('/sessions').json()['token']}
    body = {'agent': True, 'question': 'find price'}
    for path in ['/ask', '/ask-stream']:
        assert client.post(path, json=body).status_code == 401
        assert client.post(path, headers=guest, json=body).status_code == 403
    def exhausted(session):
        raise main.HTTPException(429)
    monkeypatch.setattr(main, 'limit_questions', exhausted)
    assert client.post('/ask-stream', headers=headers(client), json=body).status_code == 429


def test_multiple_items_round_each_line_before_sum():
    args = {'lines': [{'quantity': '1.5', 'unit_rate': '10.01'},
                      {'quantity': '2', 'unit_rate': '1200'}]}
    result = doc_agent.calculate(args, '1.5 at 10.01 plus 2 at ₹1,200')
    assert result == {'line_amounts': ['15.02', '2400.00'], 'total_inr': '2415.02'}


def test_stream_provider_failure_hides_details(client, monkeypatch):
    def unavailable():
        raise RuntimeError('private-provider-detail')
    monkeypatch.setattr(main, 'generation_client', unavailable)
    res = client.post('/ask-stream', headers=headers(client), json={'question': 'find', 'agent': True})
    assert json.loads(res.text[6:])['type'] == 'error'
    assert 'private-provider-detail' not in res.text
