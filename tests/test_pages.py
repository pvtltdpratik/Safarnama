"""Every page renders for the right people, and nothing on it is broken."""
import re

from safarnama.extensions import db
from safarnama.models import Destination, ItineraryItem, Package, Stay

from .conftest import login, make_trip, make_user

EMOJI = re.compile('[\U0001F300-\U0001FAFF☀-➿]')


def assert_ok(resp, path):
    assert resp.status_code == 200, f'{path} -> {resp.status_code}'
    html = resp.get_data(as_text=True)
    assert not EMOJI.search(html), f'emoji found on {path}'
    return html


def test_public_pages_render(client):
    dest = Destination.query.first()
    stay = Stay.query.first()
    for path in ['/', '/destinations', f'/destination/{dest.id}', '/places/', f'/places/?destination={dest.id}&q=fort',
                 '/stays/', f'/stays/{stay.id}', f'/stays/{stay.id}?check_in=2099-01-01&check_out=2099-01-03&room_id={stay.rooms[0].id}&guests=2',
                 '/packages', '/policies', '/flights', '/flights?origin=PNQ&destination=DEL&date=2099-01-01',
                 '/login', '/register', '/operator/apply']:
        assert_ok(client.get(path), path)


def test_signed_in_pages_render(client, app):
    user = make_user('asha')
    trip = make_trip(user, destination_id=Destination.query.first().id)
    db.session.add(ItineraryItem(trip_id=trip.id, day_index=0, position=0, title='Fort walk', est_cost_paise=50000))
    db.session.commit()
    login(client, user)
    for path in ['/trips/', '/trips/new', f'/trips/{trip.id}', f'/trips/{trip.id}/edit', f'/trips/{trip.id}/group',
                 f'/trips/{trip.id}/expenses', f'/trips/{trip.id}/packing', f'/trips/{trip.id}/documents',
                 f'/trips/{trip.id}/items/{trip.items.first().id}/edit', '/bookings/', '/account/profile',
                 '/account/saved', '/account/notifications', '/plan-with-ai/']:
        assert_ok(client.get(path), path)


def test_admin_and_vendor_pages_render(client):
    admin = make_user('root', role='admin')
    vendor = make_user('opco', role='vendor', business_name='Opco Tours')
    db.session.add(Package(vendor_id=vendor.id, title='Goa in three days', summary='Beaches and churches', price_paise=900000, status='submitted'))
    db.session.commit()
    login(client, admin)
    for path in ['/admin/', '/admin/?range=7', '/admin/?from=2026-01-01&to=2026-12-31', '/admin/users', '/admin/packages',
                 '/admin/bookings', '/admin/destinations', '/admin/reviews']:
        assert_ok(client.get(path), path)
    login(client, vendor)
    for path in ['/operator/', '/operator/packages/new', '/operator/bookings', f'/operator/packages/{Package.query.first().id}/edit']:
        assert_ok(client.get(path), path)


def test_legacy_urls_redirect(client):
    for old, new in [('/services', '/stays/'), ('/my-bookings', '/bookings/'), ('/itinerary', '/trips/'), ('/search?q=goa', '/places/?q=goa'),
                     ('/villas', '/stays/?type=villa'), ('/trains', '/flights')]:
        resp = client.get(old)
        assert resp.status_code == 301 and resp.headers['Location'].endswith(new), old


def test_unknown_page_is_designed_404(client):
    resp = client.get('/no-such-page')
    assert resp.status_code == 404
    assert 'Page not found' in resp.get_data(as_text=True)


def test_app_name_and_sample_labels_are_configurable(app, client):
    from safarnama.models import Stay
    assert 'Safar<span>nama</span>' in client.get('/').get_data(as_text=True)
    stay = Stay.query.first()
    assert 'Sample data' in client.get(f'/stays/{stay.id}').get_data(as_text=True)
    app.config.update(APP_NAME='Musafir Trails', APP_NAME_ACCENT=None, SHOW_SAMPLE_LABELS=False)
    home = client.get('/').get_data(as_text=True)
    assert 'Musafir <span>Trails</span>' in home and '<title>Musafir Trails</title>' in home and 'Safarnama' not in home
    for path in ['/stays/', f'/stays/{stay.id}', '/places/', f'/destination/{stay.destination_id}', '/flights']:
        html = client.get(path).get_data(as_text=True)
        assert 'Sample data' not in html and 'sample listing' not in html.lower() and '(sample)' not in html, path
