"""Provider contract tests run offline with HTTP mocks, never live credentials."""
import base64
import httpx
import pytest
from app.config import settings
from app.services import speech, llm


def mock_http(monkeypatch, handler):
    client_class = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: client_class(transport=httpx.MockTransport(handler), **kwargs))


def test_speech_transcription_contract(monkeypatch):
    monkeypatch.setattr(settings, 'sarvam_api_key', 'test-key')
    def handler(request):
        assert request.url.path == '/speech-to-text'
        assert request.headers['api-subscription-key'] == 'test-key'
        assert b'hi-IN' in request.content
        return httpx.Response(200, json={'transcript': 'two kilos rice', 'language_code': 'hi-IN'})
    mock_http(monkeypatch, handler)
    result = speech.transcribe(b'test-audio', filename='clip.webm', content_type='audio/webm', language='hi')
    assert result['transcript'] == 'two kilos rice'


def test_speech_upstream_failure_is_recoverable(monkeypatch):
    monkeypatch.setattr(settings, 'sarvam_api_key', 'test-key')
    mock_http(monkeypatch, lambda request: httpx.Response(503, text='unavailable'))
    with pytest.raises(speech.SpeechError) as error:
        speech.transcribe(b'audio', filename='clip.webm', content_type='audio/webm', language='en')
    assert error.value.code == 'stt_failed'


def test_speech_synthesis_contract(monkeypatch):
    monkeypatch.setattr(settings, 'sarvam_api_key', 'test-key')
    monkeypatch.setattr(settings, 'tts_enabled', True)
    mock_http(monkeypatch, lambda request: httpx.Response(200, json={'audios': [base64.b64encode(b'RIFF-test').decode()]}))
    audio, mime = speech.synthesize('Bill saved', 'en')
    assert audio == b'RIFF-test'
    assert mime == 'audio/wav'


def test_llm_network_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(settings, 'llm_provider', 'openai-compatible')
    monkeypatch.setattr(settings, 'llm_api_key', 'test-key')
    mock_http(monkeypatch, lambda request: httpx.Response(503, text='unavailable'))
    command = llm.interpret_with_provider('Tell me today sales', language='en', state='idle', products=[], customers=[])
    assert command.intent == 'query_today'
    assert command.source == 'rules'


def test_llm_structured_command_contract(monkeypatch):
    monkeypatch.setattr(settings, 'llm_provider', 'openai-compatible')
    monkeypatch.setattr(settings, 'llm_api_key', 'test-key')
    def handler(request):
        assert request.url.path.endswith('/chat/completions')
        return httpx.Response(200, json={'choices': [{'message': {'content': '{"intent":"query_stock","product":"rice","confidence":0.9}'}}]})
    mock_http(monkeypatch, handler)
    command = llm.interpret_with_provider('How much rice is left?', language='en', state='idle', products=[], customers=[])
    assert command.intent == 'query_stock'
    assert command.product_query == 'rice'
    assert command.source == 'llm'
