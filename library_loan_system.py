"""A small UML #2 library lending example, using only the standard library.

Python 3.11+. This is a single-threaded, in-memory teaching example.
LoanService enforces borrowing rules; the repository stores mutable references.
Database persistence, authentication, concurrent borrowing, reservations,
renewals and fines are outside scope. Treat identifiers as stable after creation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol
from uuid import UUID, uuid4


@dataclass(slots=True)
class Member:
    member_id: UUID
    name: str
    active: bool = True
    max_loans: int = 3

    def __post_init__(self) -> None:
        if not isinstance(self.member_id, UUID):
            raise TypeError("member_id must be a UUID")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name must be a non-empty string")
        if type(self.active) is not bool:
            raise TypeError("active must be a bool")
        if type(self.max_loans) is not int or self.max_loans < 0:
            raise ValueError("max_loans must be a non-negative integer")

    def can_borrow(self) -> bool:
        """Account eligibility; LoanService checks current loan count."""
        return self.active and self.max_loans > 0


@dataclass(slots=True)
class BookTitle:
    isbn: str
    title: str
    author: str

    def __post_init__(self) -> None:
        for field_name in ("isbn", "title", "author"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

    def matches(self, query: str) -> bool:
        """Case-insensitive substring search; blank queries match nothing."""
        normalized = query.strip().casefold()
        return bool(normalized) and any(
            normalized in value.casefold()
            for value in (self.isbn, self.title, self.author)
        )


@dataclass(slots=True)
class BookCopy:
    copy_id: UUID
    title: BookTitle
    loanable: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.copy_id, UUID):
            raise TypeError("copy_id must be a UUID")
        if not isinstance(self.title, BookTitle):
            raise TypeError("title must be a BookTitle")
        if type(self.loanable) is not bool:
            raise TypeError("loanable must be a bool")

    def is_loanable(self) -> bool:
        """Policy eligibility; LoanService separately checks occupancy."""
        return self.loanable


@dataclass(slots=True)
class Loan:
    loan_id: UUID
    member: Member
    copy: BookCopy
    borrowed_on: date
    due_on: date
    returned_on: date | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.loan_id, UUID):
            raise TypeError("loan_id must be a UUID")
        if not isinstance(self.member, Member) or not isinstance(self.copy, BookCopy):
            raise TypeError("member and copy must be domain objects")
        if type(self.borrowed_on) is not date or type(self.due_on) is not date:
            raise TypeError("borrowed_on and due_on must be dates")
        if self.due_on < self.borrowed_on:
            raise ValueError("due_on cannot precede borrowed_on")
        if self.returned_on is not None:
            if type(self.returned_on) is not date:
                raise TypeError("returned_on must be a date or None")
            if self.returned_on < self.borrowed_on:
                raise ValueError("returned_on cannot precede borrowed_on")

    def is_active(self) -> bool:
        return self.returned_on is None

    def mark_returned(self, on: date) -> None:
        if not self.is_active():
            raise ValueError("loan has already been returned")
        if type(on) is not date:
            raise TypeError("return date must be a date")
        if on < self.borrowed_on:
            raise ValueError("return date cannot precede borrowed_on")
        self.returned_on = on


class ILoanRepository(Protocol):
    def count_active(self, member_id: UUID) -> int: ...

    def has_active(self, copy_id: UUID) -> bool: ...

    def get(self, loan_id: UUID) -> Loan: ...

    def save(self, loan: Loan) -> None: ...


class InMemoryLoanRepository(ILoanRepository):
    """Stores loans by ID; save inserts or replaces the same ID."""

    def __init__(self) -> None:
        self._loans: dict[UUID, Loan] = {}

    def count_active(self, member_id: UUID) -> int:
        return sum(
            loan.member.member_id == member_id and loan.is_active()
            for loan in self._loans.values()
        )

    def has_active(self, copy_id: UUID) -> bool:
        return any(
            loan.copy.copy_id == copy_id and loan.is_active()
            for loan in self._loans.values()
        )

    def get(self, loan_id: UUID) -> Loan:
        return self._loans[loan_id]

    def save(self, loan: Loan) -> None:
        self._loans[loan.loan_id] = loan


class LoanService:
    def __init__(
        self, repository: ILoanRepository, loan_period_days: int = 14
    ) -> None:
        if type(loan_period_days) is not int or loan_period_days <= 0:
            raise ValueError("loan_period_days must be a positive integer")
        self._repository: ILoanRepository = repository
        self._loan_period_days: int = loan_period_days

    def borrow(self, member: Member, copy: BookCopy, on: date) -> Loan:
        if not member.can_borrow():
            raise ValueError("member is not eligible to borrow")
        if self._repository.count_active(member.member_id) >= member.max_loans:
            raise ValueError("member has reached the active loan limit")
        if not copy.is_loanable():
            raise ValueError("copy is not loanable")
        if self._repository.has_active(copy.copy_id):
            raise ValueError("copy already has an active loan")
        loan = Loan(
            loan_id=uuid4(), member=member, copy=copy, borrowed_on=on,
            due_on=on + timedelta(days=self._loan_period_days),
        )
        self._repository.save(loan)
        return loan

    def return_loan(self, loan_id: UUID, on: date) -> Loan:
        loan = self._repository.get(loan_id)
        loan.mark_returned(on)
        self._repository.save(loan)
        return loan


if __name__ == "__main__":
    repository = InMemoryLoanRepository()
    service = LoanService(repository)
    member = Member(UUID("00000000-0000-0000-0000-000000000001"), "Alex Reader")
    title = BookTitle("DEMO-001", "The Quiet Library", "Sam Example")
    copy = BookCopy(UUID("00000000-0000-0000-0000-000000000002"), title)
    loan = service.borrow(member, copy, date(2026, 10, 20))
    print(f"{member.name} borrowed '{title.title}'; due {loan.due_on}.")
    service.return_loan(loan.loan_id, date(2026, 10, 25))
    print(f"Returned {loan.returned_on}; active loans: {repository.count_active(member.member_id)}.")
