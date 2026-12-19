from __future__ import annotations

from pydantic import BaseModel


class AuditEntry(BaseModel):
    metric: str
    val_text: str
    status: str


class SummaryResponse(BaseModel):
    ma_dn: str
    ky: int
    summary_text: str
    word_count: int
    trong_khoang_350_450: bool
    audit_passed: bool
    audit_log: list[AuditEntry]
    nguon_van_ban: str
    viet_lai: str
