"""Trips: creation, the day-by-day planner, group members and voting, shared expenses, packing and documents.

Permissions (enforced here, on every route, through security.get_trip_for):
  owner  – everything, including inviting people, changing roles and deleting the trip
  editor – edit trip details and the itinerary, packing list, add proposals to the itinerary
  viewer – read the trip, propose and vote, record and view expenses
Documents are private to the person who uploaded them, whatever their role.
"""
import secrets
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import (Destination, Expense, ExpenseShare, ItineraryItem, PackingItem, Place, Proposal, Settlement,
                      Trip, TripDocument, TripMember, User, Vote)
from ..money import format_inr, split_evenly, to_paise
from ..security import ROLE_RANK, get_trip_for
from ..services import expenses as expense_calc
from ..services.mailer import send_mail
from ..services.notify import notify
from ..services.storage import DOC_TYPES, MAX_DOC_BYTES, UploadError, delete_file, path_for, save_upload
from ..services.weather import trip_weather

bp = Blueprint('trips', __name__, url_prefix='/trips')
MAX_TRIP_DAYS = 30
TRAVELLER_TYPES = ('solo', 'couple', 'family', 'friends')
DOC_KINDS = {'ticket': 'Ticket', 'id': 'ID document', 'booking': 'Booking confirmation', 'insurance': 'Insurance', 'other': 'Other'}
PACKING_TEMPLATES = {
    'Essentials': ['ID card or passport', 'Phone and charger', 'Wallet and cards', 'Medicines you take'],
    'Clothing': ['Comfortable walking shoes', 'Light layers', 'Sleepwear'],
    'Toiletries': ['Toothbrush and toothpaste', 'Sunscreen', 'Personal toiletries'],
    'Documents': ['Booking confirmations', 'Travel insurance details'],
}


# ─────────────────────────── helpers ───────────────────────────

def wants_json():
    return request.is_json or request.accept_mimetypes.best == 'application/json'


def parse_trip_form(form, existing=None):
    """Returns (values, errors). Server-side validation for create and edit."""
    errors, v = {}, {}
    v['title'] = form.get('title', '').strip()[:150]
    dest_id = form.get('destination_id', type=int)
    dest = db.session.get(Destination, dest_id) if dest_id else None
    v['destination_id'] = dest.id if dest else None
    v['destination_name'] = (dest.name if dest else form.get('destination_name', '').strip())[:150]
    if not v['destination_name']:
        errors['destination_name'] = 'Choose a destination or type one in.'
    if not v['title']:
        v['title'] = f"{v['destination_name']} trip" if v['destination_name'] else ''
        if not v['title']:
            errors['title'] = 'Give the trip a name.'
    try:
        v['start_date'] = date.fromisoformat(form.get('start_date', ''))
        v['end_date'] = date.fromisoformat(form.get('end_date', ''))
    except ValueError:
        errors['start_date'] = 'Choose start and end dates.'
    else:
        if v['end_date'] < v['start_date']:
            errors['end_date'] = 'The end date must be on or after the start date.'
        elif (v['end_date'] - v['start_date']).days + 1 > MAX_TRIP_DAYS:
            errors['end_date'] = f'Trips can be up to {MAX_TRIP_DAYS} days.'
        elif existing is None and v['start_date'] < date.today() - timedelta(days=1):
            errors['start_date'] = 'The start date is in the past.'
    travellers = form.get('travellers', type=int)
    if not travellers or not 1 <= travellers <= 50:
        errors['travellers'] = 'Enter between 1 and 50 travellers.'
    v['travellers'] = travellers or 1
    t_type = form.get('traveller_type', '')
    v['traveller_type'] = t_type if t_type in TRAVELLER_TYPES else None
    budget = to_paise(form.get('budget', ''))
    if form.get('budget', '').strip() and budget is None:
        errors['budget'] = 'Enter the budget as a number of rupees, e.g. 25000.'
    v['budget_paise'] = budget or 0
    v['notes'] = form.get('notes', '').strip()[:2000] or None
    return v, errors


def renumber(trip_id, day_index):
    items = (ItineraryItem.query.filter_by(trip_id=trip_id, day_index=day_index)
             .order_by(ItineraryItem.position, ItineraryItem.id).all())
    for i, it in enumerate(items):
        it.position = i
    return items


