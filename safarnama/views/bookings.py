"""Bookings: list, detail, payment, cancellation and refunds, invoices, and the Razorpay webhook."""
import io
import json
from datetime import date

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Booking, Package, Trip, TripMember
from ..money import format_inr
from ..services import payments as pay
from ..services.mailer import send_mail
from ..services.notify import notify

bp = Blueprint('bookings', __name__, url_prefix='/bookings')


def own_booking(booking_id):
    booking = Booking.query.filter_by(id=booking_id, user_id=current_user.id).first()
    if not booking:
        abort(404)
    return booking


@bp.route('/')
@login_required
def index():
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    return render_template('bookings/index.html', bookings=bookings)


@bp.route('/<int:booking_id>')
@login_required
def detail(booking_id):
    booking = own_booking(booking_id)
    refundable = pay.refundable_paise(booking) if booking.status == 'Confirmed' else 0
    return render_template('bookings/detail.html', booking=booking, gateway=pay.gateway_mode(), refundable=refundable)


@bp.route('/<int:booking_id>/pay', methods=['POST'])
@login_required
def start_payment(booking_id):
    booking = own_booking(booking_id)
    if not booking.is_payable:
        flash('This booking cannot be paid for.', 'warning')
        return redirect(url_for('bookings.detail', booking_id=booking.id))
    try:
        order = pay.create_order(booking)
    except pay.PaymentError as error:
        flash(str(error), 'danger')
        return redirect(url_for('bookings.detail', booking_id=booking.id))
    pay.record_event(booking, 'order.created', order['id'])
    db.session.commit()
    return render_template('bookings/checkout.html', booking=booking, order=order,
                           key_id=current_app.config['RAZORPAY_KEY_ID'], mode=pay.gateway_mode())


@bp.route('/<int:booking_id>/payment-callback', methods=['POST'])
@login_required
def payment_callback(booking_id):
    """Razorpay Checkout's handler posts here. The signature is verified on the server before anything changes."""
    booking = own_booking(booking_id)
    data = request.get_json(silent=True) or request.form
    order_id, payment_id, signature = data.get('razorpay_order_id'), data.get('razorpay_payment_id'), data.get('razorpay_signature')
    if not all((order_id, payment_id, signature)) or order_id != booking.payment_order_id or not pay.signature_valid(order_id, payment_id, signature):
        pay.record_event(booking, 'payment.verification_failed', payment_id)
        db.session.commit()
        return jsonify(error='We could not verify this payment. If money was taken, it will be confirmed automatically or refunded by the provider.'), 400
    try:
        pay.mark_paid(booking, payment_id, signature)
    except pay.PaymentError as error:
        return jsonify(error=str(error)), 409
    pay.record_event(booking, 'payment.verified', payment_id)
    notify(booking.user_id, f'Booking #{booking.id} is confirmed.', url_for('bookings.detail', booking_id=booking.id))
    db.session.commit()
    send_mail(current_user.email, f'Booking #{booking.id} confirmed',
              f'Your booking for {booking.service_name} is confirmed.\nTotal paid: {format_inr(booking.total_paise)}\n'
              f'Details: {url_for("bookings.detail", booking_id=booking.id, _external=True)}')
    return jsonify(ok=True, redirect=url_for('bookings.detail', booking_id=booking.id))


@bp.route('/<int:booking_id>/cancel', methods=['POST'])
@login_required
def cancel(booking_id):
    booking = own_booking(booking_id)
    try:
        message = pay.request_cancellation(booking)
    except pay.PaymentError as error:
        flash(str(error), 'warning')
    else:
        pay.record_event(booking, 'booking.cancel_requested', booking.status)
        db.session.commit()
        flash(message, 'success')
    return redirect(url_for('bookings.detail', booking_id=booking.id))


@bp.route('/<int:booking_id>/invoice')
@login_required
def invoice(booking_id):
    booking = own_booking(booking_id)
    if booking.payment_state != 'paid':
        flash('An invoice is available once the booking is paid.', 'info')
        return redirect(url_for('bookings.detail', booking_id=booking.id))
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    pdf.setTitle(f"{current_app.config['APP_NAME']} invoice {booking.id}")
    pdf.setFont('Helvetica-Bold', 18)
    pdf.drawString(60, 790, current_app.config['APP_NAME'])
    pdf.setFont('Helvetica', 11)
    rs = lambda p: format_inr(p, show_paise=True).replace('₹', 'Rs ')
    lines = [f'Invoice for booking #{booking.id}', f'Customer: {current_user.display_name} ({current_user.email})',
             f'Item: {booking.service_name}', f'Date: {booking.travel_date:%d %b %Y}' + (f' to {booking.check_out:%d %b %Y}' if booking.check_out else ''),
             f'Guests: {booking.guests}', '', f'Subtotal: {rs(booking.base_paise)}', f'Taxes and fees: {rs(booking.tax_paise)}',
             f'Discount: {rs(booking.discount_paise or 0)}', f'Total paid: {rs(booking.total_paise)}', '',
             f'Payment reference: {booking.payment_id}', f'Paid on: {booking.paid_at:%d %b %Y %H:%M} UTC', f'Status: {booking.status}']
    if booking.is_sample and current_app.config['SHOW_SAMPLE_LABELS']:
        lines.append('Development sample booking. Not a real reservation.')
    y = 750
    for line in lines:
        pdf.drawString(60, y, line)
        y -= 22
    pdf.save()
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f'safarnama-invoice-{booking.id}.pdf', mimetype='application/pdf')


