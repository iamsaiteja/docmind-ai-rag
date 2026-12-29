import pytest
from google.genai.errors import ClientError
import provider_retry as retry
import main
from test_privacy import client, headers


def limited(delay='4s'):
    return ClientError(429, {'error': {'message':'private-canary', 'details':[{'retryDelay':delay}]}})


def test_retry_before_first_chunk(monkeypatch, caplog):
    waits, calls = [], []
    monkeypatch.setattr(retry.time, 'sleep', waits.append)
    def generate():
        calls.append(1)
        if len(calls)==1:
            raise limited()
        yield 'answer'
    assert list(retry.stream(generate)) == ['answer']
    assert waits == [4] and len(calls)==2
    assert 'private-canary' not in caplog.text


def test_no_duplicate(monkeypatch):
    monkeypatch.setattr(retry.time, 'sleep', lambda _: pytest.fail('partial answer retried'))
    def generate():
        yield 'partial'
        raise limited()
    stream=retry.stream(generate)
    assert next(stream)=='partial'
    with pytest.raises(ClientError):
        next(stream)


def test_limit_and_non_retryable(monkeypatch):
    waits=[]
    monkeypatch.setattr(retry.time, 'sleep', waits.append)
    def fail():
        raise limited()
    with pytest.raises(ClientError):
        retry.call(fail)
    assert waits==[4]
    assert retry.delay(limited('30s')) is None
    assert retry.delay(ClientError(400,{})) is None


@pytest.mark.parametrize('agent',[True,False])
def test_report_rate_limit(client, monkeypatch, agent, caplog):
    def fail(*args,**kw):
        raise limited('60s')
    auth=headers(client)
    monkeypatch.setattr(main,'generation_client',fail)
    monkeypatch.setattr(main,'retrieve_context',lambda *a:('rate',[]))
    payload=dict(question='rate?',agent=agent)
    r=client.post('/ask-stream',headers=auth,json=payload)
    assert '429' in r.text and 'quota' in r.text
    normal=client.post('/ask',headers=auth,json=payload)
    assert normal.status_code==429
    assert 'private-canary' not in r.text+normal.text+caplog.text


def test_initial_stream_request_is_eager(monkeypatch):
    calls = []
    monkeypatch.setattr(retry.time, 'sleep', lambda _: None)
    def invoke():
        calls.append(1)
        if len(calls) == 1:
            raise limited()
        return iter(['answer'])
    stream = retry.stream(invoke)
    assert len(calls) == 2
    assert list(stream) == ['answer']
