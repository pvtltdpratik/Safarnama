import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from travelsetu import create_app  # noqa: E402
from travelsetu.extensions import db  # noqa: E402
from travelsetu.models import Trip, TripMember, User  # noqa: E402
from travelsetu.schema import upgrade  # noqa: E402
from travelsetu.seed import load_sample_data  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    app = create_app({
        'TESTING': True, 'WTF_CSRF_ENABLED': False, 'SECRET_KEY': 'test-secret-key-0123456789abcdef0123456789',
        'SQLALCHEMY_DATABASE_URI': f'sqlite:///{tmp_path / "test.db"}', 'WEATHER_ENABLED': False,
        'MAIL_USERNAME': None, 'MAIL_PASSWORD': '', 'ANTHROPIC_API_KEY': None, 'MAPBOX_TOKEN': None,
        'RAZORPAY_KEY_ID': None, 'RAZORPAY_KEY_SECRET': None, 'RAZORPAY_WEBHOOK_SECRET': 'whsec_test_0123456789',
        'VAULT_DIR': str(tmp_path / 'vault'), 'UPLOAD_DIR': str(tmp_path / 'uploads'), 'SHOW_DEV_OTP': True,
    })
    with app.app_context():
        upgrade()
        load_sample_data()
        yield app
        db.session.remove()


@pytest.fixture()
def client(app):
    return app.test_client()


def make_user(username, role='traveller', **kw):
    user = User(username=username, email=f'{username}@example.com', full_name=username.title(), role=role, is_verified=True, **kw)
    user.set_password('password123')
    db.session.add(user)
    db.session.commit()
    return user


def login(client, user):
    from flask import g
    g.pop('_login_user', None)  # Flask-Login caches the user on g, which the shared test app context keeps alive
    with client.session_transaction() as s:
        s['_user_id'] = str(user.id)
        s['_fresh'] = True


def make_trip(owner, days=3, **kw):
    start = date.today() + timedelta(days=20)
    trip = Trip(owner_id=owner.id, title=kw.pop('title', 'Test trip'), destination_name='Goa', start_date=start,
                end_date=start + timedelta(days=days - 1), travellers=2, **kw)
    db.session.add(trip)
    db.session.flush()
    db.session.add(TripMember(trip_id=trip.id, user_id=owner.id, email=owner.email, role='owner', status='accepted'))
    db.session.commit()
    return trip


def add_member(trip, user, role='viewer'):
    db.session.add(TripMember(trip_id=trip.id, user_id=user.id, email=user.email, role=role, status='accepted'))
    db.session.commit()
