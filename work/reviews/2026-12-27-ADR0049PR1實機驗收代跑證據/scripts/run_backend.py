"""Start the real app; optionally pin "today" through FastAPI's dependency override
(the same injection the tests' ClockedService uses). No product file is touched."""
import os
from datetime import date

import uvicorn

from app.api import deps
from app.api.deps import get_playbook_service
from app.main import app
from app.playbook.service import PlaybookService

PIN = os.environ.get("E2E_TODAY", "")


class Pinned(PlaybookService):
    def evaluate_today(self, *, today=None):
        return super().evaluate_today(today=today or date.fromisoformat(PIN))

    def emergency_exit(self, *, today=None):
        return super().emergency_exit(today=today or date.fromisoformat(PIN))

    def settle_on_request(self, *, today=None):
        return super().settle_on_request(today=today or date.fromisoformat(PIN))

    def confirm_rules(self, *, capital, today=None):
        return super().confirm_rules(capital=capital, today=today or date.fromisoformat(PIN))

    def rule_set_status(self, *, today=None):
        return super().rule_set_status(today=today or date.fromisoformat(PIN))


if PIN:
    service = Pinned(
        store=deps._default_playbook_store(),
        market_resolver=deps._default_resolver(),
        index_resolver=deps._default_index_resolver(),
    )
    app.dependency_overrides[get_playbook_service] = lambda: service

uvicorn.run(app, host="127.0.0.1", port=8000)
