"""Sign-up with a one-time code, AI draft handling, schema upgrades."""
import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from safarnama.extensions import db
from safarnama.models import ItineraryDraft, ItineraryItem, Trip, User
from safarnama.services import ai as ai_service

from .conftest import login, make_user


def test_register_verify_and_lockout(client):
    resp = client.post('/register', data={'username': 'asha', 'email': 'Asha@Example.com', 'password': 'longenough', 'full_name': 'Asha'})
    assert resp.status_code == 302
    user = User.query.one()
    assert user.email == 'asha@example.com' and not user.is_verified and len(user.otp) == 6
    for _ in range(5):
        client.post('/verify/asha@example.com', data={'otp': '000000' if user.otp != '000000' else '111111'})
    blocked = client.post('/verify/asha@example.com', data={'otp': user.otp})
    assert 'Too many attempts' in blocked.get_data(as_text=True)
    client.post('/verify/asha@example.com/resend')
    db.session.refresh(user)
    ok = client.post('/verify/asha@example.com', data={'otp': user.otp})
    assert ok.status_code == 302
    db.session.refresh(user)
    assert user.is_verified and user.otp is None


def test_expired_code_is_refused(client):
    client.post('/register', data={'username': 'ravi', 'email': 'ravi@example.com', 'password': 'longenough'})
    user = User.query.one()
    user.otp_expires_at = datetime.utcnow() - timedelta(seconds=1)
    db.session.commit()
    resp = client.post('/verify/ravi@example.com', data={'otp': user.otp})
    assert 'expired' in resp.get_data(as_text=True)


def test_register_validation(client):
    resp = client.post('/register', data={'username': 'a', 'email': 'nope', 'password': 'short'})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200 and 'Use at least 8 characters' in html and User.query.count() == 0


def test_login_open_redirect_is_ignored(client):
    make_user('asha')
    client.post('/login?next=https://evil.example/', data={'username': 'asha', 'password': 'password123'})
    user = User.query.one()
    resp = client.post('/verify/asha@example.com', data={'otp': user.otp})
    assert resp.headers['Location'].startswith('/') and 'evil' not in resp.headers['Location']


def test_parse_request_text():
    p = ai_service.parse_request_text('4 days in Goa, ₹25,000, family of 4')
    assert p == {'days': 4, 'budget_inr': 25000, 'travellers': 4, 'traveller_type': 'family', 'destination': 'Goa'}
    assert ai_service.parse_request_text('weekend in Jaipur for a couple, 15k')['budget_inr'] == 15000


def test_validate_draft_cleans_model_output():
    out = ai_service.validate_draft({'title': 'T', 'summary': '', 'assumptions': ['x'], 'days': [
        {'theme': 'Arrive', 'items': [{'title': ' Walk ', 'time': '9:5', 'notes': 'n', 'estimated_cost_inr': -5, 'place_name': ''},
                                      {'title': '', 'time': '', 'notes': '', 'estimated_cost_inr': 1, 'place_name': ''}]}]}, 2)
    assert len(out['days']) == 2 and out['days'][0]['items'] == [
        {'title': 'Walk', 'time': '09:05', 'notes': 'n', 'estimated_cost_inr': 0, 'place_name': ''}]
    with pytest.raises(ai_service.AIUnavailable):
        ai_service.validate_draft({'days': [{'theme': '', 'items': []}]}, 1)
    with pytest.raises(ai_service.AIUnavailable):
        ai_service.validate_draft('not json', 1)


def test_ai_unconfigured_shows_unavailable_state(client):
    login(client, make_user('asha'))
    html = client.get('/plan-with-ai/').get_data(as_text=True)
    assert 'not set up on this server' in html
    resp = client.post('/plan-with-ai/', data={'step': 'generate', 'destination': 'Goa', 'days': 2, 'travellers': 2, 'budget': 10000})
    assert 'not set up on this server' in resp.get_data(as_text=True)
    assert ItineraryDraft.query.count() == 0


def test_ai_draft_edit_and_accept(client, app, monkeypatch):
    app.config['GEMINI_API_KEY'] = 'test-key'
    user = make_user('asha')
    login(client, user)
    result = {'title': 'Goa with family', 'summary': 's', 'assumptions': ['Rented scooter'], 'days': [
        {'theme': 'North', 'items': [{'title': 'Fort Aguada', 'time': '09:00', 'notes': 'Go early', 'estimated_cost_inr': 200, 'place_name': 'Fort Aguada'},
                                     {'title': 'Lunch', 'time': '', 'notes': '', 'estimated_cost_inr': 1600, 'place_name': ''}]},
        {'theme': 'South', 'items': [{'title': 'Palolem Beach', 'time': '', 'notes': '', 'estimated_cost_inr': 0, 'place_name': 'Palolem Beach'}]}]}
    monkeypatch.setattr(ai_service, 'generate_draft', lambda req, places: (ai_service.validate_draft(result, req['days']), 'gemini-flash-latest'))
    resp = client.post('/plan-with-ai/', data={'step': 'generate', 'destination': 'Goa', 'days': 2, 'travellers': 4, 'budget': 25000})
    draft = ItineraryDraft.query.one()
    assert resp.status_code == 302 and draft.status == 'draft'
    # traveller moves lunch to day 2, removes the beach and renames the fort item, then accepts
    form = {'theme-0': 'North', 'theme-1': 'South',
            'title-0-0': 'Fort Aguada at sunrise', 'time-0-0': '07:00', 'notes-0-0': '', 'cost-0-0': '200', 'day-0-0': '0', 'order-0-0': '0', 'place-0-0': 'Fort Aguada',
            'title-0-1': 'Lunch', 'time-0-1': '', 'notes-0-1': '', 'cost-0-1': '1600', 'day-0-1': '1', 'order-0-1': '1', 'place-0-1': '',
            'title-1-0': 'Palolem Beach', 'remove-1-0': '1', 'day-1-0': '1', 'order-1-0': '0', 'cost-1-0': '0', 'place-1-0': 'Palolem Beach',
            'action': 'accept'}
    resp = client.post(f'/plan-with-ai/drafts/{draft.id}', data=form)
    trip = Trip.query.one()
    assert resp.status_code == 302 and trip.source == 'ai' and trip.day_count == 2 and trip.budget_paise == 2_500_000
    items = ItineraryItem.query.order_by(ItineraryItem.day_index, ItineraryItem.position).all()
    assert [(i.day_index, i.title) for i in items] == [(0, 'Fort Aguada at sunrise'), (1, 'Lunch')]
    assert items[0].place_id is not None and all(i.is_ai_suggestion and i.cost_status == 'estimate' for i in items)
    assert items[1].est_cost_paise == 160000


