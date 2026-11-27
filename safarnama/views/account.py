"""Profile, saved destinations and places, notifications."""
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Destination, Favorite, Notification, Place, SavedPlace, Trip, TripMember

bp = Blueprint('account', __name__, url_prefix='/account')
PHONE_RE = re.compile(r'^\+?[0-9 ()-]{7,20}$')
INTERESTS = ['Heritage', 'Nature', 'Beaches', 'Food', 'Markets', 'Museums', 'Spiritual', 'Adventure', 'Photography']


@bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    errors = {}
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        phone = request.form.get('phone', '').strip()
        if not full_name:
            errors['full_name'] = 'Enter the name you travel under.'
        if phone and not PHONE_RE.match(phone):
            errors['phone'] = 'Enter a phone number with digits only, optionally starting with +.'
        if not errors:
            current_user.full_name = full_name[:100]
            current_user.phone = phone or None
            current_user.home_city = request.form.get('home_city', '').strip()[:100] or None
            style = request.form.get('travel_style')
            current_user.travel_style = style if style in ('relaxed', 'balanced', 'packed') else None
            chosen = [i for i in request.form.getlist('interests') if i in INTERESTS]
            current_user.interests = ','.join(chosen) or None
            db.session.commit()
            flash('Profile saved.', 'success')
            return redirect(url_for('account.profile'))
    trip_count = TripMember.query.filter_by(user_id=current_user.id, status='accepted').count()
    return render_template('account/profile.html', errors=errors, interests=INTERESTS, trip_count=trip_count,
                           chosen=(current_user.interests or '').split(','))


@bp.route('/saved')
@login_required
def saved():
    favs = (db.session.query(Favorite, Destination).join(Destination, Destination.id == Favorite.destination_id)
            .filter(Favorite.user_id == current_user.id).order_by(Favorite.created_at.desc()).all())
    places = SavedPlace.query.filter_by(user_id=current_user.id).order_by(SavedPlace.created_at.desc()).all()
    trips = (Trip.query.join(TripMember, TripMember.trip_id == Trip.id)
             .filter(TripMember.user_id == current_user.id, TripMember.status == 'accepted')
             .order_by(Trip.start_date).all())
    return render_template('account/saved.html', favorites=favs, saved_places=places, trips=trips)


@bp.route('/places/<int:place_id>/save', methods=['POST'])
@login_required
def toggle_place(place_id):
    db.get_or_404(Place, place_id)
    row = SavedPlace.query.filter_by(user_id=current_user.id, place_id=place_id).first()
    if row:
        db.session.delete(row)
        msg = 'Removed from saved places.'
    else:
        db.session.add(SavedPlace(user_id=current_user.id, place_id=place_id))
        msg = 'Place saved.'
    db.session.commit()
    if request.accept_mimetypes.best == 'application/json':
        return {'saved': row is None}
    flash(msg, 'success')
    nxt = request.form.get('next', '')
    return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else url_for('account.saved'))


@bp.route('/notifications')
@login_required
def notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(100).all()
    return render_template('account/notifications.html', notifications=items)


@bp.route('/notifications/read', methods=['POST'])
@login_required
def mark_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    flash('All notifications marked as read.', 'success')
    return redirect(url_for('account.notifications'))
