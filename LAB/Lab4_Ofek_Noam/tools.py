"""Read-only snapshot catalogue. All times and targets are fictional."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from types import MappingProxyType

from pydantic_ai import RunContext

AS_OF = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Snapshot:
    completed: datetime
    target_h: int
    last_drill: str


CATALOGUE = MappingProxyType({
    "atlas": Snapshot(AS_OF - timedelta(hours=2), 4, "passed"),
    "ledger": Snapshot(AS_OF - timedelta(hours=9), 4, "passed"),
    "studio": Snapshot(AS_OF - timedelta(hours=6), 6, "failed"),
    "archive": Snapshot(AS_OF - timedelta(hours=15), 24, "not recorded"),
})


@dataclass(frozen=True)
class Permit:
    # Set by the router for this turn only. Never provided by the model.
    vault: str | None


def inspect_backup(ctx: RunContext[Permit], vault: str) -> dict:
    """Check one simulated vault's backup age, RPO and last restore drill.

    Args:
        vault: The exact identifier between brackets, without brackets.
    """
    name = vault.strip().lower()
    if not ctx.deps.vault or name != ctx.deps.vault:
        return {"ok": False, "error": "not_permitted"}
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,23}", name, flags=re.ASCII):
        return {"ok": False, "error": "invalid_id"}
    record = CATALOGUE.get(name)
    if record is None:
        return {"ok": False, "error": "unknown_vault"}
    age = int((AS_OF - record.completed).total_seconds() // 60)
    target = record.target_h * 60
    return {
        "ok": True, "vault": name, "as_of_utc": AS_OF.isoformat(),
        "age_min": age, "rpo_min": target, "margin_min": target - age,
        "within_rpo": age <= target, "last_drill": record.last_drill,
    }


def render_check(result: dict) -> str:
    """Keep the displayed numbers and drill status tied to the returned record."""
    if not result["ok"]:
        return {
            "unknown_vault": "No simulated record for this vault. Freshness is unknown.",
            "invalid_id": "Invalid vault ID. Use 1–24 letters, digits, hyphens or underscores, starting with a letter.",
            "not_permitted": "This vault was not authorized for this request.",
        }[result["error"]]
    margin = result["margin_min"]
    if margin == 0:
        finding = "exactly at the RPO limit"
    elif margin > 0:
        finding = f"within the RPO by {margin} min"
    else:
        finding = f"over the RPO by {-margin} min"
    return (f'{result["vault"]} · Backup age {result["age_min"]} min, '
            f'RPO {result["rpo_min"]} min — {finding}. '
            f'Last restore drill: {result["last_drill"]}. '
            'Freshness alone cannot establish recoverability.')
