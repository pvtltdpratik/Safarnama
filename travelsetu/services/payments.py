"""Razorpay integration and the booking status machine.

Status only moves forward on evidence: a verified payment signature or webhook confirms a booking; a refund is
"processing" once Razorpay accepted it and "refunded" only when Razorpay reports it processed.
"""
import hashlib
import hmac
import logging
from datetime import datetime, timedelta

from flask import current_app

from ..extensions import db
from ..models import PaymentEvent
from ..money import apply_bp

log = logging.getLogger(__name__)

PENDING, CONFIRMED, CANCELLED = 'Pending', 'Confirmed', 'Cancelled'
REFUND_REQUESTED, REFUND_PROCESSING, REFUNDED = 'Refund requested', 'Refund processing', 'Refunded'

TRANSITIONS = {
    PENDING: {CONFIRMED, CANCELLED},
    CONFIRMED: {CANCELLED, REFUND_REQUESTED},
    REFUND_REQUESTED: {REFUND_PROCESSING, CONFIRMED},
    REFUND_PROCESSING: {REFUNDED},
    CANCELLED: set(),
    REFUNDED: set(),
}


class PaymentError(Exception):
    pass


def set_status(booking, new):
    allowed = TRANSITIONS.get(booking.status, set())
    if new not in allowed:
        raise PaymentError(f'A booking that is "{booking.status}" cannot become "{new}".')
    booking.status = new


def gateway_mode():
    """'test', 'live' or None (not configured)."""
    cfg = current_app.config
    key_id, secret = cfg.get('RAZORPAY_KEY_ID') or '', cfg.get('RAZORPAY_KEY_SECRET') or ''
    if not key_id or not secret or 'paste' in key_id.lower() or secret.lower().startswith('paste'):
        return None
    if key_id.startswith('rzp_test_'):
        return 'test'
    if key_id.startswith('rzp_live_') and cfg.get('RAZORPAY_ALLOW_LIVE'):
        return 'live'
    return None


def _client():
    import razorpay
    cfg = current_app.config
    return razorpay.Client(auth=(cfg['RAZORPAY_KEY_ID'], cfg['RAZORPAY_KEY_SECRET']))


def create_order(booking):
    if not gateway_mode():
        raise PaymentError('Online payment is not set up on this server.')
    if booking.total_paise < 100:
        raise PaymentError('This booking has no payable amount.')
    try:
        order = _client().order.create({
            'amount': booking.total_paise, 'currency': 'INR', 'receipt': f'ts_{booking.id}',
            'notes': {'booking_id': str(booking.id)},
        })
    except Exception as error:  # the SDK raises several unrelated error types
        log.error('Razorpay order failed for booking %s: %s', booking.id, error)
        raise PaymentError('The payment provider could not start this payment. Try again shortly.')
    booking.payment_order_id = order['id']
    booking.payment_state = 'order_created'
    return order


