"""The Gemini provider: request shape, key handling, response parsing and every failure path. No network calls."""
import json

import pytest
import requests

from safarnama.services import ai

REQ = {'destination': 'Goa', 'days': 2, 'travellers': 4, 'budget_inr': 25000, 'budget_basis': 'total'}
DRAFT = {'title': 'Goa with family', 'summary': 'Beaches and churches', 'assumptions': ['Scooter rental'], 'days': [
    {'theme': 'North', 'items': [{'title': 'Fort Aguada', 'time': '09:00', 'notes': '', 'estimated_cost_inr': 200, 'place_name': 'Fort Aguada'}]},
    {'theme': 'South', 'items': [{'title': 'Palolem Beach', 'time': '', 'notes': '', 'estimated_cost_inr': 0, 'place_name': ''}]}]}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body) if isinstance(body, dict) else str(body)

    def json(self):
        if not isinstance(self._body, dict):
            raise ValueError('not json')
        return self._body


def ok_body(text, finish='STOP', extra_parts=()):
    return {'candidates': [{'content': {'parts': [*extra_parts, {'text': text}]}, 'finishReason': finish}],
            'modelVersion': 'gemini-flash-test'}


@pytest.fixture()
def gemini(app, monkeypatch):
    app.config['GEMINI_API_KEY'] = 'test-key-not-real'
    app.config['AI_MODEL'] = 'gemini-flash-latest'
    calls = []

    def install(response):
        def fake_post(url, json=None, timeout=None, headers=None):
            calls.append({'url': url, 'json': json, 'headers': headers, 'timeout': timeout})
            if isinstance(response, Exception):
                raise response
            return response
        monkeypatch.setattr(ai.requests, 'post', fake_post)
        return calls
    return install


def test_success_sends_key_in_header_and_parses_json(gemini):
    calls = gemini(FakeResponse(200, ok_body(json.dumps(DRAFT))))
    draft, model = ai.generate_draft(REQ, [])
    call = calls[0]
    assert call['url'].endswith('/models/gemini-flash-latest:generateContent')
    assert 'key=' not in call['url'] and call['headers']['x-goog-api-key'] == 'test-key-not-real'
    assert call['json']['generationConfig']['responseMimeType'] == 'application/json'
    assert call['json']['generationConfig']['responseSchema']['type'] == 'OBJECT'
    assert 'Safarnama' in call['json']['systemInstruction']['parts'][0]['text']
    assert 'Goa' in call['json']['contents'][0]['parts'][0]['text']
    assert model == 'gemini-flash-test' and draft['days'][0]['items'][0]['title'] == 'Fort Aguada'


def test_thought_parts_are_ignored(gemini):
    gemini(FakeResponse(200, ok_body(json.dumps(DRAFT), extra_parts=[{'text': 'thinking...', 'thought': True}])))
    draft, _ = ai.generate_draft(REQ, [])
    assert draft['title'] == 'Goa with family'


@pytest.mark.parametrize('response, message', [
    (FakeResponse(429, {'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED'}}), 'usage limit'),
    (FakeResponse(400, {'error': {'code': 400, 'status': 'INVALID_ARGUMENT', 'details': [{'reason': 'API_KEY_INVALID'}]}}), 'server configuration'),
    (FakeResponse(403, {'error': {'code': 403, 'status': 'PERMISSION_DENIED'}}), 'server configuration'),
    (FakeResponse(404, {'error': {'code': 404, 'status': 'NOT_FOUND'}}), 'model was not found'),
    (FakeResponse(400, {'error': {'code': 400, 'status': 'INVALID_ARGUMENT'}}), 'could not process'),
    (FakeResponse(503, {'error': {'code': 503, 'status': 'UNAVAILABLE'}}), 'temporarily unavailable'),
    (FakeResponse(500, 'gateway error'), 'temporarily unavailable'),
    (requests.Timeout(), 'took too long'),
    (requests.ConnectionError(), 'Could not reach'),
    (FakeResponse(200, ok_body('not json at all')), 'unexpected format'),
    (FakeResponse(200, ok_body('{"title": "x"', finish='MAX_TOKENS')), 'too long to finish'),
    (FakeResponse(200, ok_body('', finish='SAFETY')), 'could not help'),
    (FakeResponse(200, {'promptFeedback': {'blockReason': 'SAFETY'}}), 'could not help'),
    (FakeResponse(200, {'candidates': []}), 'came back empty'),
    (FakeResponse(200, ok_body(json.dumps({'title': '', 'summary': '', 'assumptions': [], 'days': [{'theme': '', 'items': []}]}))), 'no activities'),
])
def test_failures_become_clear_messages(gemini, response, message):
    gemini(response)
    with pytest.raises(ai.AIUnavailable) as excinfo:
        ai.generate_draft(REQ, [])
    assert message in str(excinfo.value)


def test_key_is_never_logged(gemini, caplog):
    gemini(FakeResponse(403, {'error': {'code': 403, 'status': 'PERMISSION_DENIED'}}))
    with pytest.raises(ai.AIUnavailable):
        ai.generate_draft(REQ, [])
    assert 'test-key-not-real' not in caplog.text


def test_unconfigured_makes_no_request(app, monkeypatch):
    app.config['GEMINI_API_KEY'] = None
    monkeypatch.setattr(ai.requests, 'post', lambda *a, **k: pytest.fail('should not call the API'))
    with pytest.raises(ai.AIUnavailable, match='not set up'):
        ai.generate_draft(REQ, [])
