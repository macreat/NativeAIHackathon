"""The find_fact result: the contract every workstream builds against (see README, "The tool")."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Result:
    status: str  # "answer" or "refusal"
    answer: str = ""
    source_url: str = ""
    evidence: str = ""
    confidence: float = 0.0
    reason: str = ""
    pages_visited: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    injections_removed: list[dict] = field(default_factory=list)
    seconds: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)
