import json
from types import SimpleNamespace
import pytest
import main
from test_privacy import client, headers


@pytest.mark.parametrize("endpoint", ["/ask", "/ask-stream"])
def test_help_without_files(client, monkeypatch, endpoint):
    auth = headers(client)

    def unexpected(*a, **kw):
        pytest.fail("Help must not access the index, model or paid quota")

    for name in ("limit_questions", "get_collection", "generate", "generation_client"):
        monkeypatch.setattr(main, name, unexpected)
    for question, expected in [
        ("Which files can I attach?", "WebP"),
        ("How do I select a specific file?", "Tap the filename"),
        ("How do I add a photo?", "Camera"),
        ("File ela select cheyali?", "file peru"),
    ]:
        result = client.post(
            endpoint, headers=auth, json=dict(question=question, follow_ups=True)
        )
        assert result.status_code == 200
        if endpoint == "/ask":
            data = result.json()
            assert data["file_help"] and data["sources"] == []
            answer = data["answer"]
            related = data["questions"]
        else:
            events = [
                json.loads(line[6:])
                for line in result.text.splitlines()
                if line.startswith("data: ")
            ]
            assert events[0]["file_help"] and events[-1]["type"] == "done"
            answer = events[1]["text"]
            related = events[2]["questions"]
        assert expected in answer and question not in related


@pytest.mark.parametrize("endpoint", ["/ask", "/ask-stream"])
def test_no_files_chat(client, monkeypatch, endpoint):
    auth = headers(client)
    monkeypatch.setattr(main, "retrieve_context", lambda *args: ("", []))

    def generate(prompt, model, system_instruction, stream=False):
        assert "No documents are indexed" in system_instruction
        reply = SimpleNamespace(
            text="Python language" if "Python" in prompt else "Concrete mix"
        )
        return [reply] if stream else reply

    monkeypatch.setattr(main, "generate", generate)
    for question, expected in [
        ("What is Python?", "Python language"),
        ("What is concrete?", "Concrete mix"),
    ]:
        r = client.post(
            endpoint, headers=auth, json=dict(question=question, general_if_empty=True)
        )
        assert expected in r.text
    monkeypatch.setattr(main, "retrieve_context", lambda *args: (None, []))
    r = client.post(
        endpoint,
        headers=auth,
        json=dict(question="Invoice total?", general_if_empty=True),
    )
    assert "Not found in the uploaded documents" in r.text


@pytest.mark.parametrize("language,questions", [
    ("te", ["PDF ela upload cheyali?", "File ela select cheyali?", "Photo ela upload cheyali?"]),
    ("hi", ["PDF kaise upload karu?", "File kaise select karu?", "Photo kaise upload karu?"]),
])
def test_localized_starters(language, questions):
    answers = [main.chat_help.file_help(main.QuestionRequest(question=q))[0] for q in questions]
    assert len(set(answers)) == 3
    assert ("nokku" if language == "te" else "dabao") in answers[0]