def test_ai_drafts_are_private(client):
    owner, other = make_user('owner'), make_user('other')
    d = ItineraryDraft(user_id=owner.id, request_json=json.dumps({'destination': 'Goa', 'days': 1, 'travellers': 1, 'budget_inr': 1000}),
                       result_json=json.dumps({'title': '', 'summary': '', 'assumptions': [], 'days': [{'theme': '', 'items': [{'title': 'x', 'time': '', 'notes': '', 'estimated_cost_inr': 0, 'place_name': ''}]}]}))
    db.session.add(d)
    db.session.commit()
    login(client, other)
    assert client.get(f'/plan-with-ai/drafts/{d.id}').status_code == 404


def test_upgrade_from_original_schema(tmp_path):
    path = tmp_path / 'old.db'
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR(80) UNIQUE NOT NULL, email VARCHAR(120) UNIQUE NOT NULL, password_hash VARCHAR(256) NOT NULL, full_name VARCHAR(100), role VARCHAR(20), is_verified BOOLEAN NOT NULL DEFAULT 0, otp VARCHAR(6), created_at DATETIME);
    CREATE TABLE services (id INTEGER PRIMARY KEY, service_type VARCHAR(30) NOT NULL, name VARCHAR(150) NOT NULL, location VARCHAR(150), details VARCHAR(250), price FLOAT);
    CREATE TABLE bookings (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, service_id INTEGER NOT NULL, service_name VARCHAR(150) NOT NULL, service_type VARCHAR(30) NOT NULL, travel_date DATE NOT NULL, guests INTEGER, status VARCHAR(30), payment_order_id VARCHAR(100), payment_id VARCHAR(100), payment_signature VARCHAR(200), paid_at DATETIME, outbound_flight VARCHAR(200), return_flight VARCHAR(200), created_at DATETIME);
    CREATE INDEX ix_bookings_user_id ON bookings(user_id);
    INSERT INTO users VALUES (1,'asha','asha@example.com','x','Asha','user',1,NULL,'2026-10-01');
    INSERT INTO services VALUES (1,'hotel','Lakeview','Udaipur','',2500);
    INSERT INTO bookings (id,user_id,service_id,service_name,service_type,travel_date,guests,status,paid_at) VALUES (1,1,1,'Lakeview','hotel','2026-12-01',2,'Requested',NULL),(2,1,1,'Lakeview','hotel','2026-12-02',2,'Confirmed','2026-10-02');
    """)
    c.commit()
    c.close()
    from safarnama import create_app
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{path}', 'SECRET_KEY': 'x' * 40})
    from safarnama.schema import upgrade
    with app.app_context():
        upgrade()
        upgrade()  # idempotent
        rows = db.session.execute(db.text('SELECT id, status, payment_state, service_id FROM bookings ORDER BY id')).fetchall()
        assert [tuple(r) for r in rows] == [(1, 'Pending', 'unpaid', 1), (2, 'Confirmed', 'paid', 1)]
        assert db.session.execute(db.text('SELECT role FROM users')).scalar() == 'traveller'
        tables = {r[0] for r in db.session.execute(db.text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert 'bookings_old' not in tables and 'trips' in tables


def test_blank_env_values_fall_back_to_defaults(monkeypatch):
    """.env.example ships blank values (DATABASE_URL=); blank must mean 'use the default', not an empty setting."""
    import importlib
    import safarnama.config as config
    for name in ('DATABASE_URL', 'APP_ENV', 'MAIL_SERVER', 'AI_MODEL'):
        monkeypatch.setenv(name, '')
    reloaded = importlib.reload(config)
    try:
        assert reloaded.Config.SQLALCHEMY_DATABASE_URI.startswith('sqlite:///')
        assert reloaded.Config.ENV_NAME == 'development'
        assert reloaded.Config.MAIL_SERVER and reloaded.Config.AI_MODEL
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_old_database_file_is_adopted(tmp_path):
    """An existing instance/travelsetu.db is renamed to safarnama.db rather than replaced by an empty database."""
    from pathlib import Path
    from safarnama import _adopt_legacy_database

    class FakeApp:
        instance_path = str(tmp_path)
        config = {'SQLALCHEMY_DATABASE_URI': 'sqlite:///safarnama.db'}
    Path(tmp_path, 'travelsetu.db').write_bytes(b'old data')
    _adopt_legacy_database(FakeApp)
    assert Path(tmp_path, 'safarnama.db').read_bytes() == b'old data' and not Path(tmp_path, 'travelsetu.db').exists()
    # never overwrites an existing safarnama.db
    Path(tmp_path, 'travelsetu.db').write_bytes(b'stale')
    _adopt_legacy_database(FakeApp)
    assert Path(tmp_path, 'safarnama.db').read_bytes() == b'old data'
