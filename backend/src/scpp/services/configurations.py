# saved run settings

from __future__ import annotations

import re
import uuid
from typing import Any

from scpp.persistence import AuditRepository, ConfigurationRepository, SQLiteDatabase
from scpp.services.runs import RunRequest

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


class ConfigurationService:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.repository = ConfigurationRepository(database)
        self.audit = AuditRepository(database)

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        unknown = sorted(set(payload) - {"config_id", "name", "settings"})
        if unknown:
            raise ValueError(f"Unknown fields: {', '.join(unknown)}")
        name = payload.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValueError("name must be text of 1 to 100 characters")
        config_id = payload.get("config_id")
        if config_id is None:
            config_id = f"config-{uuid.uuid4().hex[:12]}"
        elif not isinstance(config_id, str) or not _ID.fullmatch(config_id):
            raise ValueError("config_id may contain only letters, digits, '-' and '_'")
        settings = payload.get("settings")
        if not isinstance(settings, dict):
            raise ValueError("settings must be an object with run settings")
        # check now so a saved config always works later
        saved = self.repository.save(config_id, name.strip(), RunRequest.from_dict(settings).to_dict())
        self.audit.record("configuration.saved", actor="operator", entity_type="configuration", entity_id=config_id,
                          details={"version": saved["version"]})
        return self._present(saved)

    def list(self, *, config_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        return [self._present(row) for row in self.repository.list(config_id=config_id, limit=limit)]

    @staticmethod
    def _present(row: dict[str, Any]) -> dict[str, Any]:
        return {name if name != "payload" else "settings": value for name, value in row.items()}