def move_item(item, day_index, position):
    """Moves an item to (day_index, position), renumbering both days. Caller commits."""
    trip = item.trip
    if not 0 <= day_index < trip.day_count:
        raise ValueError('That day is outside the trip dates.')
    old_day = item.day_index
    item.day_index = day_index
    item.position = -1
    db.session.flush()
    if old_day != day_index:
        renumber(trip.id, old_day)
    others = [i for i in ItineraryItem.query.filter_by(trip_id=trip.id, day_index=day_index)
              .order_by(ItineraryItem.position, ItineraryItem.id).all() if i.id != item.id]
    position = max(0, min(position, len(others)))
    others.insert(position, item)
    for i, it in enumerate(others):
        it.position = i


def parse_item_form(form, trip):
    errors, v = {}, {}
    v['title'] = form.get('title', '').strip()[:150]
    place_id = form.get('place_id', type=int)
    place = db.session.get(Place, place_id) if place_id else None
    if place and trip.destination_id and place.destination_id != trip.destination_id:
        place = None
    v['place_id'] = place.id if place else None
    if not v['title'] and place:
        v['title'] = place.name
    if not v['title']:
        errors['title'] = 'Name the place or activity.'
    t = form.get('start_time', '').strip()
    if t:
        try:
            v['start_time'] = datetime.strptime(t, '%H:%M').strftime('%H:%M')
        except ValueError:
            errors['start_time'] = 'Use a time like 09:30.'
    else:
        v['start_time'] = None
    cost = to_paise(form.get('est_cost', ''))
    if form.get('est_cost', '').strip() and cost is None:
        errors['est_cost'] = 'Enter a cost in rupees, e.g. 1200.'
    v['est_cost_paise'] = cost or 0
    v['cost_status'] = 'confirmed' if form.get('cost_status') == 'confirmed' else 'estimate'
    v['notes'] = form.get('notes', '').strip()[:1000] or None
    day = form.get('day_index', type=int)
    if day is None or not 0 <= day < trip.day_count:
        errors['day_index'] = 'Choose a day within the trip.'
    v['day_index'] = day
    return v, errors


def trip_budget(trip):
    rows = db.session.query(ItineraryItem.cost_status, func.coalesce(func.sum(ItineraryItem.est_cost_paise), 0)) \
        .filter_by(trip_id=trip.id).group_by(ItineraryItem.cost_status).all()
    totals = {k: v for k, v in rows}
    planned = totals.get('estimate', 0) + totals.get('confirmed', 0)
    return {'estimate': totals.get('estimate', 0), 'confirmed': totals.get('confirmed', 0), 'planned': planned,
            'budget': trip.budget_paise, 'pct': min(100, round(planned * 100 / trip.budget_paise)) if trip.budget_paise else None,
            'over': bool(trip.budget_paise and planned > trip.budget_paise)}


def accepted_members(trip):
    return (TripMember.query.filter_by(trip_id=trip.id, status='accepted')
            .order_by(TripMember.role.desc(), TripMember.id).all())


# ─────────────────────────── trips ───────────────────────────

@bp.route('/')
@login_required
def index():
    rows = (db.session.query(Trip, TripMember).join(TripMember, TripMember.trip_id == Trip.id)
            .filter(TripMember.user_id == current_user.id, TripMember.status == 'accepted')
            .order_by(Trip.start_date).all())
    today = date.today()
    upcoming = [(t, m) for t, m in rows if t.end_date >= today]
    past = [(t, m) for t, m in rows if t.end_date < today][::-1]
    invites = TripMember.query.filter_by(email=current_user.email, status='pending').all()
    counts = dict(db.session.query(ItineraryItem.trip_id, func.count(ItineraryItem.id))
                  .filter(ItineraryItem.trip_id.in_([t.id for t, _ in rows] or [0])).group_by(ItineraryItem.trip_id).all())
    return render_template('trips/index.html', upcoming=upcoming, past=past, invites=invites, counts=counts)


