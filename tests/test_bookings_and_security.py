"""Booking status flow, payments, refunds, webhooks, documents, roles and CSRF."""
import hashlib
import hmac
import io
import json
from datetime import date, datetime, timedelta

import pytest

from travelsetu.extensions import db
from travelsetu.models import Booking, Package, PaymentEvent, Stay, TripDocument, User
from travelsetu.services import payments as pay

from .conftest import add_member, login, make_trip, make_user

PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF'


def book_stay(client, nights=2, days_ahead=30):
    stay = Stay.query.filter_by(cancellation_policy='free_48h').first()
    room = stay.rooms[0]
    check_in = date.today() + timedelta(days=days_ahead)
    resp = client.post(f'/stays/{stay.id}', data={'check_in': check_in.isoformat(), 'check_out': (check_in + timedelta(days=nights)).isoformat(),
                                                  'room_id': room.id, 'guests': 2})
    assert resp.status_code == 302, resp.get_data(as_text=True)[:500]
    return Booking.query.order_by(Booking.id.desc()).first(), room


def test_stay_booking_is_pending_with_exact_totals(client):
    login(client, make_user('asha'))
    booking, room = book_stay(client, nights=2)
    assert booking.status == 'Pending' and booking.payment_state == 'unpaid'
    assert booking.base_paise == room.price_paise * 2
    assert booking.tax_paise == round(room.price_paise * 2 * 0.12)
    assert booking.total_paise == booking.base_paise + booking.tax_paise
    assert booking.cancellation_policy == 'free_48h' and booking.is_sample


def test_payment_callback_requires_valid_signature(client, app):
    app.config.update(RAZORPAY_KEY_ID='rzp_test_abc', RAZORPAY_KEY_SECRET='secret_xyz')
    login(client, make_user('asha'))
    booking, _ = book_stay(client)
    booking.payment_order_id = 'order_1'
    db.session.commit()
    bad = client.post(f'/bookings/{booking.id}/payment-callback', json={'razorpay_order_id': 'order_1', 'razorpay_payment_id': 'pay_1', 'razorpay_signature': 'forged'})
    assert bad.status_code == 400
    db.session.refresh(booking)
    assert booking.status == 'Pending'
    sig = hmac.new(b'secret_xyz', b'order_1|pay_1', hashlib.sha256).hexdigest()
    good = client.post(f'/bookings/{booking.id}/payment-callback', json={'razorpay_order_id': 'order_1', 'razorpay_payment_id': 'pay_1', 'razorpay_signature': sig})
    assert good.status_code == 200
    db.session.refresh(booking)
    assert booking.status == 'Confirmed' and booking.payment_state == 'paid' and booking.paid_at


def test_cannot_pay_or_view_someone_elses_booking(client):
    login(client, make_user('asha'))
    booking, _ = book_stay(client)
    login(client, make_user('ravi'))
    assert client.get(f'/bookings/{booking.id}').status_code == 404
    assert client.post(f'/bookings/{booking.id}/cancel').status_code == 404
    assert client.post(f'/bookings/{booking.id}/payment-callback', json={}).status_code == 404


def test_pay_without_gateway_keeps_booking_pending(client):
    login(client, make_user('asha'))
    booking, _ = book_stay(client)
    client.post(f'/bookings/{booking.id}/pay')
    db.session.refresh(booking)
    assert booking.status == 'Pending' and booking.payment_order_id is None


def paid(booking):
    booking.status, booking.payment_state, booking.payment_id, booking.paid_at = 'Confirmed', 'paid', 'pay_1', datetime.utcnow()
    db.session.commit()


def test_refund_policy_amounts(client):
    login(client, make_user('asha'))
    booking, room = book_stay(client, nights=2, days_ahead=30)
    paid(booking)
    assert pay.refundable_paise(booking) == booking.total_paise
    late = datetime.combine(booking.travel_date, datetime.min.time())  # 12 hours before check-in
    first_night = room.price_paise + round(room.price_paise * 0.12)
    assert pay.refundable_paise(booking, now=late) == booking.total_paise - first_night
    booking.cancellation_policy = 'partial'
    assert pay.refundable_paise(booking) == booking.total_paise // 2
    booking.cancellation_policy = 'non_refundable'
    assert pay.refundable_paise(booking) == 0


