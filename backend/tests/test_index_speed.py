from unittest.mock import Mock, call
import pytest
import main


def test_reuse_is_per_request_preserves_page_order_and_batch_limit(monkeypatch):
    provider = Mock()
    provider.embed_documents.side_effect = lambda texts: [[float(text)] for text in texts]
    monkeypatch.setattr(main, 'get_embeddings', lambda: provider)
    chunks = [(str(i), {'page': n}) for n, i in enumerate([1, 2, 1, *range(3, 52), 2])]
    for _ in range(2):
        assert main.embed_chunks(chunks) == [[float(t)] for t, _ in chunks]
    assert provider.embed_documents.call_args_list == [
        call([str(i) for i in range(1, 51)]), call(['51'])] * 2


def test_incomplete_response_cannot_shift_source_mapping(monkeypatch):
    provider = Mock()
    provider.embed_documents.return_value = [[1.0]]
    monkeypatch.setattr(main, 'get_embeddings', lambda: provider)
    with pytest.raises(ValueError):
        main.embed_chunks([('a', {}), ('b', {})])


def test_warmup_creates_clients_without_model_calls(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'local-test')
    for name in ('get_collection', 'get_embeddings', 'generation_client'):
        monkeypatch.setattr(main, name, Mock())
    main.warm_index()
    for factory in (main.get_collection, main.get_embeddings, main.generation_client):
        factory.assert_called_once_with()
        assert not factory.return_value.mock_calls
    main.get_collection.side_effect = RuntimeError('initially offline')
    main.warm_index()
