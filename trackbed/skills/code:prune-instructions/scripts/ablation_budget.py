"""Reserve the approved spend before starting an agent or judge call."""

from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from threading import Lock
from typing import TypedDict, cast
from uuid import uuid4

from ablation_plan import Plan, PlanError, money, read_object, write_json

ESTIMATE_BUFFER = Decimal("1.10")


class PaidAttempt(TypedDict):
    """Decimal amounts as strings; `cost` stays None until the host reports one, which keeps `cap` reserved."""

    operation: str
    cap: str
    cost: str | None


class BudgetStatus(TypedDict):
    approved_budget_usd: float
    reported_cost_usd: float
    reserved_unknown_cost_usd: float
    remaining_budget_usd: float


class Budget:
    """The approved spend for one eval, tracked in paid-attempts.json across commands and threads."""

    def __init__(self, plan: Plan):
        self.path = plan.eval_dir / "paid-attempts.json"
        self.limit = Decimal(str(plan.data["budget_usd"]))
        self.guard = Lock()

    @contextmanager
    def exclusive_command(self) -> Iterator[None]:
        """Hold the eval's lock file, or raise PlanError at once when another command holds it."""
        with self.path.with_suffix(".lock").open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise PlanError("another registration, build, or paid command is active for this eval") from None
            yield

    def attempts(self) -> dict[str, PaidAttempt]:
        return cast("dict[str, PaidAttempt]", read_object(self.path)) if self.path.exists() else {}

    def reserve(self, operation: str, cap: float) -> str | None:
        """Reserve the cap plus a buffer and return the attempt ID, or None when the budget cannot cover it."""
        with self.guard:
            attempts = self.attempts()
            spent, reserved = totals(attempts)
            amount = Decimal(str(cap)) * ESTIMATE_BUFFER
            if spent + reserved + amount > self.limit:
                return None
            attempt = uuid4().hex
            attempts[attempt] = {"operation": operation, "cap": str(amount), "cost": None}
            write_json(self.path, attempts)
            return attempt

    def record(self, attempt: str, reported_cost: object) -> None:
        """Replace the reservation with the reported cost; an unusable cost leaves the full cap reserved."""
        amount = money(reported_cost)
        if amount is None:
            return
        with self.guard:
            attempts = self.attempts()
            attempts[attempt]["cost"] = str(amount)
            write_json(self.path, attempts)

    def release(self, attempt: str) -> None:
        """Release a reservation when the model process could not start."""
        with self.guard:
            attempts = self.attempts()
            del attempts[attempt]
            write_json(self.path, attempts)

    def status(self) -> BudgetStatus:
        spent, reserved = totals(self.attempts())
        return {
            "approved_budget_usd": float(self.limit),
            "reported_cost_usd": float(spent),
            "reserved_unknown_cost_usd": float(reserved),
            "remaining_budget_usd": float(max(Decimal(0), self.limit - spent - reserved)),
        }


def totals(attempts: dict[str, PaidAttempt]) -> tuple[Decimal, Decimal]:
    """Reported spend, and the caps still reserved for attempts without a reported cost."""
    spent = reserved = Decimal(0)
    for attempt in attempts.values():
        if attempt["cost"] is None:
            reserved += Decimal(attempt["cap"])
        else:
            spent += Decimal(attempt["cost"])
    return spent, reserved
