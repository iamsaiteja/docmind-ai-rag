import json
from types import SimpleNamespace
import main
from answer_options import MARK, separate_questions
from test_privacy import client, headers


def test_all_delimiter_splits_and_filtered_suggestions():
    for cut in range(len(MARK)+1):
        events = [{'type': 'delta', 'text': x} for x in
                  ['Qty [50]', MARK[:cut], MARK[cut:], '\nRate per bag?\nhttps://example.org?\nRate per bag?\nHow much steel?']]
        result = list(separate_questions(events + [{'type': 'done'}]))
        assert ''.join(e['text'] for e in result if e['type'] == 'delta') == 'Qty [50]'
        assert result[-2] == {'type': 'suggestions', 'questions': ['Rate per bag?', 'How much steel?']}
        assert result[-1]['type'] == 'done'


def test_ordinary_answer_survives_missing_marker():
    events = [{'type': 'delta', 'text': 'array[1] ['}, {'type': 'done'}]
    assert ''.join(e.get('text', '') for e in separate_questions(events)) == 'array[1] ['


def test_options_are_scoped_and_validated(client, monkeypatch):
    auth = headers(client)
    monkeypatch.setattr(main, 'retrieve_context', lambda *args: ('Sample rate', []))
    instructions = []
    def generate(prompt, model, stream=False, system_instruction=None):
        instructions.append(system_instruction)
        reply = SimpleNamespace(text='Answer' + MARK + '\nWhat is the rate?')
        return [reply] if stream else reply
    monkeypatch.setattr(main, 'generate', generate)
    payload = {'question': 'details', 'follow_ups': True,
               'preferences': {'language': 'roman-te', 'topics': ['construction'], 'style': 'steps'}}
    r = client.post('/ask', json=payload, headers=auth)
    assert r.json()['answer'] == 'Answer' and r.json()['questions'] == ['What is the rate?']
    assert r.headers['x-content-type-options'] == 'nosniff'
    assert 'construction' in instructions[-1] and 'numbered steps' in instructions[-1]
    stream = client.post('/ask-stream', json=payload, headers=auth)
    events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith('data: ')]
    assert [e['type'] for e in events] == ['sources', 'delta', 'suggestions', 'done']
    assert events[-2]['questions'] == ['What is the rate?']
    assert client.post('/ask', headers=auth, json={**payload, 'preferences': {'topics': ['override!']}}).status_code == 422
    client.post('/ask', headers=headers(client, 'other@example.com'), json={'question': 'details'})
    assert MARK not in instructions[-1] and 'construction' not in instructions[-1]
