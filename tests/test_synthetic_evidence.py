"""Synthetic business dates and invented identifiers."""
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from fsr.retention.evidence import End, Ledger, Span, Term

JAN = date(2035, 1, 1)
DEC = JAN - timedelta(days=1)
FEB = date(2035, 2, 1)
BASE = Term("one", "red", DEC, (Span(DEC, FEB),))


def test_opening_requires_positive_time_at_the_boundary():
    first = Term("a", "red", DEC, (Span(DEC, JAN),), End.RETURN, JAN)
    new = Term("b", "red", JAN, (Span(JAN, FEB),))
    late = Term("c", "blue", DEC, (Span(JAN, FEB),))
    point = Term("d", None, DEC, (Span(JAN, JAN),))
    missing = Term("e", None, None, end=End.RETURN, closed=JAN)
    ledger = Ledger(FEB, (first, new, late, point, missing))
    assert ledger.opening(2035) == (first,)
    assert ledger.new(2035) == (new,)
    assert ledger.new(2034) == (first, late, point)
    assert not Ledger(FEB, ()).opening(2035)


@pytest.mark.parametrize("key", ["", " a", "a ", 0, False, None])
def test_identifiers(key):
    with pytest.raises(ValueError):
        replace(BASE, key=key)
    if key is not None:
        with pytest.raises(ValueError):
            replace(BASE, org=key)


@pytest.mark.parametrize("change", [
    dict(start=None), dict(start=JAN), dict(end=End.RETURN),
    dict(end=End.PROXY), dict(closed=FEB), dict(spans=(Span(DEC, JAN, True),)),
    dict(end=End.RETURN, closed=JAN), dict(end=End.PROXY, expiry=DEC - timedelta(days=1)),
    dict(end=End.PROXY, expiry=FEB, closed=FEB), dict(spans=[Span(DEC, FEB)]),
    dict(end="return"), dict(start=datetime(2034, 1, 1)), dict(expiry="2035-01-01"),
    dict(spans=(None,)),
])
def test_invalid_term(change):
    with pytest.raises((TypeError, ValueError)):
        replace(BASE, **change)


def test_dates_and_cutoff():
    with pytest.raises(ValueError):
        Span(FEB, JAN)
    with pytest.raises(TypeError):
        Span(DEC, datetime(2035, 1, 1))
    with pytest.raises(ValueError):
        Span(DEC, JAN, 1)
    with pytest.raises(ValueError, match="duplicate"):
        Ledger(FEB, (BASE, replace(BASE, org="blue")))
    with pytest.raises(TypeError):
        Ledger(FEB, [BASE])
    with pytest.raises(ValueError, match="cutoff"):
        Ledger(JAN, (BASE,))
    with pytest.raises(ValueError, match="cutoff"):
        Ledger(JAN, (Term("x", None, DEC, end=End.PROXY, expiry=FEB),))
    assert Ledger(JAN, (Term("x", None, DEC, expiry=FEB),)).terms[0].stop is None