@bp.route('/packages/<int:package_id>/book', methods=['POST'])
@login_required
def book_package(package_id):
    package = Package.query.filter_by(id=package_id, status='published').first_or_404()
    people = request.form.get('people', type=int) or 0
    try:
        start = date.fromisoformat(request.form.get('start_date', ''))
    except ValueError:
        start = None
    if not start or start <= date.today():
        flash('Choose a start date after today.', 'danger')
    elif not 1 <= people <= (package.capacity or 20):
        flash(f'Choose between 1 and {package.capacity or 20} people.', 'danger')
    else:
        q = pay.quote_package(package, people)
        trip_id = request.form.get('trip_id', type=int)
        trip = None
        if trip_id:
            trip = (Trip.query.join(TripMember, TripMember.trip_id == Trip.id)
                    .filter(Trip.id == trip_id, TripMember.user_id == current_user.id, TripMember.status == 'accepted').first())
        booking = Booking(user_id=current_user.id, service_name=package.title, service_type='package', travel_date=start,
                          guests=people, units=people, package_id=package.id, trip_id=trip.id if trip else None,
                          base_paise=q['base'], tax_paise=q['tax'], total_paise=q['total'],
                          cancellation_policy=package.cancellation_policy, status='Pending', payment_state='unpaid')
        db.session.add(booking)
        db.session.flush()
        notify(package.vendor_id, f'New booking #{booking.id} for “{package.title}” (awaiting payment).', url_for('vendor.bookings'))
        db.session.commit()
        flash('Booking created and waiting for payment. It is not confirmed until payment succeeds.', 'info')
        return redirect(url_for('bookings.detail', booking_id=booking.id))
    return redirect(url_for('main.package_detail', id=package.id))


@bp.route('/webhooks/razorpay', methods=['POST'])
def razorpay_webhook():
    """Verified server-to-server events. Idempotent: each provider event is applied once."""
    body = request.get_data()
    if not pay.webhook_valid(body, request.headers.get('X-Razorpay-Signature', '')):
        return jsonify(error='invalid signature'), 400
    try:
        event = json.loads(body)
    except ValueError:
        return jsonify(error='invalid body'), 400
    event_id = request.headers.get('X-Razorpay-Event-Id') or f"{event.get('event')}:{event.get('created_at')}"
    kind = event.get('event', '')
    entity = (event.get('payload', {}).get('payment') or {}).get('entity') or {}
    refund = (event.get('payload', {}).get('refund') or {}).get('entity') or {}
    booking = None
    if kind in ('payment.captured', 'payment.failed', 'order.paid'):
        booking = Booking.query.filter_by(payment_order_id=entity.get('order_id')).first()
    elif kind.startswith('refund.'):
        booking = Booking.query.filter_by(refund_id=refund.get('id')).first() or \
            Booking.query.filter_by(payment_id=refund.get('payment_id')).first()
    if not pay.record_event(booking, kind, entity.get('id') or refund.get('id'), provider_event_id=event_id):
        return jsonify(ok=True, duplicate=True)
    if booking:
        try:
            if kind in ('payment.captured', 'order.paid') and booking.status == 'Pending':
                pay.mark_paid(booking, entity.get('id'))
                notify(booking.user_id, f'Booking #{booking.id} is confirmed.', url_for('bookings.detail', booking_id=booking.id))
            elif kind == 'payment.failed' and booking.status == 'Pending':
                booking.payment_state = 'failed'
            elif kind == 'refund.processed' and booking.status == 'Refund processing':
                pay.set_status(booking, pay.REFUNDED)
                notify(booking.user_id, f'Your refund for booking #{booking.id} has been processed.', url_for('bookings.detail', booking_id=booking.id))
        except pay.PaymentError:
            pass  # out-of-order event; the audit row is kept
    db.session.commit()
    return jsonify(ok=True)