@bp.route('/new', methods=['GET', 'POST'])
@login_required
def new():
    destinations = Destination.query.order_by(Destination.name).all()
    errors, form = {}, request.form
    if request.method == 'POST':
        values, errors = parse_trip_form(form)
        if not errors:
            trip = Trip(owner_id=current_user.id, **values)
            db.session.add(trip)
            db.session.flush()
            db.session.add(TripMember(trip_id=trip.id, user_id=current_user.id, email=current_user.email,
                                      role='owner', status='accepted', responded_at=datetime.utcnow()))
            db.session.commit()
            flash('Trip created. Add the first place to Day 1 to start your itinerary.', 'success')
            return redirect(url_for('trips.detail', trip_id=trip.id))
    else:
        dest = request.args.get('destination_id', type=int)
        start = date.today() + timedelta(days=30)
        form = {'destination_id': str(dest or ''), 'start_date': start.isoformat(),
                'end_date': (start + timedelta(days=3)).isoformat(), 'travellers': '2'}
    return render_template('trips/new.html', destinations=destinations, errors=errors, form=form)


@bp.route('/<int:trip_id>')
@login_required
def detail(trip_id):
    trip, member = get_trip_for(trip_id)
    items = trip.items.order_by(ItineraryItem.day_index, ItineraryItem.position, ItineraryItem.id).all()
    days = [{'index': i, 'date': trip.day_date(i), 'entries': []} for i in range(trip.day_count)]
    for it in items:
        days[min(it.day_index, trip.day_count - 1)]['entries'].append(it)
    places = Place.query.filter_by(destination_id=trip.destination_id).order_by(Place.name).all() if trip.destination_id else []
    return render_template('trips/detail.html', trip=trip, member=member, days=days, places=places,
                           budget=trip_budget(trip), weather=trip_weather(trip),
                           can_edit=ROLE_RANK[member.role] >= ROLE_RANK['editor'], tab='itinerary')


