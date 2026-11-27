"""AI itinerary drafts: guided request, generation, review/edit, refine, and accept into a normal trip."""
import json
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Destination, ItineraryDraft, ItineraryItem, Place, Trip, TripMember
from ..services import ai as ai_service

bp = Blueprint('ai', __name__, url_prefix='/plan-with-ai')
INTERESTS = ['Heritage', 'Nature', 'Beaches', 'Food', 'Markets', 'Museums', 'Spiritual', 'Adventure']
PACES = {'relaxed': 'Relaxed (2–3 things a day)', 'balanced': 'Balanced', 'packed': 'Packed (see as much as possible)'}
REFINEMENTS = ['Less travel time between places', 'More nature and outdoors', 'More family-friendly', 'Lower the budget', 'More local food']


def _form_to_request(form):
    errors, req = {}, {}
    dest_id = form.get('destination_id', type=int)
    dest = db.session.get(Destination, dest_id) if dest_id else None
    typed = form.get('destination', '').strip()
    if not dest and typed:  # a typed name that matches a listed destination links to its places
        dest = Destination.query.filter(db.func.lower(Destination.name) == typed.lower()).first()
    req['destination_id'] = dest.id if dest else None
    req['destination'] = (dest.name if dest else form.get('destination', '').strip())[:100]
    if not req['destination']:
        errors['destination'] = 'Choose or type a destination.'
    days = form.get('days', type=int)
    if not days or not 1 <= days <= ai_service.MAX_DAYS:
        errors['days'] = f'Choose between 1 and {ai_service.MAX_DAYS} days.'
    req['days'] = days or 1
    try:
        start = date.fromisoformat(form.get('start_date', '')) if form.get('start_date') else None
    except ValueError:
        start = None
        errors['start_date'] = 'Use a valid date.'
    if start and start < date.today():
        errors['start_date'] = 'The start date is in the past.'
    req['start_date'] = start.isoformat() if start else None
    travellers = form.get('travellers', type=int)
    if not travellers or not 1 <= travellers <= 30:
        errors['travellers'] = 'Enter between 1 and 30 travellers.'
    req['travellers'] = travellers or 1
    req['traveller_type'] = form.get('traveller_type') if form.get('traveller_type') in ('solo', 'couple', 'family', 'friends') else None
    budget = form.get('budget', type=int)
    if not budget or budget < 500:
        errors['budget'] = 'Enter a budget in rupees (at least ₹500).'
    req['budget_inr'] = budget or 0
    req['budget_basis'] = 'per_person' if form.get('budget_basis') == 'per_person' else 'total'
    req['pace'] = form.get('pace') if form.get('pace') in PACES else 'balanced'
    req['interests'] = [i for i in form.getlist('interests') if i in INTERESTS]
    req['start_from'] = form.get('start_from', '').strip()[:100] or None
    return req, errors


@bp.route('/', methods=['GET', 'POST'])
@login_required
def new():
    configured = ai_service.ai_configured()
    destinations = Destination.query.order_by(Destination.name).all()
    errors, form = {}, request.form
    if request.method == 'POST' and request.form.get('step') == 'parse':
        parsed = ai_service.parse_request_text(request.form.get('prompt', ''))
        match = next((d for d in destinations if parsed.get('destination') and d.name.lower() == parsed['destination'].lower()), None)
        form = {'destination_id': str(match.id) if match else '', 'destination': '' if match else parsed.get('destination', ''),
                'days': str(parsed.get('days', '')), 'travellers': str(parsed.get('travellers', '')),
                'traveller_type': parsed.get('traveller_type', ''), 'budget': str(parsed.get('budget_inr', '')),
                'budget_basis': 'total', 'pace': 'balanced', 'prompt': request.form.get('prompt', '')}
        flash('We filled in what we could read from your request. Check each field before generating.', 'info')
    elif request.method == 'POST':
        req, errors = _form_to_request(request.form)
        if not configured:
            errors['_'] = 'The AI planner is not set up on this server.'
        elif ai_service.daily_usage(current_user.id) >= current_app.config['AI_DAILY_LIMIT']:
            errors['_'] = 'You have reached today\'s limit for AI drafts. Try again tomorrow, or plan the trip by hand.'
        if not errors:
            return _generate_and_redirect(req)
    return render_template('ai/new.html', configured=configured, destinations=destinations, errors=errors, form=form,
                           interests=INTERESTS, paces=PACES)


def _generate_and_redirect(req, refine_of=None):
    places = Place.query.filter_by(destination_id=req['destination_id']).all() if req.get('destination_id') else []
    try:
        result, model = ai_service.generate_draft(req, places)
    except ai_service.AIUnavailable as error:
        ai_service.save_draft(current_user.id, req, error=str(error))
        flash(str(error), 'danger')
        return redirect(url_for('ai.draft', draft_id=refine_of.id) if refine_of else url_for('ai.new'))
    draft = ai_service.save_draft(current_user.id, req, result=result, model=model)
    return redirect(url_for('ai.draft', draft_id=draft.id))


