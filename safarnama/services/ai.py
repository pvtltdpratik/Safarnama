"""AI itinerary drafts through the Google Gemini API (generateContent, REST).

The key stays on the server (GEMINI_API_KEY) and is sent in the x-goog-api-key header, never in a URL or to the
browser. Output is constrained to a JSON schema, then validated again here, because whatever the model returns is a
*draft*: costs and timings are estimates the traveller must review.
"""
import json
import logging
from datetime import date, datetime, timedelta

import requests
from flask import current_app

from ..extensions import db
from ..models import ItineraryDraft

log = logging.getLogger(__name__)

MAX_DAYS = 14
MAX_ITEMS_PER_DAY = 8


class AIUnavailable(Exception):
    """The provider is not configured, or failed in a way the traveller should see."""


GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
REQUEST_TIMEOUT = 120  # seconds; a long multi-day draft can take a while

# Gemini's responseSchema is an OpenAPI subset (no additionalProperties); propertyOrdering keeps field order stable.
_ITEM = {
    'type': 'OBJECT',
    'properties': {
        'title': {'type': 'STRING'},
        'time': {'type': 'STRING', 'description': 'HH:MM 24-hour, or empty if flexible'},
        'notes': {'type': 'STRING'},
        'estimated_cost_inr': {'type': 'INTEGER', 'description': 'Estimated total for the whole group, in rupees. 0 if free or unknown.'},
        'place_name': {'type': 'STRING', 'description': 'Exact name from the known-places list, or empty'},
    },
    'required': ['title', 'time', 'notes', 'estimated_cost_inr', 'place_name'],
    'propertyOrdering': ['title', 'time', 'notes', 'estimated_cost_inr', 'place_name'],
}
DRAFT_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'title': {'type': 'STRING'},
        'summary': {'type': 'STRING'},
        'assumptions': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'days': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {'theme': {'type': 'STRING'}, 'items': {'type': 'ARRAY', 'items': _ITEM}},
                'required': ['theme', 'items'],
                'propertyOrdering': ['theme', 'items'],
            },
        },
    },
    'required': ['title', 'summary', 'assumptions', 'days'],
    'propertyOrdering': ['title', 'summary', 'assumptions', 'days'],
}

SYSTEM_PROMPT = """You plan realistic day-by-day travel itineraries in India for {app_name}, a trip-planning product.

Write a draft the traveller will edit, not a final plan:
- Keep each day achievable for the stated pace and group; group nearby places together and leave time for meals and travel between places.
- Prefer the known places supplied for the destination and copy their names exactly into place_name when you use one.
- Costs are rough estimates in Indian rupees for the whole group. Say what an estimate covers in the notes (e.g. "entry tickets for 4, approx.").
- Never state opening hours, ticket prices, availability, weather or travel times as facts. When a detail matters, tell the traveller to check it.
- List every assumption you made (dates, budget split, transport) in assumptions.
- Use plain, warm, specific language. No emoji."""


def ai_configured():
    key = current_app.config.get('GEMINI_API_KEY') or ''
    return bool(key.strip())


def _user_prompt(req, places):
    lines = [
        f"Destination: {req['destination']}",
        f"Days: {req['days']}" + (f" (starting {req['start_date']})" if req.get('start_date') else ''),
        f"Travellers: {req['travellers']} ({req.get('traveller_type') or 'not specified'})",
        f"Budget: ₹{req['budget_inr']:,} {'per person' if req.get('budget_basis') == 'per_person' else 'in total'} for the trip",
        f"Pace: {req.get('pace') or 'balanced'}",
    ]
    if req.get('interests'):
        lines.append(f"Interests: {', '.join(req['interests'])}")
    if req.get('start_from'):
        lines.append(f"Arriving from / transport: {req['start_from']}")
    if req.get('refinement'):
        lines.append(f"Refine the previous draft: {req['refinement']}")
    if req.get('previous_titles'):
        lines.append('Previous draft (for refinement): ' + ' | '.join(req['previous_titles']))
    if places:
        lines.append('Known places at this destination (name — category, area):')
        lines += [f'- {p.name} — {p.category}, {p.area or ""}' for p in places]
    lines.append(f"Return exactly {req['days']} days.")
    return '\n'.join(lines)