@bp.route('/<int:trip_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(trip_id):
    trip, member = get_trip_for(trip_id, 'editor')
    errors, form = {}, request.form
    if request.method == 'POST':
        values, errors = parse_trip_form(form, existing=trip)
        if not errors:
            new_days = (values['end_date'] - values['start_date']).days + 1
            orphaned = trip.items.filter(ItineraryItem.day_index >= new_days).order_by(ItineraryItem.day_index, ItineraryItem.position).all()
            for k, v in values.items():
                setattr(trip, k, v)
            if orphaned:
                base = trip.items.filter(ItineraryItem.day_index == new_days - 1).count()
                for i, it in enumerate(orphaned):
                    it.day_index = new_days - 1
                    it.position = base + i
                flash(f'The trip is shorter now, so {len(orphaned)} item(s) from removed days were moved to the last day. Review them.', 'warning')
            db.session.commit()
            flash('Trip details saved.', 'success')
            return redirect(url_for('trips.detail', trip_id=trip.id))
    else:
        form = {'title': trip.title, 'destination_id': str(trip.destination_id or ''), 'destination_name': trip.destination_name,
                'start_date': trip.start_date.isoformat(), 'end_date': trip.end_date.isoformat(),
                'travellers': str(trip.travellers), 'traveller_type': trip.traveller_type or '',
                'budget': f'{trip.budget_paise / 100:.0f}' if trip.budget_paise else '', 'notes': trip.notes or ''}
    return render_template('trips/edit.html', trip=trip, member=member, errors=errors, form=form,
                           destinations=Destination.query.order_by(Destination.name).all())


@bp.route('/<int:trip_id>/delete', methods=['POST'])
@login_required
def delete(trip_id):
    trip, _ = get_trip_for(trip_id, 'owner')
    for doc in TripDocument.query.filter_by(trip_id=trip.id).all():
        delete_file('VAULT_DIR', doc.stored_name)
        db.session.delete(doc)
    for model in (PackingItem, Settlement):
        model.query.filter_by(trip_id=trip.id).delete()
    for e in Expense.query.filter_by(trip_id=trip.id).all():
        db.session.delete(e)
    for p in Proposal.query.filter_by(trip_id=trip.id).all():
        db.session.delete(p)
    db.session.delete(trip)
    db.session.commit()
    flash('Trip deleted.', 'success')
    return redirect(url_for('trips.index'))


# ─────────────────────────── itinerary ───────────────────────────

@bp.route('/<int:trip_id>/items', methods=['POST'])
@login_required
def add_item(trip_id):
    trip, _ = get_trip_for(trip_id, 'editor')
    values, errors = parse_item_form(request.form, trip)
    if not errors:
        dup = ItineraryItem.query.filter_by(trip_id=trip.id, day_index=values['day_index']).filter(
            (func.lower(ItineraryItem.title) == values['title'].lower()) |
            ((ItineraryItem.place_id == values['place_id']) & (ItineraryItem.place_id.isnot(None)))).first()
        if dup and not request.form.get('allow_duplicate'):
            errors['title'] = f'“{dup.title}” is already on this day.'
    if errors:
        flash(' '.join(errors.values()), 'danger')
        return redirect(url_for('trips.detail', trip_id=trip.id, _anchor=f"day-{request.form.get('day_index', 0)}"))
    position = ItineraryItem.query.filter_by(trip_id=trip.id, day_index=values['day_index']).count()
    db.session.add(ItineraryItem(trip_id=trip.id, position=position, created_by=current_user.id, **values))
    db.session.commit()
    flash(f'Added “{values["title"]}” to Day {values["day_index"] + 1}.', 'success')
    return redirect(url_for('trips.detail', trip_id=trip.id, _anchor=f'day-{values["day_index"]}'))


def _item(trip, item_id):
    item = ItineraryItem.query.filter_by(id=item_id, trip_id=trip.id).first()
    if not item:
        abort(404)
    return item


@bp.route('/<int:trip_id>/items/<int:item_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_item(trip_id, item_id):
    trip, member = get_trip_for(trip_id, 'editor')
    item = _item(trip, item_id)
    errors = {}
    if request.method == 'POST':
        values, errors = parse_item_form(request.form, trip)
        if not errors:
            new_day = values.pop('day_index')
            for k, v in values.items():
                setattr(item, k, v)
            item.is_ai_suggestion = False
            if new_day != item.day_index:
                move_item(item, new_day, 10 ** 6)
            db.session.commit()
            flash('Saved.', 'success')
            return redirect(url_for('trips.detail', trip_id=trip.id, _anchor=f'day-{item.day_index}'))
    places = Place.query.filter_by(destination_id=trip.destination_id).order_by(Place.name).all() if trip.destination_id else []
    return render_template('trips/item_edit.html', trip=trip, item=item, errors=errors, places=places, member=member)


@bp.route('/<int:trip_id>/items/<int:item_id>/delete', methods=['POST'])
@login_required
def delete_item(trip_id, item_id):
    trip, _ = get_trip_for(trip_id, 'editor')
    item = _item(trip, item_id)
    day = item.day_index
    db.session.delete(item)
    db.session.flush()
    renumber(trip.id, day)
    db.session.commit()
    flash(f'Removed “{item.title}”.', 'success')
    return redirect(url_for('trips.detail', trip_id=trip.id, _anchor=f'day-{day}'))


@bp.route('/<int:trip_id>/items/<int:item_id>/reorder', methods=['POST'])
@login_required
def reorder_item(trip_id, item_id):
    """JSON: {day_index, position}. Used by drag and drop and the move buttons."""
    trip, _ = get_trip_for(trip_id, 'editor')
    item = _item(trip, item_id)
    data = request.get_json(silent=True) or {}
    try:
        day, pos = int(data['day_index']), int(data['position'])
        move_item(item, day, pos)
    except (KeyError, TypeError, ValueError) as error:
        db.session.rollback()
        return jsonify(error=str(error) if isinstance(error, ValueError) else 'Send day_index and position.'), 400
    db.session.commit()
    return jsonify(ok=True, day_index=item.day_index, position=item.position, budget=trip_budget(trip))


@bp.route('/<int:trip_id>/items/<int:item_id>/move', methods=['POST'])
@login_required
def move(trip_id, item_id):
    """No-JavaScript fallback for the move buttons."""
    trip, _ = get_trip_for(trip_id, 'editor')
    item = _item(trip, item_id)
    direction = request.form.get('direction')
    try:
        if direction == 'up':
            move_item(item, item.day_index, item.position - 1)
        elif direction == 'down':
            move_item(item, item.day_index, item.position + 1)
        elif direction == 'prev-day':
            move_item(item, item.day_index - 1, 10 ** 6)
        elif direction == 'next-day':
            move_item(item, item.day_index + 1, 10 ** 6)
        db.session.commit()
    except ValueError as error:
        db.session.rollback()
        flash(str(error), 'warning')
    return redirect(url_for('trips.detail', trip_id=trip.id, _anchor=f'item-{item.id}'))


# ─────────────────────────── group: members, invites, proposals ───────────────────────────

@bp.route('/<int:trip_id>/group')
@login_required
def group(trip_id):
    trip, member = get_trip_for(trip_id)
    members = TripMember.query.filter_by(trip_id=trip.id).order_by(TripMember.status, TripMember.id).all()
    proposals = Proposal.query.filter_by(trip_id=trip.id).order_by(Proposal.status, Proposal.created_at.desc()).all()
    my_votes = {v.proposal_id: v.value for v in Vote.query.filter(Vote.user_id == current_user.id,
                Vote.proposal_id.in_([p.id for p in proposals] or [0]))}
    tallies = {}
    for p in proposals:
        up = p.votes.filter_by(value=1).count()
        down = p.votes.filter_by(value=-1).count()
        tallies[p.id] = (up, down)
    places = Place.query.filter_by(destination_id=trip.destination_id).order_by(Place.name).all() if trip.destination_id else []
    return render_template('trips/group.html', trip=trip, member=member, members=members, proposals=proposals,
                           my_votes=my_votes, tallies=tallies, places=places, tab='group',
                           can_edit=ROLE_RANK[member.role] >= ROLE_RANK['editor'])


@bp.route('/<int:trip_id>/invite', methods=['POST'])
@login_required
def invite(trip_id):
    trip, _ = get_trip_for(trip_id, 'owner')
    email = request.form.get('email', '').strip().lower()
    role = request.form.get('role') if request.form.get('role') in ('editor', 'viewer') else 'viewer'
    if '@' not in email or len(email) > 120:
        flash('Enter a valid e-mail address.', 'danger')
        return redirect(url_for('trips.group', trip_id=trip.id))
    existing = TripMember.query.filter_by(trip_id=trip.id, email=email).first()
    if existing and existing.status in ('accepted', 'pending'):
        flash(f'{email} is already {"on this trip" if existing.status == "accepted" else "invited"}.', 'info')
        return redirect(url_for('trips.group', trip_id=trip.id))
    member = existing or TripMember(trip_id=trip.id, email=email)
    member.role, member.status = role, 'pending'
    member.invite_token = secrets.token_urlsafe(24)
    member.invited_by = current_user.id
    db.session.add(member)
    user = User.query.filter_by(email=email).first()
    link = url_for('trips.invitation', token=member.invite_token, _external=True)
    if user:
        notify(user.id, f'{current_user.display_name} invited you to “{trip.title}”.', url_for('trips.invitation', token=member.invite_token))
    db.session.commit()
    sent = send_mail(email, f'{current_user.display_name} invited you to plan “{trip.title}”',
                     f'{current_user.display_name} invited you to join the trip “{trip.title}” '
                     f'({trip.start_date:%d %b} – {trip.end_date:%d %b %Y}) on {current_app.config["APP_NAME"]} as {role}.\n\n'
                     f'Open the invitation: {link}\n\nSign in or create an account with this e-mail address to accept.')
    flash('Invitation sent by e-mail.' if sent else 'Invitation created. E-mail is not configured, so copy the invitation link below and send it yourself.',
          'success' if sent else 'warning')
    return redirect(url_for('trips.group', trip_id=trip.id))


@bp.route('/invites/<token>', methods=['GET', 'POST'])
@login_required
def invitation(token):
    member = TripMember.query.filter_by(invite_token=token).first_or_404()
    trip = member.trip
    if member.email != current_user.email:
        return render_template('trips/invite_wrong_account.html', invite_email=member.email), 403
    if request.method == 'POST' and member.status == 'pending':
        if request.form.get('answer') == 'accept':
            member.status, member.user_id = 'accepted', current_user.id
            notify(trip.owner_id, f'{current_user.display_name} joined “{trip.title}”.', url_for('trips.group', trip_id=trip.id))
            flash(f'You joined “{trip.title}”.', 'success')
        else:
            member.status = 'declined'
            flash('Invitation declined.', 'info')
        member.responded_at = datetime.utcnow()
        member.invite_token = None
        db.session.commit()
        return redirect(url_for('trips.detail', trip_id=trip.id) if member.status == 'accepted' else url_for('trips.index'))
    return render_template('trips/invitation.html', member=member, trip=trip)


@bp.route('/<int:trip_id>/members/<int:member_id>', methods=['POST'])
@login_required
def update_member(trip_id, member_id):
    trip, _ = get_trip_for(trip_id, 'owner')
    m = TripMember.query.filter_by(id=member_id, trip_id=trip.id).first_or_404()
    if m.role == 'owner':
        abort(400, description='The owner cannot be changed or removed.')
    if request.form.get('action') == 'remove':
        db.session.delete(m)
        flash(f'{m.email} no longer has access to this trip.', 'success')
    elif request.form.get('role') in ('editor', 'viewer'):
        m.role = request.form['role']
        flash(f'{m.email} is now {m.role}.', 'success')
    db.session.commit()
    return redirect(url_for('trips.group', trip_id=trip.id))


@bp.route('/<int:trip_id>/leave', methods=['POST'])
@login_required
def leave(trip_id):
    trip, member = get_trip_for(trip_id)
    if member.role == 'owner':
        abort(400, description='The owner cannot leave their own trip. Delete it instead.')
    db.session.delete(member)
    db.session.commit()
    flash(f'You left “{trip.title}”.', 'info')
    return redirect(url_for('trips.index'))


@bp.route('/<int:trip_id>/proposals', methods=['POST'])
@login_required
def propose(trip_id):
    trip, _ = get_trip_for(trip_id)
    title = request.form.get('title', '').strip()[:150]
    place_id = request.form.get('place_id', type=int)
    place = db.session.get(Place, place_id) if place_id else None
    if not title and place:
        title = place.name
    if not title:
        flash('Name the place or activity you are suggesting.', 'danger')
    else:
        db.session.add(Proposal(trip_id=trip.id, title=title, place_id=place.id if place else None,
                                description=request.form.get('description', '').strip()[:500] or None, created_by=current_user.id))
        db.session.commit()
        flash('Suggestion added. Members can now vote on it.', 'success')
    return redirect(url_for('trips.group', trip_id=trip.id, _anchor='proposals'))


@bp.route('/<int:trip_id>/proposals/<int:pid>/vote', methods=['POST'])
@login_required
def vote(trip_id, pid):
    trip, _ = get_trip_for(trip_id)
    proposal = Proposal.query.filter_by(id=pid, trip_id=trip.id, status='open').first_or_404()
    value = request.form.get('value', type=int)
    existing = Vote.query.filter_by(proposal_id=proposal.id, user_id=current_user.id).first()
    if value not in (1, -1) or (existing and existing.value == value):
        if existing:
            db.session.delete(existing)  # pressing your current vote again withdraws it
        msg = 'Vote withdrawn.'
    elif existing:
        existing.value = value
        msg = 'Vote changed.'
    else:
        db.session.add(Vote(proposal_id=proposal.id, user_id=current_user.id, value=value))
        msg = 'Vote recorded.'
    db.session.commit()
    flash(msg, 'success')
    return redirect(url_for('trips.group', trip_id=trip.id, _anchor=f'proposal-{pid}'))


@bp.route('/<int:trip_id>/proposals/<int:pid>/resolve', methods=['POST'])
@login_required
def resolve_proposal(trip_id, pid):
    trip, _ = get_trip_for(trip_id, 'editor')
    proposal = Proposal.query.filter_by(id=pid, trip_id=trip.id, status='open').first_or_404()
    if request.form.get('action') == 'add':
        day = request.form.get('day_index', type=int)
        if day is None or not 0 <= day < trip.day_count:
            flash('Choose a day within the trip.', 'danger')
            return redirect(url_for('trips.group', trip_id=trip.id))
        pos = ItineraryItem.query.filter_by(trip_id=trip.id, day_index=day).count()
        db.session.add(ItineraryItem(trip_id=trip.id, day_index=day, position=pos, title=proposal.title,
                                     place_id=proposal.place_id, notes=proposal.description, created_by=current_user.id))
        proposal.status = 'added'
        flash(f'Added “{proposal.title}” to Day {day + 1}.', 'success')
    else:
        proposal.status = 'dismissed'
        flash('Suggestion closed.', 'info')
    db.session.commit()
    return redirect(url_for('trips.group', trip_id=trip.id, _anchor='proposals'))


# ─────────────────────────── expenses ───────────────────────────

@bp.route('/<int:trip_id>/expenses', methods=['GET', 'POST'])
@login_required
def expenses(trip_id):
    trip, member = get_trip_for(trip_id)
    members = accepted_members(trip)
    users = {m.user_id: m.user for m in members}
    if request.method == 'POST':
        desc = request.form.get('description', '').strip()[:150]
        amount = to_paise(request.form.get('amount', ''))
        payer = request.form.get('paid_by', type=int)
        participants = [int(u) for u in request.form.getlist('participants') if u.isdigit() and int(u) in users]
        try:
            spent_on = date.fromisoformat(request.form.get('spent_on', ''))
        except ValueError:
            spent_on = None
        problems = []
        if not desc:
            problems.append('Describe the expense.')
        if not amount or amount <= 0:
            problems.append('Enter an amount greater than zero.')
        if payer not in users:
            problems.append('Choose who paid.')
        if not participants:
            problems.append('Choose at least one person to split it between.')
        if not spent_on:
            problems.append('Choose the date.')
        if problems:
            flash(' '.join(problems), 'danger')
        else:
            e = Expense(trip_id=trip.id, description=desc, amount_paise=amount, paid_by=payer, spent_on=spent_on,
                        created_by=current_user.id)
            e.shares = [ExpenseShare(user_id=uid, share_paise=s) for uid, s in zip(sorted(participants), split_evenly(amount, len(participants)))]
            db.session.add(e)
            db.session.commit()
            flash(f'Added {format_inr(amount)} for “{desc}”.', 'success')
            return redirect(url_for('trips.expenses', trip_id=trip.id))
    expense_rows = Expense.query.filter_by(trip_id=trip.id).order_by(Expense.spent_on.desc(), Expense.id.desc()).all()
    settlement_rows = Settlement.query.filter_by(trip_id=trip.id).order_by(Settlement.created_at.desc()).all()
    net, paid, share = expense_calc.balances(expense_rows, settlement_rows)
    all_ids = set(users) | set(net)
    people = {uid: users.get(uid) or db.session.get(User, uid) for uid in all_ids}
    return render_template('trips/expenses.html', trip=trip, member=member, members=members, expenses=expense_rows,
                           settlements=settlement_rows, net=net, paid=paid, share=share, people=people,
                           transfers=expense_calc.suggested_transfers(net), tab='expenses',
                           total=sum(e.amount_paise for e in expense_rows))


@bp.route('/<int:trip_id>/expenses/<int:expense_id>/delete', methods=['POST'])
@login_required
def delete_expense(trip_id, expense_id):
    trip, member = get_trip_for(trip_id)
    e = Expense.query.filter_by(id=expense_id, trip_id=trip.id).first_or_404()
    if e.created_by != current_user.id and member.role != 'owner':
        abort(403)
    db.session.delete(e)
    db.session.commit()
    flash('Expense deleted. Balances are updated.', 'success')
    return redirect(url_for('trips.expenses', trip_id=trip.id))


@bp.route('/<int:trip_id>/settlements', methods=['POST'])
@login_required
def settle(trip_id):
    trip, _ = get_trip_for(trip_id)
    users = {m.user_id for m in accepted_members(trip)}
    frm, to = request.form.get('from_user', type=int), request.form.get('to_user', type=int)
    amount = to_paise(request.form.get('amount', ''))
    if frm not in users or to not in users or frm == to or not amount:
        flash('Choose two different members and an amount.', 'danger')
    elif current_user.id not in (frm, to):
        flash('Only the people involved can record a repayment between them.', 'danger')
    else:
        db.session.add(Settlement(trip_id=trip.id, from_user=frm, to_user=to, amount_paise=amount,
                                  note=request.form.get('note', '').strip()[:150] or None, recorded_by=current_user.id))
        other = to if frm == current_user.id else frm
        notify(other, f'{current_user.display_name} recorded a repayment of {format_inr(amount)} on “{trip.title}”.',
               url_for('trips.expenses', trip_id=trip.id))
        db.session.commit()
        flash(f"Repayment recorded. This is a record only: {current_app.config['APP_NAME']} did not move any money.", 'success')
    return redirect(url_for('trips.expenses', trip_id=trip.id))


# ─────────────────────────── packing ───────────────────────────

@bp.route('/<int:trip_id>/packing', methods=['GET', 'POST'])
@login_required
def packing(trip_id):
    trip, member = get_trip_for(trip_id)
    can_edit = ROLE_RANK[member.role] >= ROLE_RANK['editor']
    if request.method == 'POST':
        if not can_edit:
            abort(403)
        action = request.form.get('action')
        if action == 'add':
            label = request.form.get('label', '').strip()[:120]
            category = request.form.get('category', '').strip()[:40] or 'Essentials'
            if label:
                db.session.add(PackingItem(trip_id=trip.id, label=label, category=category))
                flash('Added to the list.', 'success')
            else:
                flash('Type what you want to pack.', 'danger')
        elif action == 'template':
            have = {p.label.lower() for p in PackingItem.query.filter_by(trip_id=trip.id)}
            added = 0
            for cat, labels in PACKING_TEMPLATES.items():
                for label in labels:
                    if label.lower() not in have:
                        db.session.add(PackingItem(trip_id=trip.id, label=label, category=cat))
                        added += 1
            flash(f'Added {added} suggestions. Edit or remove anything you do not need.', 'success')
        elif action in ('toggle', 'delete'):
            item = PackingItem.query.filter_by(id=request.form.get('item_id', type=int), trip_id=trip.id).first_or_404()
            if action == 'toggle':
                item.is_packed = not item.is_packed
            else:
                db.session.delete(item)
        db.session.commit()
        if wants_json():
            return jsonify(ok=True)
        return redirect(url_for('trips.packing', trip_id=trip.id))
    items = PackingItem.query.filter_by(trip_id=trip.id).order_by(PackingItem.category, PackingItem.id).all()
    groups = {}
    for it in items:
        groups.setdefault(it.category, []).append(it)
    packed = sum(1 for i in items if i.is_packed)
    return render_template('trips/packing.html', trip=trip, member=member, groups=groups, total=len(items), packed=packed,
                           can_edit=can_edit, tab='packing', categories=list(PACKING_TEMPLATES))


# ─────────────────────────── documents ───────────────────────────

@bp.route('/<int:trip_id>/documents', methods=['GET', 'POST'])
@login_required
def documents(trip_id):
    trip, member = get_trip_for(trip_id)
    if request.method == 'POST':
        label = request.form.get('label', '').strip()[:120]
        kind = request.form.get('kind') if request.form.get('kind') in DOC_KINDS else 'other'
        try:
            stored, ctype, size, original = save_upload(request.files.get('file'), 'VAULT_DIR', DOC_TYPES, MAX_DOC_BYTES)
        except UploadError as error:
            flash(str(error), 'danger')
        else:
            db.session.add(TripDocument(trip_id=trip.id, user_id=current_user.id, label=label or original, kind=kind,
                                        original_name=original, stored_name=stored, content_type=ctype, size_bytes=size))
            db.session.commit()
            flash('Document stored privately. Only you can see it.', 'success')
        return redirect(url_for('trips.documents', trip_id=trip.id))
    docs = TripDocument.query.filter_by(trip_id=trip.id, user_id=current_user.id).order_by(TripDocument.created_at.desc()).all()
    return render_template('trips/documents.html', trip=trip, member=member, docs=docs, kinds=DOC_KINDS, tab='documents',
                           max_mb=MAX_DOC_BYTES // 1048576, max_bytes=MAX_DOC_BYTES)


def _own_document(trip_id, doc_id):
    get_trip_for(trip_id)
    doc = TripDocument.query.filter_by(id=doc_id, trip_id=trip_id, user_id=current_user.id).first()
    if not doc:
        abort(404)
    return doc


@bp.route('/<int:trip_id>/documents/<int:doc_id>/file')
@login_required
def document_file(trip_id, doc_id):
    doc = _own_document(trip_id, doc_id)
    download = request.args.get('download') == '1'
    response = send_file(path_for('VAULT_DIR', doc.stored_name), mimetype=doc.content_type, as_attachment=download,
                         download_name=doc.original_name, max_age=0)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; plugin-types application/pdf"
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    return response


@bp.route('/<int:trip_id>/documents/<int:doc_id>/delete', methods=['POST'])
@login_required
def delete_document(trip_id, doc_id):
    doc = _own_document(trip_id, doc_id)
    delete_file('VAULT_DIR', doc.stored_name)
    db.session.delete(doc)
    db.session.commit()
    flash('Document deleted permanently.', 'success')
    return redirect(url_for('trips.documents', trip_id=trip_id))