def _own_draft(draft_id):
    draft = ItineraryDraft.query.filter_by(id=draft_id, user_id=current_user.id).first()
    if not draft or not draft.result_json:
        abort(404)
    return draft


@bp.route('/drafts/<int:draft_id>', methods=['GET', 'POST'])
@login_required
def draft(draft_id):
    draft = _own_draft(draft_id)
    req = json.loads(draft.request_json)
    result = json.loads(draft.result_json)
    if request.method == 'POST' and draft.status == 'draft':
        # Save the traveller's edits: every field of every item is editable, removable and movable between days.
        days = []
        for d in range(len(result['days'])):
            days.append({'theme': request.form.get(f'theme-{d}', '')[:120], 'items': []})
        rows = []
        for key in request.form:
            if key.startswith('title-'):
                uid = key[6:]
                if request.form.get(f'remove-{uid}'):
                    continue
                title = request.form[key].strip()[:150]
                if not title:
                    continue
                day = request.form.get(f'day-{uid}', type=int)
                day = max(0, min(day if day is not None else 0, len(days) - 1))
                order = request.form.get(f'order-{uid}', type=float) or 0
                rows.append((day, order, {
                    'title': title, 'time': request.form.get(f'time-{uid}', '')[:5],
                    'notes': request.form.get(f'notes-{uid}', '')[:600],
                    'estimated_cost_inr': max(0, request.form.get(f'cost-{uid}', type=int) or 0),
                    'place_name': request.form.get(f'place-{uid}', '')[:150]}))
        for day, _, item in sorted(rows, key=lambda r: (r[0], r[1])):
            days[day]['items'].append(item)
        result['days'] = days
        draft.result_json = json.dumps(result)
        db.session.commit()
        action = request.form.get('action')
        if action == 'accept':
            return accept(draft, req, result)
        if action == 'refine':
            refinement = request.form.get('refinement', '').strip()[:200] or ', '.join(request.form.getlist('quick'))
            if not refinement:
                flash('Say how you would like the draft changed.', 'warning')
                return redirect(url_for('ai.draft', draft_id=draft.id))
            new_req = {**req, 'refinement': refinement,
                       'previous_titles': [f"Day {i + 1}: " + ', '.join(it['title'] for it in d['items']) for i, d in enumerate(days)]}
            return _generate_and_redirect(new_req, refine_of=draft)
        flash('Draft saved.', 'success')
        return redirect(url_for('ai.draft', draft_id=draft.id))
    total = sum(it['estimated_cost_inr'] for d in result['days'] for it in d['items'])
    start = date.fromisoformat(req['start_date']) if req.get('start_date') else None
    dates = [start + timedelta(days=i) for i in range(len(result['days']))] if start else None
    return render_template('ai/draft.html', draft=draft, req=req, result=result, total=total, dates=dates,
                           refinements=REFINEMENTS, configured=ai_service.ai_configured())


def accept(draft, req, result):
    start = date.fromisoformat(req['start_date']) if req.get('start_date') else ai_service.default_start()
    days = len(result['days'])
    budget = req['budget_inr'] * (req['travellers'] if req.get('budget_basis') == 'per_person' else 1)
    trip = Trip(owner_id=current_user.id, title=result.get('title') or f"{req['destination']} trip",
                destination_id=req.get('destination_id'), destination_name=req['destination'], start_date=start,
                end_date=start + timedelta(days=days - 1), travellers=req['travellers'],
                traveller_type=req.get('traveller_type'), budget_paise=budget * 100, source='ai',
                notes='Drafted with AI. Assumptions: ' + '; '.join(result.get('assumptions') or []) if result.get('assumptions') else None)
    db.session.add(trip)
    db.session.flush()
    db.session.add(TripMember(trip_id=trip.id, user_id=current_user.id, email=current_user.email, role='owner',
                              status='accepted', responded_at=datetime.utcnow()))
    places = {p.name.lower(): p for p in Place.query.filter_by(destination_id=req.get('destination_id'))} if req.get('destination_id') else {}
    for d, day in enumerate(result['days']):
        for pos, it in enumerate(day['items']):
            place = places.get((it.get('place_name') or '').lower())
            db.session.add(ItineraryItem(
                trip_id=trip.id, day_index=d, position=pos, title=it['title'], place_id=place.id if place else None,
                start_time=it.get('time') or None, notes=it.get('notes') or None,
                est_cost_paise=int(it.get('estimated_cost_inr') or 0) * 100, cost_status='estimate',
                is_ai_suggestion=True, created_by=current_user.id))
    draft.status = 'accepted'
    draft.trip_id = trip.id
    db.session.commit()
    flash('Your draft is now a trip. Items marked “AI suggestion” have estimated costs: check details before you go.', 'success')
    return redirect(url_for('trips.detail', trip_id=trip.id))
