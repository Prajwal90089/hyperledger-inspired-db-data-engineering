"""Rules a manager sets for a project. Results that break them cannot be saved, so they are never handed over or exported."""
import json
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import data


class Rules(BaseModel):
    """A rule left empty is not checked."""

    applies_to: list[Literal["business_ready", "gold_layer", "final"]] = Field(["business_ready", "gold_layer", "final"], max_length=3)
    min_score: float | None = Field(None, ge=0, le=100)
    max_missing_pct: float | None = Field(None, ge=0, le=100)  # in any single column
    min_rows: int | None = Field(None, ge=1, le=10**9)
    no_duplicates: bool = False
    no_personal_details: bool = False
    required_columns: list[str] = Field([], max_length=100)

    @field_validator("applies_to")
    @classmethod
    def once(cls, v):
        return list(dict.fromkeys(v))

    @field_validator("required_columns")
    @classmethod
    def tidy(cls, v):
        names = list(dict.fromkeys(c.strip() for c in v if c.strip()))
        if any(len(c) > 200 for c in names):
            raise ValueError("Column names can have up to 200 characters")
        return names

    def used(self) -> bool:
        return bool(self.applies_to) and any((self.min_score is not None, self.max_missing_pct is not None, self.min_rows is not None, self.no_duplicates, self.no_personal_details, self.required_columns))

    def digest(self) -> str:
        return data.sha256(json.dumps(self.model_dump(), sort_keys=True).encode())


def check(rules: Rules, profile: dict) -> list[dict]:
    """One line for each rule: what is asked, what the data has, and whether that is good enough."""
    out, columns = [], profile["columns"]

    def add(rule: str, now: str, ok: bool):
        out.append({"rule": rule, "now": now, "ok": bool(ok)})

    def names(found: list[str]) -> str:
        return ", ".join(found[:5]) + (f" and {len(found) - 5} more" if len(found) > 5 else "")

    if rules.min_score is not None:
        add(f"Quality score of at least {rules.min_score:g}", f"{profile['score']:g}", profile["score"] >= rules.min_score)
    if rules.no_duplicates:
        add("No duplicate rows", f"{profile['duplicates']:,} found", not profile["duplicates"])
    if rules.max_missing_pct is not None:
        # Counted from cells, because the shown percentage is rounded.
        share = {c["name"]: 100 * (c["missing"] + c["blanks"]) / max(1, profile["rows"]) for c in columns}
        over = [n for n, v in share.items() if v > rules.max_missing_pct]
        add(f"At most {rules.max_missing_pct:g}% missing in any column", f"Too many gaps in {names(over)}" if over else "All columns are fine", not over)
    if rules.min_rows is not None:
        add(f"At least {rules.min_rows:,} rows", f"{profile['rows']:,}", profile["rows"] >= rules.min_rows)
    if rules.required_columns:
        gone = [c for c in rules.required_columns if c not in {x["name"] for x in columns}]
        add(f"Has these columns: {names(rules.required_columns)}", f"Not found: {names(gone)}" if gone else "All found", not gone)
    if rules.no_personal_details:
        personal = [c["name"] for c in columns if c.get("pii")]
        add("No personal details", f"Possibly in {names(personal)}" if personal else "None noticed", not personal)
    return out
