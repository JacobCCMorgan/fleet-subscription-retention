"""Ten invented subscriptions observed for at most ten days."""
from datetime import date, timedelta

from .evidence import End, Ledger, Span, Term


def story() -> Ledger:
    start = date(2034, 12, 31)

    def day(i):
        return start + timedelta(days=i)

    def span(i, j, dependent=False):
        return Span(day(i), day(j), dependent)

    return Ledger(day(10), (
        Term("a", "cyan", start, (span(0, 1),), End.RETURN, day(1)),
        Term("b", "indigo", start, (span(0, 3), span(3, 4, True)), End.PROXY, expiry=day(4)),
        Term("c", "plum", start, (span(0, 6),), End.RETIREMENT, day(6)),
        Term("d", "lime", start, (span(0, 8),), End.RETURN, day(8)),
        Term("e", "teal", start, (span(0, 10),)),
        Term("f", "gold", start, (span(0, 10),)),
        Term("g", "mint", start, (span(0, 10),)),
        Term("h", "coral", start, (span(0, 10),)),
        Term("i", "navy", start, (span(0, 10),)),
        Term("j", "cyan", start, (span(0, 2), span(5, 10))),
    ))
