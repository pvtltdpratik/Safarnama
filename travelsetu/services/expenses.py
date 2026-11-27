"""Shared-expense balances. All amounts are integer paise, so totals always reconcile exactly."""
from collections import defaultdict


def balances(expenses, settlements):
    """net[user_id] > 0 means the group owes that person; < 0 means they owe the group.

    net = (amount they paid for the group) − (their share of all expenses)
          + (repayments they recorded sending) − (repayments they recorded receiving)
    """
    net = defaultdict(int)
    paid = defaultdict(int)
    share = defaultdict(int)
    for e in expenses:
        net[e.paid_by] += e.amount_paise
        paid[e.paid_by] += e.amount_paise
        for s in e.shares:
            net[s.user_id] -= s.share_paise
            share[s.user_id] += s.share_paise
    for s in settlements:
        net[s.from_user] += s.amount_paise
        net[s.to_user] -= s.amount_paise
    assert sum(net.values()) == 0, 'balances must sum to zero'
    return dict(net), dict(paid), dict(share)


def suggested_transfers(net):
    """Fewest-step plan of who pays whom to settle up: largest debtor pays largest creditor, repeatedly."""
    debtors = sorted(((uid, -amt) for uid, amt in net.items() if amt < 0), key=lambda x: -x[1])
    creditors = sorted(((uid, amt) for uid, amt in net.items() if amt > 0), key=lambda x: -x[1])
    transfers = []
    i = j = 0
    debtors = [list(d) for d in debtors]
    creditors = [list(c) for c in creditors]
    while i < len(debtors) and j < len(creditors):
        amount = min(debtors[i][1], creditors[j][1])
        if amount > 0:
            transfers.append((debtors[i][0], creditors[j][0], amount))
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return transfers
