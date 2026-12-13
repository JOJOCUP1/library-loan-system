"""Run with: python -m unittest -v test_library_loan_system.py"""

from datetime import date, datetime
import unittest
from uuid import UUID

from library_loan_system import (
    BookCopy, BookTitle, InMemoryLoanRepository, Loan, LoanService, Member,
)


class LibraryLoanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.member = Member(UUID(int=1), "Alex Reader")
        self.title = BookTitle("DEMO-001", "The Quiet Library", "Sam Example")
        self.copy = BookCopy(UUID(int=2), self.title)
        self.repository = InMemoryLoanRepository()
        self.service = LoanService(self.repository)
        self.on = date(2026, 10, 20)

    def test_borrow_creates_and_saves_active_loan_with_fourteen_day_due_date(self):
        loan = self.service.borrow(self.member, self.copy, self.on)
        self.assertEqual(loan.due_on, date(2026, 11, 3))
        self.assertEqual(loan.borrowed_on, self.on)
        self.assertIs(self.repository.get(loan.loan_id), loan)
        self.assertEqual(self.repository.count_active(self.member.member_id), 1)
        self.assertTrue(self.repository.has_active(self.copy.copy_id))

    def test_custom_period_crosses_leap_day(self):
        service = LoanService(self.repository, loan_period_days=2)
        loan = service.borrow(self.member, self.copy, date(2028, 2, 28))
        self.assertEqual(loan.due_on, date(2028, 3, 1))

    def test_inactive_member_is_rejected_without_saving(self):
        self.member.active = False
        with self.assertRaises(ValueError):
            self.service.borrow(self.member, self.copy, self.on)
        self.assertEqual(self.repository.count_active(self.member.member_id), 0)

    def test_zero_limit_member_is_rejected(self):
        self.member.max_loans = 0
        self.assertFalse(self.member.can_borrow())
        with self.assertRaises(ValueError):
            self.service.borrow(self.member, self.copy, self.on)

    def test_limit_allows_boundary_then_rejects_next_copy(self):
        self.member.max_loans = 1
        self.service.borrow(self.member, self.copy, self.on)
        another = BookCopy(UUID(int=3), self.title)
        with self.assertRaises(ValueError):
            self.service.borrow(self.member, another, self.on)
        self.assertEqual(self.repository.count_active(self.member.member_id), 1)
        self.assertFalse(self.repository.has_active(another.copy_id))

    def test_nonloanable_copy_is_rejected(self):
        self.copy.loanable = False
        with self.assertRaises(ValueError):
            self.service.borrow(self.member, self.copy, self.on)
        self.assertFalse(self.repository.has_active(self.copy.copy_id))

    def test_same_copy_is_unavailable_to_another_member(self):
        original = self.service.borrow(self.member, self.copy, self.on)
        other = Member(UUID(int=3), "Taylor Reader")
        with self.assertRaises(ValueError):
            self.service.borrow(other, self.copy, self.on)
        self.assertIs(self.repository.get(original.loan_id), original)
        self.assertEqual(self.repository.count_active(other.member_id), 0)

    def test_duplicate_copy_object_with_same_id_cannot_bypass_occupancy(self):
        self.service.borrow(self.member, self.copy, self.on)
        duplicate = BookCopy(self.copy.copy_id, self.title)
        with self.assertRaises(ValueError):
            self.service.borrow(self.member, duplicate, self.on)

    def test_return_frees_copy_and_member_capacity_preserving_history(self):
        self.member.max_loans = 1
        old = self.service.borrow(self.member, self.copy, self.on)
        returned = self.service.return_loan(old.loan_id, self.on)
        self.assertIs(returned, old)
        self.assertFalse(returned.is_active())
        self.assertEqual(self.repository.count_active(self.member.member_id), 0)
        self.assertFalse(self.repository.has_active(self.copy.copy_id))
        new = self.service.borrow(self.member, self.copy, self.on)
        self.assertNotEqual(new.loan_id, old.loan_id)
        self.assertIs(self.repository.get(old.loan_id), old)
        self.assertEqual(self.repository.count_active(self.member.member_id), 1)

    def test_return_before_borrow_is_rejected_without_mutation(self):
        loan = self.service.borrow(self.member, self.copy, self.on)
        with self.assertRaises(ValueError):
            self.service.return_loan(loan.loan_id, date(2026, 10, 19))
        self.assertTrue(loan.is_active())
        self.assertTrue(self.repository.has_active(self.copy.copy_id))

    def test_double_return_does_not_replace_original_return_date(self):
        loan = self.service.borrow(self.member, self.copy, self.on)
        self.service.return_loan(loan.loan_id, self.on)
        with self.assertRaises(ValueError):
            self.service.return_loan(loan.loan_id, date(2026, 10, 21))
        self.assertEqual(loan.returned_on, self.on)

    def test_unknown_loan_raises_key_error(self):
        with self.assertRaises(KeyError):
            self.service.return_loan(UUID(int=999), self.on)

    def test_overdue_loan_is_still_active_and_may_be_returned(self):
        loan = self.service.borrow(self.member, self.copy, self.on)
        self.assertTrue(loan.is_active())
        self.service.return_loan(loan.loan_id, date(2026, 12, 1))
        self.assertFalse(loan.is_active())

    def test_search_matches_title_author_isbn_case_insensitively(self):
        for query in ("quiet", "SAM EXAMPLE", "demo-001", "  LIBRARY "):
            with self.subTest(query=query):
                self.assertTrue(self.title.matches(query))
        self.assertFalse(self.title.matches("unknown"))
        self.assertFalse(self.title.matches("   "))

    def test_invalid_member_fields_are_rejected(self):
        for limit in (-1, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                Member(UUID(int=1), "Alex Reader", max_loans=limit)
        with self.assertRaises(TypeError):
            Member("not-a-uuid", "Alex Reader")
        with self.assertRaises(ValueError):
            Member(UUID(int=1), " ")

    def test_invalid_title_and_copy_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            BookTitle("", "Title", "Author")
        with self.assertRaises(TypeError):
            BookCopy("not-a-uuid", self.title)
        with self.assertRaises(TypeError):
            BookCopy(UUID(int=2), "not-a-title")

    def test_invalid_loan_dates_are_rejected(self):
        with self.assertRaises(ValueError):
            Loan(UUID(int=4), self.member, self.copy, self.on, date(2026, 10, 19))
        with self.assertRaises(ValueError):
            Loan(UUID(int=4), self.member, self.copy, self.on, self.on, date(2026, 10, 19))
        with self.assertRaises(TypeError):
            Loan(UUID(int=4), self.member, self.copy, datetime(2026, 10, 20), self.on)

    def test_invalid_loan_period_is_rejected(self):
        for period in (0, -1, True, 1.5):
            with self.subTest(period=period), self.assertRaises(ValueError):
                LoanService(self.repository, period)

    def test_save_updates_by_id_without_double_counting(self):
        loan = self.service.borrow(self.member, self.copy, self.on)
        self.repository.save(loan)
        self.assertEqual(self.repository.count_active(self.member.member_id), 1)

    def test_other_members_loans_do_not_count_toward_member_limit(self):
        other = Member(UUID(int=3), "Taylor Reader")
        self.service.borrow(other, self.copy, self.on)
        self.assertEqual(self.repository.count_active(self.member.member_id), 0)
        another_copy = BookCopy(UUID(int=4), self.title)
        self.service.borrow(self.member, another_copy, self.on)
        self.assertEqual(self.repository.count_active(self.member.member_id), 1)


if __name__ == "__main__":
    unittest.main()
