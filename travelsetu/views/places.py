"""Place and attraction search with list and map views. The list works without any map provider."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Destination, ItineraryItem, Place, SavedPlace, Trip, TripMember
from ..security import get_trip_for

bp = Blueprint('places', __name__, url_prefix='/places')
CATEGORIES = {'heritage': 'Heritage', 'museum': 'Museums', 'nature': 'Nature', 'beach': 'Beaches', 'spiritual': 'Spiritual',
              'market': 'Markets', 'food': 'Food', 'activity': 'Activities'}


@bp.route('/')
def search():
    term = request.args.get('q', '').strip()[:100]
    dest_id = request.args.get('destination', type=int)
    category = request.args.get('category', '')
    q = Place.query.join(Destination)
    if term:
        like = f'%{term}%'
        q = q.filter(Place.name.ilike(like) | Place.description.ilike(like) | Place.area.ilike(like) | Destination.name.ilike(like))
    if dest_id:
        q = q.filter(Place.destination_id == dest_id)
    if category in CATEGORIES:
        q = q.filter(Place.category == category)
    results = q.order_by(Destination.name, Place.name).limit(100).all()
    saved = set()
    trips = []
    if current_user.is_authenticated:
        saved = {s.place_id for s in SavedPlace.query.filter_by(user_id=current_user.id)}
        trips = (Trip.query.join(TripMember, TripMember.trip_id == Trip.id)
                 .filter(TripMember.user_id == current_user.id, TripMember.status == 'accepted',
                         TripMember.role.in_(['owner', 'editor']))
                 .order_by(Trip.start_date).all())
    markers = [{'id': p.id, 'name': p.name, 'lat': p.latitude, 'lng': p.longitude, 'category': CATEGORIES.get(p.category, p.category),
                'destination': p.destination.name} for p in results if p.latitude is not None and p.longitude is not None]
    return render_template('places/search.html', results=results, term=term, dest_id=dest_id, category=category,
                           categories=CATEGORIES, destinations=Destination.query.order_by(Destination.name).all(),
                           saved=saved, trips=trips, markers=markers, mapbox_token=current_app.config.get('MAPBOX_TOKEN'))


@bp.route('/<int:place_id>/add-to-trip', methods=['POST'])
@login_required
def add_to_trip(place_id):
    place = db.get_or_404(Place, place_id)
    trip, _ = get_trip_for(request.form.get('trip_id', type=int) or 0, 'editor')
    day = (request.form.get('day', type=int) or 1) - 1
    day = max(0, min(day, trip.day_count - 1))
    if ItineraryItem.query.filter_by(trip_id=trip.id, day_index=day, place_id=place.id).first():
        flash(f'{place.name} is already on Day {day + 1} of “{trip.title}”.', 'info')
    else:
        pos = ItineraryItem.query.filter_by(trip_id=trip.id, day_index=day).count()
        db.session.add(ItineraryItem(trip_id=trip.id, day_index=day, position=pos, title=place.name, place_id=place.id,
                                     created_by=current_user.id))
        db.session.commit()
        flash(f'Added {place.name} to Day {day + 1} of “{trip.title}”.', 'success')
    nxt = request.form.get('next', '')
    return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else url_for('trips.detail', trip_id=trip.id))