def validate_draft(data, expected_days):
    """Normalises model output. Raises AIUnavailable when it is unusable."""
    if not isinstance(data, dict) or not isinstance(data.get('days'), list) or not data['days']:
        raise AIUnavailable('The draft came back empty. Try again, or adjust your request.')
    days = []
    for day in data['days'][:min(expected_days, MAX_DAYS)]:
        items = []
        for it in (day.get('items') or [])[:MAX_ITEMS_PER_DAY]:
            title = str(it.get('title') or '').strip()[:150]
            if not title:
                continue
            time = str(it.get('time') or '').strip()
            try:
                time = datetime.strptime(time, '%H:%M').strftime('%H:%M') if time else ''
            except ValueError:
                time = ''
            cost = it.get('estimated_cost_inr') or 0
            cost = max(0, min(int(cost) if isinstance(cost, (int, float)) else 0, 10_000_000))
            items.append({'title': title, 'time': time, 'notes': str(it.get('notes') or '').strip()[:600],
                          'estimated_cost_inr': cost, 'place_name': str(it.get('place_name') or '').strip()[:150]})
        days.append({'theme': str(day.get('theme') or '').strip()[:120], 'items': items})
    while len(days) < expected_days:
        days.append({'theme': '', 'items': []})
    if not any(d['items'] for d in days):
        raise AIUnavailable('The draft had no activities in it. Try again, or add more detail to your request.')
    return {
        'title': str(data.get('title') or '').strip()[:150],
        'summary': str(data.get('summary') or '').strip()[:800],
        'assumptions': [str(a).strip()[:300] for a in (data.get('assumptions') or []) if str(a).strip()][:10],
        'days': days,
    }


def daily_usage(user_id):
    since = datetime.utcnow() - timedelta(days=1)
    return ItineraryDraft.query.filter(ItineraryDraft.user_id == user_id, ItineraryDraft.created_at >= since).count()


def _call_gemini(model, body):
    """POSTs to generateContent. Returns the parsed JSON body or raises AIUnavailable with a user-facing message."""
    try:
        resp = requests.post(GEMINI_URL.format(model=model), json=body, timeout=REQUEST_TIMEOUT,
                             headers={'x-goog-api-key': current_app.config['GEMINI_API_KEY'],
                                      'Content-Type': 'application/json'})
    except requests.Timeout:
        raise AIUnavailable('The AI planner took too long to answer. Try fewer days, or try again.')
    except requests.RequestException:
        raise AIUnavailable("Could not reach the AI planner. Check the server's connection and try again.")
    if resp.status_code == 200:
        try:
            return resp.json()
        except ValueError:
            raise AIUnavailable('The AI planner sent back an unreadable answer. Try again.')
    try:
        error = resp.json().get('error') or {}
    except ValueError:
        error = {}
    status = error.get('status', '')
    reasons = json.dumps(error.get('details') or [])
    log.error('Gemini returned HTTP %s (%s)', resp.status_code, status or 'no status')  # never log the key
    if resp.status_code == 429 or status == 'RESOURCE_EXHAUSTED':
        raise AIUnavailable('The AI planner has reached its usage limit for now (free tier). Wait a minute and try again.')
    if resp.status_code in (401, 403) or status in ('PERMISSION_DENIED', 'UNAUTHENTICATED') or 'API_KEY_INVALID' in reasons:
        raise AIUnavailable('The AI planner is not available (server configuration). Your request was not used.')
    if resp.status_code == 404:
        raise AIUnavailable('The configured AI model was not found (server configuration).')
    if resp.status_code == 400:
        raise AIUnavailable('The AI planner could not process this request. Try shortening it.')
    raise AIUnavailable('The AI planner is temporarily unavailable. Try again shortly.')


