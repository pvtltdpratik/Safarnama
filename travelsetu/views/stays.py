"""Stay listings with filters, and booking a room. Inventory comes from the stays table (development sample data
or operator listings); nothing here claims live availability from a hotel provider."""
from datetime import date, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Booking, Destination, RoomOption, Stay, Trip, TripMember
from ..money import to_paise
from ..services.payments import quote_stay
from .main import review_summary

bp = Blueprint('stays', __name__, url_prefix='/stays')
TYPES = {'hotel': 'Hotel', 'resort': 'Resort', 'villa': 'Villa', 'homestay': 'Homestay'}
MAX_NIGHTS = 30


@bp.route('/')
def index():
    dest_id = request.args.get('destination', type=int)
    ptype = request.args.get('type', '')
    policy = request.args.get('policy', '')
    facility = request.args.get('facility', '').strip()
    max_price = to_paise(request.args.get('max_price', ''))
    guests = request.args.get('guests', type=int) or 1
    q = Stay.query.filter_by(is_active=True)
    if dest_id:
        q = q.filter_by(destination_id=dest_id)
    if ptype in TYPES:
        q = q.filter_by(property_type=ptype)
    if policy in ('free_48h', 'partial', 'non_refundable'):
        q = q.filter_by(cancellation_policy=policy)
    if facility:
        q = q.filter(Stay.facilities.ilike(f'%{facility}%'))
    stays = []
    for s in q.order_by(Stay.name).all():
        rooms = [r for r in s.rooms if r.capacity >= guests or guests > 6]
        if max_price:
            rooms = [r for r in rooms if r.price_paise <= max_price]
        if rooms:
            stays.append((s, rooms[0], review_summary(stay_id=s.id)))
    facilities = sorted({f for s in Stay.query.filter_by(is_active=True) for f in s.facility_list})
    return render_template('stays/index.html', stays=stays, types=TYPES, facilities=facilities,
                           destinations=Destination.query.order_by(Destination.name).all(),
                           f={'destination': dest_id, 'type': ptype, 'policy': policy, 'facility': facility,
                              'max_price': request.args.get('max_price', ''), 'guests': guests})


@bp.route('/<int:stay_id>', methods=['GET', 'POST'])
def detail(stay_id):
    stay = Stay.query.filter_by(id=stay_id, is_active=True).first_or_404()
    errors, quote, form = {}, None, request.values
    check_in = check_out = None
    try:
        check_in = date.fromisoformat(form.get('check_in', ''))
        check_out = date.fromisoformat(form.get('check_out', ''))
    except ValueError:
        pass
    room = db.session.get(RoomOption, form.get('room_id', type=int) or 0)
    if room and room.stay_id != stay.id:
        room = None
    guests = form.get('guests', type=int) or 2
    if check_in and check_out:
        nights = (check_out - check_in).days
        if check_in < date.today():
            errors['check_in'] = 'Check-in cannot be in the past.'
        elif nights < 1:
            errors['check_out'] = 'Check-out must be after check-in.'
        elif nights > MAX_NIGHTS:
            errors['check_out'] = f'Book up to {MAX_NIGHTS} nights at a time.'
        if room and guests > room.capacity:
            errors['guests'] = f'{room.name} sleeps up to {room.capacity}.'
        if room and not errors:
            quote = quote_stay(room, nights) | {'nights': nights}

    if request.method == 'POST':
        if not current_user.is_authenticated:
            flash('Sign in to book.', 'info')
            return redirect(url_for('auth.login', next=url_for('stays.detail', stay_id=stay.id)))
        if not room:
            errors['room_id'] = 'Choose a room.'
        if not (check_in and check_out):
            errors['check_in'] = 'Choose your dates.'
        if not errors and quote:
            trip_id = form.get('trip_id', type=int)
            trip = None
            if trip_id:
                trip = (Trip.query.join(TripMember, TripMember.trip_id == Trip.id)
                        .filter(Trip.id == trip_id, TripMember.user_id == current_user.id, TripMember.status == 'accepted').first())
            booking = Booking(
                user_id=current_user.id, service_name=f'{stay.name} · {room.name}', service_type='stay',
                travel_date=check_in, check_out=check_out, guests=guests, units=quote['nights'],
                stay_id=stay.id, room_id=room.id, trip_id=trip.id if trip else None,
                base_paise=quote['base'], tax_paise=quote['tax'], discount_paise=0, total_paise=quote['total'],
                cancellation_policy=stay.cancellation_policy, status='Pending', payment_state='unpaid', is_sample=stay.is_sample)
            db.session.add(booking)
            db.session.commit()
            flash('Booking created and waiting for payment. It is not confirmed until payment succeeds.', 'info')
            return redirect(url_for('bookings.detail', booking_id=booking.id))

    trips = []
    if current_user.is_authenticated:
        trips = (Trip.query.join(TripMember, TripMember.trip_id == Trip.id)
                 .filter(TripMember.user_id == current_user.id, TripMember.status == 'accepted', Trip.end_date >= date.today())
                 .order_by(Trip.start_date).all())
    from ..models import Review
    reviews = Review.query.filter_by(stay_id=stay.id, is_hidden=False).order_by(Review.created_at.desc()).all()
    count, avg = review_summary(stay_id=stay.id)
    default_in = date.today() + timedelta(days=30)
    return render_template('stays/detail.html', stay=stay, errors=errors, quote=quote, room=room, guests=guests,
                           check_in=check_in or default_in, check_out=check_out or default_in + timedelta(days=2),
                           trips=trips, reviews=reviews, review_count=count, review_avg=avg, types=TYPES)
