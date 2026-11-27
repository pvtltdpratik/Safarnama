"""Itinerary creation, reorder/move persistence, date boundaries and duplicates."""
from datetime import date, timedelta

from travelsetu.extensions import db
from travelsetu.models import ItineraryItem, Trip

from .conftest import add_member, login, make_trip, make_user


def items_by_day(trip):
    out = {}
    for it in ItineraryItem.query.filter_by(trip_id=trip.id).order_by(ItineraryItem.day_index, ItineraryItem.position):
        out.setdefault(it.day_index, []).append(it.title)
    return out


def add(client, trip, day, title, **kw):
    return client.post(f'/trips/{trip.id}/items', data={'day_index': day, 'title': title, **kw})


def test_create_trip_validates_and_persists(client):
    user = make_user('asha')
    login(client, user)
    start = date.today() + timedelta(days=10)
    bad = client.post('/trips/new', data={'destination_name': 'Goa', 'start_date': start.isoformat(),
                                          'end_date': (start - timedelta(days=1)).isoformat(), 'travellers': 2})
    assert bad.status_code == 200 and 'end date must be on or after' in bad.get_data(as_text=True)
    ok = client.post('/trips/new', data={'destination_name': 'Goa', 'start_date': start.isoformat(),
                                         'end_date': (start + timedelta(days=3)).isoformat(), 'travellers': 4, 'budget': '25,000'})
    assert ok.status_code == 302
    trip = Trip.query.one()
    assert trip.day_count == 4 and trip.budget_paise == 2_500_000 and trip.title == 'Goa trip'


def test_add_reorder_and_move_between_days(client):
    user = make_user('asha')
    trip = make_trip(user, days=3)
    login(client, user)
    for t in ('A', 'B', 'C'):
        assert add(client, trip, 0, t).status_code == 302
    assert items_by_day(trip) == {0: ['A', 'B', 'C']}
    c = ItineraryItem.query.filter_by(title='C').one()
    resp = client.post(f'/trips/{trip.id}/items/{c.id}/reorder', json={'day_index': 0, 'position': 0})
    assert resp.status_code == 200 and resp.json['ok']
    assert items_by_day(trip) == {0: ['C', 'A', 'B']}
    a = ItineraryItem.query.filter_by(title='A').one()
    client.post(f'/trips/{trip.id}/items/{a.id}/reorder', json={'day_index': 2, 'position': 0})
    assert items_by_day(trip) == {0: ['C', 'B'], 2: ['A']}
    # positions stay contiguous after moves
    assert [i.position for i in ItineraryItem.query.filter_by(trip_id=trip.id, day_index=0).order_by(ItineraryItem.position)] == [0, 1]
    # no-JS fallback buttons
    b = ItineraryItem.query.filter_by(title='B').one()
    client.post(f'/trips/{trip.id}/items/{b.id}/move', data={'direction': 'up'})
    assert items_by_day(trip)[0] == ['B', 'C']
    client.post(f'/trips/{trip.id}/items/{b.id}/move', data={'direction': 'next-day'})
    assert items_by_day(trip) == {0: ['C'], 1: ['B'], 2: ['A']}


def test_reorder_rejects_days_outside_trip(client):
    user = make_user('asha')
    trip = make_trip(user, days=2)
    login(client, user)
    add(client, trip, 0, 'A')
    a = ItineraryItem.query.one()
    resp = client.post(f'/trips/{trip.id}/items/{a.id}/reorder', json={'day_index': 5, 'position': 0})
    assert resp.status_code == 400
    assert ItineraryItem.query.one().day_index == 0
    assert add(client, trip, 9, 'Nope').status_code == 302 and ItineraryItem.query.count() == 1


def test_duplicate_on_same_day_is_refused(client):
    user = make_user('asha')
    trip = make_trip(user)
    login(client, user)
    add(client, trip, 0, 'Fort Aguada')
    add(client, trip, 0, 'fort aguada')
    assert ItineraryItem.query.count() == 1
    add(client, trip, 1, 'Fort Aguada')  # another day is fine
    assert ItineraryItem.query.count() == 2


def test_shortening_trip_moves_items_to_last_day(client):
    user = make_user('asha')
    trip = make_trip(user, days=4)
    login(client, user)
    add(client, trip, 3, 'Late item')
    add(client, trip, 1, 'Early item')
    resp = client.post(f'/trips/{trip.id}/edit', data={'title': trip.title, 'destination_name': 'Goa', 'travellers': 2,
                                                       'start_date': trip.start_date.isoformat(),
                                                       'end_date': (trip.start_date + timedelta(days=1)).isoformat()})
    assert resp.status_code == 302
    db.session.refresh(trip)
    assert trip.day_count == 2 and items_by_day(trip) == {1: ['Early item', 'Late item']}


def test_viewer_cannot_edit_itinerary(client):
    owner, viewer = make_user('owner'), make_user('viewer')
    trip = make_trip(owner)
    add_member(trip, viewer, 'viewer')
    login(client, owner)
    add(client, trip, 0, 'A')
    item = ItineraryItem.query.one()
    login(client, viewer)
    assert client.get(f'/trips/{trip.id}').status_code == 200
    assert add(client, trip, 0, 'B').status_code == 403
    assert client.post(f'/trips/{trip.id}/items/{item.id}/reorder', json={'day_index': 1, 'position': 0}).status_code == 403
    assert client.post(f'/trips/{trip.id}/items/{item.id}/delete').status_code == 403
    assert ItineraryItem.query.count() == 1


def test_non_member_gets_404(client):
    owner, stranger = make_user('owner'), make_user('stranger')
    trip = make_trip(owner)
    login(client, stranger)
    for path in ['', '/group', '/expenses', '/packing', '/documents', '/edit']:
        assert client.get(f'/trips/{trip.id}{path}').status_code == 404


def test_item_from_another_trip_cannot_be_moved(client):
    a, b = make_user('a'), make_user('b')
    trip_a, trip_b = make_trip(a), make_trip(b)
    login(client, b)
    add(client, trip_b, 0, 'Mine')
    mine = ItineraryItem.query.one()
    login(client, a)
    assert client.post(f'/trips/{trip_a.id}/items/{mine.id}/reorder', json={'day_index': 0, 'position': 0}).status_code == 404