def test_cancel_unpaid_vs_paid(client):
    login(client, make_user('asha'))
    unpaid, _ = book_stay(client)
    client.post(f'/bookings/{unpaid.id}/cancel')
    db.session.refresh(unpaid)
    assert unpaid.status == 'Cancelled' and unpaid.refund_paise in (0, None)
    paid_booking, _ = book_stay(client)
    paid(paid_booking)
    client.post(f'/bookings/{paid_booking.id}/cancel')
    db.session.refresh(paid_booking)
    assert paid_booking.status == 'Refund requested' and paid_booking.refund_paise == paid_booking.total_paise
    # cannot cancel twice
    client.post(f'/bookings/{paid_booking.id}/cancel')
    db.session.refresh(paid_booking)
    assert paid_booking.status == 'Refund requested'


def test_status_machine_refuses_skipping_states():
    b = Booking(status='Pending')
    with pytest.raises(pay.PaymentError):
        pay.set_status(b, 'Refunded')
    b.status = 'Refund requested'
    with pytest.raises(pay.PaymentError):
        pay.set_status(b, 'Refunded')


def test_refund_moves_to_processing_only_when_provider_accepts(client, app, monkeypatch):
    app.config.update(RAZORPAY_KEY_ID='rzp_test_abc', RAZORPAY_KEY_SECRET='secret_xyz')
    login(client, make_user('asha'))
    booking, _ = book_stay(client)
    paid(booking)
    client.post(f'/bookings/{booking.id}/cancel')
    admin = make_user('root', role='admin')
    login(client, admin)

    class Failing:
        class payment:
            @staticmethod
            def refund(*a, **k):
                raise RuntimeError('provider down')
    monkeypatch.setattr(pay, '_client', lambda: Failing)
    client.post('/admin/bookings', data={'booking_id': booking.id, 'action': 'refund'})
    db.session.refresh(booking)
    assert booking.status == 'Refund requested'

    class Accepting:
        class payment:
            @staticmethod
            def refund(payment_id, body):
                assert body['amount'] == booking.refund_paise
                return {'id': 'rfnd_1', 'status': 'pending'}
    monkeypatch.setattr(pay, '_client', lambda: Accepting)
    client.post('/admin/bookings', data={'booking_id': booking.id, 'action': 'refund'})
    db.session.refresh(booking)
    assert booking.status == 'Refund processing' and booking.refund_id == 'rfnd_1'

    # webhook: refund.processed completes it, exactly once
    body = json.dumps({'event': 'refund.processed', 'payload': {'refund': {'entity': {'id': 'rfnd_1', 'payment_id': 'pay_1'}}}}).encode()
    sig = hmac.new(b'whsec_test_0123456789', body, hashlib.sha256).hexdigest()
    headers = {'X-Razorpay-Signature': sig, 'X-Razorpay-Event-Id': 'evt_1', 'Content-Type': 'application/json'}
    assert client.post('/bookings/webhooks/razorpay', data=body, headers=headers).status_code == 200
    db.session.refresh(booking)
    assert booking.status == 'Refunded'
    resp = client.post('/bookings/webhooks/razorpay', data=body, headers=headers)
    assert resp.json.get('duplicate') is True
    assert PaymentEvent.query.filter_by(provider_event_id='evt_1').count() == 1


def test_webhook_rejects_bad_signature(client):
    resp = client.post('/bookings/webhooks/razorpay', data=b'{"event":"payment.captured"}', headers={'X-Razorpay-Signature': 'nope'})
    assert resp.status_code == 400


