"""Replay evaluation tool: measure a rule change as "before (A)" vs "after (B)".

Spec: the quant-researcher's replay-tool specification of 2026-12-16
(回測量測工具規格, part 3, plus its revisions 1 and 2). Architecture
constraints C1-C7 / R1-R4 from the tech-architect review of 2026-12-16.

Layering (C2, enforced by ``tests/test_replay_eval_boundaries.py``):

* ``replay_*.py``, ``checks.py`` and ``paths.py`` may import ``app.*``.
* ``stats.py``, ``compare.py`` and ``report.py`` never import ``app.*``.
* ``app/`` never imports this package (C1).

Run from ``apps/stock-desk/backend``::

    uv run python -m scripts.replay_eval.run --help

The tool is offline: it reads cached TWSE JSON files given by ``--raw-dir`` and
never downloads anything. Only a clean HEAD is supported in this first version
(``product_ref`` other than HEAD exits with code 3).
"""
