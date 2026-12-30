from types import SimpleNamespace
import main
from test_privacy import client, headers


def test_admin_draft(client, monkeypatch):
    calls = []
    def fake(prompt, model):
        calls.append(prompt)
        return SimpleNamespace(text="Check file size")
    monkeypatch.setattr(main, "generate", fake)
    path = "/admin/qa-cases"
    assert client.post(path).status_code == 401
    auth = headers(client)
    assert client.post(path, headers=auth).status_code == 403
    assert not calls
    main.app.dependency_overrides[main.require_admin] = lambda: {"user_id": "qa", "owner": "qa"}
    try:
        monkeypatch.setattr(main, "limit_questions", lambda session: None)
        assert client.post(path).json() == {"cases": "Check file size"}
        assert len(calls) == 1 and "account isolation" in calls[0]
        monkeypatch.setattr(main, "generate", lambda *args: SimpleNamespace(text=""))
        assert client.post(path).status_code == 502
    finally:
        main.app.dependency_overrides.pop(main.require_admin)