def generate_draft(req, places):
    """Calls the model and returns (validated draft, model name). Raises AIUnavailable with a user-facing message."""
    if not ai_configured():
        raise AIUnavailable('The AI planner is not set up on this server.')
    model = current_app.config['AI_MODEL']
    data = _call_gemini(model, {
        'systemInstruction': {'parts': [{'text': SYSTEM_PROMPT.replace('{app_name}', current_app.config['APP_NAME'])}]},
        'contents': [{'role': 'user', 'parts': [{'text': _user_prompt(req, places)}]}],
        'generationConfig': {
            'responseMimeType': 'application/json',
            'responseSchema': DRAFT_SCHEMA,
            'temperature': 0.7,
            'maxOutputTokens': 16384,
        },
    })

    if (data.get('promptFeedback') or {}).get('blockReason'):
        raise AIUnavailable('The AI planner could not help with this request. Try rephrasing it.')
    candidates = data.get('candidates') or []
    if not candidates:
        raise AIUnavailable('The draft came back empty. Try again.')
    candidate = candidates[0]
    finish = candidate.get('finishReason', '')
    if finish == 'MAX_TOKENS':
        raise AIUnavailable('The draft was too long to finish. Try fewer days or a shorter request.')
    if finish in ('SAFETY', 'RECITATION', 'BLOCKLIST', 'PROHIBITED_CONTENT', 'SPII'):
        raise AIUnavailable('The AI planner could not help with this request. Try rephrasing it.')
    # Thinking models can return thought parts first; the answer is the text not marked as a thought.
    text = ''.join(part.get('text', '') for part in (candidate.get('content') or {}).get('parts', []) if not part.get('thought'))
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        raise AIUnavailable('The draft came back in an unexpected format. Try again.')
    return validate_draft(parsed, req['days']), data.get('modelVersion') or model


def save_draft(user_id, req, result=None, error=None, model=None):
    draft = ItineraryDraft(user_id=user_id, request_json=json.dumps(req, default=str),
                           result_json=json.dumps(result) if result else None,
                           status='draft' if result else 'failed', error=error, model=model)
    db.session.add(draft)
    db.session.commit()
    return draft


def parse_request_text(text):
    """Best-effort reading of a free-text request like '4 days in Goa, ₹25,000, family of 4'. Fields it cannot find stay None."""
    import re
    t = (text or '').lower().replace(',', '')
    out = {}
    m = re.search(r'(\d{1,2})\s*(?:days?|nights?)', t)
    if m:
        out['days'] = int(m.group(1))
    m = re.search(r'(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)\s*(k|lakh|l)?', t) or re.search(r'(\d+(?:\.\d+)?)\s*(k|lakh)\b', t)
    if m:
        value = float(m.group(1)) * {'k': 1000, 'lakh': 100000, 'l': 100000}.get(m.group(2) or '', 1)
        out['budget_inr'] = int(value)
    m = re.search(r'(?:family|group|party) of (\d+)', t) or re.search(r'(\d+)\s*(?:people|persons|adults|travellers|travelers|pax)', t)
    if m:
        out['travellers'] = int(m.group(1))
    for word, kind in (('family', 'family'), ('couple', 'couple'), ('honeymoon', 'couple'), ('solo', 'solo'), ('friends', 'friends')):
        if word in t:
            out['traveller_type'] = kind
            if kind == 'couple' and 'travellers' not in out:
                out['travellers'] = 2
            if kind == 'solo':
                out['travellers'] = 1
            break
    # "in <one to three words>" ending at punctuation, a number, the end, or a joining word ("for", "with", ...)
    m = re.search(r'\bin ([a-z]+(?: [a-z]+){0,2}?)(?=\s*(?:$|[^a-z ])|\s+(?:for|with|on|from|and|under)\b)', (text or '').lower())
    if m:
        out['destination'] = m.group(1).strip().title()
    return out


def default_start():
    return date.today() + timedelta(days=30)
