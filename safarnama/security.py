"""CSRF protection, role checks and trip permissions. Every protected route goes through these helpers."""
import hmac
import secrets
from functools import wraps

from flask import abort, current_app, request, session
from flask_login import current_user, login_required

from .extensions import db
from .models import Trip, TripMember

CSRF_EXEMPT_ENDPOINTS = {'bookings.razorpay_webhook'}


def csrf_token():
    token = session.get('_csrf')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf'] = token
    return token


def verify_csrf():
    """Runs before every request. Unsafe methods need the session token in a form field or X-CSRF-Token header."""
    if request.method in ('GET', 'HEAD', 'OPTIONS') or not current_app.config.get('WTF_CSRF_ENABLED', True):
        return
    if request.endpoint in CSRF_EXEMPT_ENDPOINTS:
        return
    sent = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token', '')
    expected = session.get('_csrf', '')
    if not expected or not sent or not hmac.compare_digest(sent, expected):
        abort(400, description='Your session expired or the form was out of date. Reload the page and try again.')


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


admin_required = role_required('admin')
vendor_required = role_required('vendor')

ROLE_RANK = {'viewer': 1, 'editor': 2, 'owner': 3}


def trip_membership(trip, user):
    """The accepted membership of `user` on `trip`, or None."""
    if not user.is_authenticated:
        return None
    return TripMember.query.filter_by(trip_id=trip.id, user_id=user.id, status='accepted').first()


def get_trip_for(trip_id, minimum='viewer'):
    """Loads a trip the current user can access with at least `minimum` rights.

    A trip the user is not a member of answers 404, not 403, so trip ids cannot be probed.
    """
    trip = db.get_or_404(Trip, trip_id)
    member = trip_membership(trip, current_user)
    if member is None:
        abort(404)
    if ROLE_RANK[member.role] < ROLE_RANK[minimum]:
        abort(403)
    return trip, member
