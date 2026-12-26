"""Return ranges: 80% intervals of the 5-session TAIEX price return (ADR-0050, proposed).

Isolated from the direction forecast ledger: this package reaches neither
``app.forecast``, ``app.outlook`` nor ``app.dirdef``, and none of them reaches
it. The candidate method is unconfirmed; nothing here is shown to the user.

Modules:

* ``methods.py`` -- the three interval methods and the interval score, pure
  functions with no IO, clock or database.
"""
