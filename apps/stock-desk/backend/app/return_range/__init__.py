"""Return ranges: 80% intervals of the 5-session TAIEX price return (ADR-0050, accepted).

Isolated from the direction forecast ledger: this package reaches neither
``app.forecast``, ``app.outlook`` nor ``app.dirdef``, and none of them reaches
it. The candidate method is unconfirmed; nothing here is shown to the user.

Modules:

* ``methods.py`` -- the three interval methods and the interval score, pure
  functions with no IO, clock or database.
* ``schema.py`` -- the three ledger tables and the one backup made before they
  are first created.
* ``store.py`` -- the only writer of those tables, and the stored value types.
* ``job.py`` -- one run: settle what is due, then record the newest final session.
"""
