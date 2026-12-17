# Fleet subscription retention

When can a vehicle subscription be counted as renewed? This Python library pairs a
subscription with a later, verified snapshot and applies the same observation date
to all subscriptions expiring in a month. It keeps unresolved cases separate.

The inputs must be normalised and the snapshots independently checked for completeness.
All examples and tests are synthetic. The library has no runtime dependencies outside
the Python standard library. To run the tests with Python 3.10 or later and pytest,
run `python -m pytest -q` from the project root.
