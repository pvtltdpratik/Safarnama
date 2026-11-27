"""Flights through the project's existing flight_service.py provider adapter (demo / AeroDataBox / Duffel).

Rail, bus and cab search have no provider yet; their old URLs redirect here and the page says so plainly.
"""
import importlib.util
import os
import re
from datetime import date, datetime

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import update

from ..extensions import db
from ..models import Booking, FlightInventory

bp = Blueprint('transport', __name__)
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location('travelsetu_flight_service', os.path.join(_ROOT, 'flight_service.py'))
flight_service = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(flight_service)
IATA = re.compile(r'^[A-Z]{3}$')


def _search(origin, destination, travel_date):
    result = flight_service.search_flights_live(origin, destination, travel_date)
    flights = result.get('flights') or []
    flight_date = date.fromisoformat(travel_date)
    for f in flights:
        inv = FlightInventory.query.filter_by(flight_number=f['flight_number'], date=flight_date).first()
        if inv is None and f.get('price') is not None:
            inv = FlightInventory(flight_number=f['flight_number'], date=flight_date, price=f['price'], total_seats=60)
            db.session.add(inv)
            db.session.flush()
        f['seats_left'] = max(inv.total_seats - inv.seats_booked, 0) if inv else None
        f['price_paise'] = int(round((inv.price if inv else 0) * 100)) if f.get('price') is not None else None
    db.session.commit()
    return flights, result


@bp.route('/flights')
def flights():
    origin = request.args.get('origin', '').strip().upper()
    destination = request.args.get('destination', '').strip().upper()
    travel_date = request.args.get('date', '').strip()
    results, error, meta = [], None, {}
    searched = bool(origin or destination or travel_date)
    if searched:
        if not IATA.match(origin) or not IATA.match(destination):
            error = 'Enter 3-letter airport codes, for example PNQ and DEL.'
        else:
            try:
                d = date.fromisoformat(travel_date)
                if d < date.today():
                    error = 'Choose a date from today onwards.'
            except ValueError:
                error = 'Choose a travel date.'
        if not error:
            try:
                results, meta = _search(origin, destination, travel_date)
                error = meta.get('error')
            except Exception:
                db.session.rollback()
                error = 'Flight search is unavailable right now. Please try again.'
    updated = meta.get('updated_at')
    return render_template('transport/flights.html', results=results, origin=origin, destination=destination,
                           travel_date=travel_date, error=error, searched=searched, provider=flight_service.PROVIDER,
                           updated=datetime.fromtimestamp(updated).strftime('%H:%M') if updated else None,
                           legacy_mode=request.args.get('from'))


@bp.route('/flights/book', methods=['POST'])
@login_required
def book_flight():
    number = request.form.get('flight_number', '').strip()[:30]
    origin = request.form.get('origin', '').strip().upper()
    destination = request.form.get('destination', '').strip().upper()
    back = url_for('transport.flights', origin=origin, destination=destination, date=request.form.get('date', ''))
    try:
        flight_date = date.fromisoformat(request.form.get('date', ''))
        passengers = int(request.form.get('passengers', '1'))
    except (TypeError, ValueError):
        flash('Enter a valid date and number of passengers.', 'danger')
        return redirect(back)
    inv = FlightInventory.query.filter_by(flight_number=number, date=flight_date).first()
    if not inv or not 1 <= passengers <= 9 or not IATA.match(origin) or not IATA.match(destination):
        flash('That flight or passenger count is not valid. Search again.', 'danger')
        return redirect(back)
    # The conditional update and the booking insert commit together, so seats cannot be oversold.
    res = db.session.execute(update(FlightInventory).where(FlightInventory.id == inv.id,
                             FlightInventory.total_seats - FlightInventory.seats_booked >= passengers)
                             .values(seats_booked=FlightInventory.seats_booked + passengers))
    if res.rowcount != 1:
        db.session.rollback()
        flash('Not enough seats remain on this flight.', 'warning')
        return redirect(back)
    base = int(round(inv.price * 100)) * passengers
    booking = Booking(user_id=current_user.id, service_name=f'Flight {number}: {origin} to {destination}', service_type='flight',
                      travel_date=flight_date, guests=passengers, units=passengers, base_paise=base, tax_paise=0, total_paise=base,
                      cancellation_policy='non_refundable', status='Pending', payment_state='unpaid',
                      is_sample=flight_service.PROVIDER == 'demo')
    db.session.add(booking)
    db.session.commit()
    flash('Seats held and booking created. It is not confirmed until payment succeeds.', 'info')
    return redirect(url_for('bookings.detail', booking_id=booking.id))


@bp.route('/api/flight-availability')
def flight_availability():
    """Kept from the original app (used by external callers)."""
    origin = request.args.get('origin', '').strip().upper()
    destination = request.args.get('destination', '').strip().upper()
    travel_date = request.args.get('date', '').strip()
    if not IATA.match(origin) or not IATA.match(destination):
        return jsonify(flights=[], error='Origin and destination must be 3-letter airport codes.'), 400
    try:
        if date.fromisoformat(travel_date) < date.today():
            return jsonify(flights=[], error='Date cannot be in the past.'), 400
    except ValueError:
        return jsonify(flights=[], error='Date must use YYYY-MM-DD format.'), 400
    result = flight_service.search_flights_live(origin, destination, travel_date)
    flights = result.get('flights') or []
    return jsonify(flights=[{k: f.get(k) for k in ('airline', 'flight_number', 'departure_time', 'arrival_time', 'status')} for f in flights[:6]],
                   count=len(flights), source=result.get('source') or flight_service.PROVIDER, error=result.get('error'))
