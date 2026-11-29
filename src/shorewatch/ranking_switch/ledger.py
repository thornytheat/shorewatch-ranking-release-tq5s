"""Append-only ledger of issued version-switch decisions.

A decision is sealed the moment it is issued: its receipt pins the snapshot
stamp and clearance basis it was scored on.  Later arrivals append a *new*
decision; they never mutate one already on the books.
"""

from .contracts import SwitchDecision


class DecisionLedger:
    def __init__(self):
        self._sealed: dict[str, dict] = {}
        self._order: list[str] = []

    def issue(self, decision: SwitchDecision):
        receipt = decision.as_receipt()
        existing = self._sealed.get(decision.decision_id)
        if existing is not None:
            if existing != receipt:
                raise ValueError('已签发的换版决定不可改写')
            return existing
        self._sealed[decision.decision_id] = receipt
        self._order.append(decision.decision_id)
        return receipt

    def get(self, decision_id):
        return self._sealed.get(decision_id)

    def latest(self):
        return self._sealed[self._order[-1]] if self._order else None

    def entries(self):
        return [self._sealed[key] for key in self._order]

    def __len__(self):
        return len(self._order)


LEDGER = DecisionLedger()
