"""Invitations, voting, shared expenses and balances."""
from datetime import date

from travelsetu.extensions import db
from travelsetu.models import Expense, ItineraryItem, Proposal, Settlement, TripMember, Vote
from travelsetu.money import format_inr, split_evenly, to_paise
from travelsetu.services.expenses import balances, suggested_transfers

from .conftest import add_member, login, make_trip, make_user


def test_split_evenly_is_exact():
    for amount, n in [(100, 3), (1, 4), (999_999, 7), (250_000, 4)]:
        shares = split_evenly(amount, n)
        assert sum(shares) == amount and max(shares) - min(shares) <= 1


def test_money_parsing_and_formatting():
    assert to_paise('2,499.50') == 249950
    assert to_paise('₹ 10') == 1000
    assert to_paise('-5') is None and to_paise('abc') is None and to_paise('') is None
    assert format_inr(1234567_00) == '₹12,34,567'
    assert format_inr(5050) == '₹50.50'


def test_invite_accept_and_permissions(client):
    owner, friend = make_user('owner'), make_user('friend')
    trip = make_trip(owner)
    login(client, owner)
    client.post(f'/trips/{trip.id}/invite', data={'email': 'friend@example.com', 'role': 'editor'})
    member = TripMember.query.filter_by(email='friend@example.com').one()
    assert member.status == 'pending' and member.invite_token
    login(client, friend)
    assert client.get(f'/trips/{trip.id}').status_code == 404  # not yet accepted
    client.post(f'/trips/invites/{member.invite_token}', data={'answer': 'accept'})
    db.session.refresh(member)
    assert member.status == 'accepted' and member.user_id == friend.id and member.invite_token is None
    assert client.get(f'/trips/{trip.id}').status_code == 200
    # only the owner can invite
    assert client.post(f'/trips/{trip.id}/invite', data={'email': 'x@example.com'}).status_code == 403


def test_invitation_for_other_email_is_refused(client):
    owner, other = make_user('owner'), make_user('other')
    trip = make_trip(owner)
    login(client, owner)
    client.post(f'/trips/{trip.id}/invite', data={'email': 'someone@example.com'})
    token = TripMember.query.filter_by(email='someone@example.com').one().invite_token
    login(client, other)
    assert client.post(f'/trips/invites/{token}', data={'answer': 'accept'}).status_code == 403
    assert TripMember.query.filter_by(email='someone@example.com').one().status == 'pending'


def test_voting_states_and_adding_to_itinerary(client):
    owner, viewer = make_user('owner'), make_user('viewer')
    trip = make_trip(owner)
    add_member(trip, viewer, 'viewer')
    login(client, viewer)
    client.post(f'/trips/{trip.id}/proposals', data={'title': 'Boat ride'})
    p = Proposal.query.one()
    client.post(f'/trips/{trip.id}/proposals/{p.id}/vote', data={'value': 1})
    assert Vote.query.one().value == 1
    client.post(f'/trips/{trip.id}/proposals/{p.id}/vote', data={'value': -1})
    assert Vote.query.one().value == -1
    client.post(f'/trips/{trip.id}/proposals/{p.id}/vote', data={'value': -1})  # same vote again withdraws it
    assert Vote.query.count() == 0
    assert client.post(f'/trips/{trip.id}/proposals/{p.id}/resolve', data={'action': 'add', 'day_index': 1}).status_code == 403
    login(client, owner)
    client.post(f'/trips/{trip.id}/proposals/{p.id}/resolve', data={'action': 'add', 'day_index': 1})
    assert Proposal.query.one().status == 'added'
    assert ItineraryItem.query.one().day_index == 1


def test_expense_balances_reconcile(client):
    a, b, c = make_user('a'), make_user('b'), make_user('c')
    trip = make_trip(a)
    add_member(trip, b)
    add_member(trip, c)
    login(client, a)
    today = date.today().isoformat()
    client.post(f'/trips/{trip.id}/expenses', data={'description': 'Dinner', 'amount': '1000', 'paid_by': a.id,
                                                    'participants': [a.id, b.id, c.id], 'spent_on': today})
    login(client, b)
    client.post(f'/trips/{trip.id}/expenses', data={'description': 'Taxi', 'amount': '300', 'paid_by': b.id,
                                                    'participants': [b.id, c.id], 'spent_on': today})
    expenses = Expense.query.all()
    assert sum(s.share_paise for s in expenses[0].shares) == 100000  # 333.34 + 333.33 + 333.33
    net, _, _ = balances(expenses, [])
    assert sum(net.values()) == 0
    assert net[a.id] == 100000 - 33334
    assert net[c.id] == -(33333 + 15000)
    plan = suggested_transfers(net)
    assert sum(t[2] for t in plan) == sum(v for v in net.values() if v > 0)
    # recording a repayment moves balances; it is a record, not a transfer
    login(client, c)
    client.post(f'/trips/{trip.id}/settlements', data={'from_user': c.id, 'to_user': a.id, 'amount': '483.33'})
    net2, _, _ = balances(Expense.query.all(), Settlement.query.all())
    assert net2[c.id] == 0 and sum(net2.values()) == 0


def test_cannot_record_repayment_between_other_people(client):
    a, b, c = make_user('a'), make_user('b'), make_user('c')
    trip = make_trip(a)
    add_member(trip, b)
    add_member(trip, c)
    login(client, c)
    client.post(f'/trips/{trip.id}/settlements', data={'from_user': a.id, 'to_user': b.id, 'amount': '100'})
    assert Settlement.query.count() == 0


def test_expense_rejects_non_members(client):
    a, outsider = make_user('a'), make_user('outsider')
    trip = make_trip(a)
    login(client, a)
    client.post(f'/trips/{trip.id}/expenses', data={'description': 'X', 'amount': '100', 'paid_by': outsider.id,
                                                    'participants': [outsider.id], 'spent_on': date.today().isoformat()})
    assert Expense.query.count() == 0