def test_documents_are_private_to_uploader(client, app):
    owner, friend = make_user('owner'), make_user('friend')
    trip = make_trip(owner)
    add_member(trip, friend, 'editor')
    login(client, owner)
    client.post(f'/trips/{trip.id}/documents', data={'label': 'Passport', 'kind': 'id', 'file': (io.BytesIO(PDF), 'passport.pdf')},
                content_type='multipart/form-data')
    doc = TripDocument.query.one()
    assert client.get(f'/trips/{trip.id}/documents/{doc.id}/file').status_code == 200
    login(client, friend)
    assert 'Passport' not in client.get(f'/trips/{trip.id}/documents').get_data(as_text=True)
    assert client.get(f'/trips/{trip.id}/documents/{doc.id}/file').status_code == 404
    assert client.post(f'/trips/{trip.id}/documents/{doc.id}/delete').status_code == 404
    assert TripDocument.query.count() == 1


def test_document_type_is_checked_by_content(client):
    owner = make_user('owner')
    trip = make_trip(owner)
    login(client, owner)
    client.post(f'/trips/{trip.id}/documents', data={'file': (io.BytesIO(b'MZ\x90\x00 not a pdf'), 'ticket.pdf')}, content_type='multipart/form-data')
    assert TripDocument.query.count() == 0


def test_roles_enforced_on_server(client):
    traveller = make_user('asha')
    vendor_a = make_user('va', role='vendor')
    vendor_b = make_user('vb', role='vendor')
    pkg = Package(vendor_id=vendor_b.id, title='Their package', summary='x', price_paise=100000, status='draft')
    db.session.add(pkg)
    db.session.commit()
    login(client, traveller)
    assert client.get('/admin/').status_code == 403
    assert client.post('/admin/destinations', data={'action': 'create', 'name': 'Hack'}).status_code == 403
    assert client.get('/operator/').status_code == 403
    login(client, vendor_a)
    assert client.get(f'/operator/packages/{pkg.id}/edit').status_code == 404
    assert client.post(f'/operator/packages/{pkg.id}/status', data={'action': 'submit'}).status_code == 404
    assert client.get(f'/packages/{pkg.id}').status_code == 404  # drafts are not public


def test_package_lifecycle(client):
    vendor = make_user('vend', role='vendor')
    admin = make_user('root', role='admin')
    login(client, vendor)
    client.post('/operator/packages/new', data={'title': 'Old Goa heritage walk', 'summary': 'Churches and lanes', 'duration_days': 1,
                                                'price': '1500', 'cancellation_policy': 'free_48h'})
    pkg = Package.query.one()
    assert pkg.status == 'draft' and pkg.price_paise == 150000
    client.post(f'/operator/packages/{pkg.id}/status', data={'action': 'pause'})  # not allowed from draft
    assert Package.query.one().status == 'draft'
    client.post(f'/operator/packages/{pkg.id}/status', data={'action': 'submit'})
    assert Package.query.one().status == 'submitted'
    login(client, admin)
    client.post('/admin/packages', data={'package_id': pkg.id, 'action': 'publish'})
    assert Package.query.one().status == 'published'
    assert client.get(f'/packages/{pkg.id}').status_code == 200


def test_csrf_blocks_forged_posts(app):
    app.config['WTF_CSRF_ENABLED'] = True
    client = app.test_client()
    user = make_user('asha')
    login(client, user)
    assert client.post('/trips/new', data={'destination_name': 'Goa'}).status_code == 400
    assert client.post('/logout').status_code == 400
    client.get('/trips/new')
    with client.session_transaction() as s:
        token = s['_csrf']
    start = (date.today() + timedelta(days=5)).isoformat()
    resp = client.post('/trips/new', data={'csrf_token': token, 'destination_name': 'Goa', 'start_date': start, 'end_date': start, 'travellers': 1})
    assert resp.status_code == 302


def test_suspended_user_is_signed_out(client):
    user = make_user('asha')
    login(client, user)
    user.is_active_account = False
    db.session.commit()
    assert client.get('/trips/').status_code == 302