def signature_valid(order_id, payment_id, signature):
    secret = (current_app.config.get('RAZORPAY_KEY_SECRET') or '').encode()
    expected = hmac.new(secret, f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()
    return bool(signature) and hmac.compare_digest(expected, signature)


def webhook_valid(body, signature):
    secret = (current_app.config.get('RAZORPAY_WEBHOOK_SECRET') or '').encode()
    if not secret or not signature:
        return False
    expected = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def record_event(booking, event_type, detail=None, provider_event_id=None):
    if provider_event_id and PaymentEvent.query.filter_by(provider_event_id=provider_event_id).first():
        return False
    db.session.add(PaymentEvent(booking_id=booking.id if booking else None, event_type=event_type,
                                detail=(detail or '')[:300], provider_event_id=provider_event_id))
    return True


def mark_paid(booking, payment_id, signature=None):
    if booking.status == CONFIRMED and booking.payment_id == payment_id:
        return  # already applied (browser callback and webhook can both arrive)
    set_status(booking, CONFIRMED)
    booking.payment_id = payment_id
    booking.payment_signature = signature
    booking.payment_state = 'paid'
    booking.paid_at = datetime.utcnow()


# ── Cancellation policy ──

def start_datetime(booking):
    return datetime.combine(booking.travel_date, datetime.min.time()) + timedelta(hours=12)


def refundable_paise(booking, now=None):
    """How much of a paid booking is refundable now, under the policy shown at purchase."""
    if booking.payment_state != 'paid':
        return 0
    now = now or datetime.utcnow()
    hours_left = (start_datetime(booking) - now).total_seconds() / 3600
    total = booking.total_paise or 0
    policy = booking.cancellation_policy or 'non_refundable'
    if hours_left <= 0:
        return 0
    if policy == 'free_48h':
        if hours_left >= 48:
            return total
        if booking.kind_is_stay and booking.units:
            per_night = booking.base_paise // booking.units
            first_night = per_night + apply_bp(per_night, booking.room.tax_rate_bp if booking.room else 0)
            return max(0, total - first_night)
        return 0
    if policy == 'partial':
        return total // 2 if hours_left >= 7 * 24 else 0
    return 0


def request_cancellation(booking, now=None):
    """Returns a message describing what happened. Unpaid bookings are simply cancelled."""
    if booking.status == PENDING:
        set_status(booking, CANCELLED)
        booking.cancelled_at = datetime.utcnow()
        return 'Booking cancelled. No payment had been taken.'
    if booking.status != CONFIRMED:
        raise PaymentError(f'This booking is "{booking.status}" and cannot be cancelled.')
    amount = refundable_paise(booking, now)
    booking.cancelled_at = datetime.utcnow()
    if amount <= 0:
        set_status(booking, CANCELLED)
        return 'Booking cancelled. Under its cancellation policy no refund is due.'
    set_status(booking, REFUND_REQUESTED)
    booking.refund_paise = amount
    return 'Cancellation received. Your refund has been requested and will be processed by our team.'


def start_refund(booking):
    """Admin action: asks Razorpay to refund. Status becomes 'Refund processing' only if Razorpay accepts."""
    if booking.status != REFUND_REQUESTED:
        raise PaymentError('Only bookings with a refund request can be refunded.')
    if not gateway_mode() or not booking.payment_id:
        raise PaymentError('The payment provider is not configured, so the refund cannot be sent.')
    try:
        refund = _client().payment.refund(booking.payment_id, {'amount': booking.refund_paise,
                                                               'notes': {'booking_id': str(booking.id)}})
    except Exception as error:
        log.error('Razorpay refund failed for booking %s: %s', booking.id, error)
        raise PaymentError('The payment provider rejected the refund request. Nothing was refunded.')
    set_status(booking, REFUND_PROCESSING)
    booking.refund_id = refund.get('id')
    if refund.get('status') == 'processed':
        set_status(booking, REFUNDED)
    return refund


def sync_refund(booking):
    """Asks Razorpay for the refund's current state."""
    if booking.status != REFUND_PROCESSING or not booking.refund_id:
        return booking.status
    try:
        refund = _client().refund.fetch(booking.refund_id)
    except Exception as error:
        log.warning('Refund status check failed: %s', error)
        raise PaymentError('Could not reach the payment provider. Try again later.')
    if refund.get('status') == 'processed':
        set_status(booking, REFUNDED)
    return booking.status


# ── Quotes ──

def quote_stay(room, nights):
    base = room.price_paise * nights
    tax = apply_bp(base, room.tax_rate_bp)
    return {'base': base, 'tax': tax, 'discount': 0, 'total': base + tax, 'per_night': room.price_paise,
            'tax_rate': room.tax_rate_bp / 100}


def quote_package(package, people):
    base = package.price_paise * people
    tax = apply_bp(base, package.tax_rate_bp)
    return {'base': base, 'tax': tax, 'discount': 0, 'total': base + tax, 'tax_rate': package.tax_rate_bp / 100}
