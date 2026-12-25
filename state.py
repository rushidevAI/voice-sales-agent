"""Customer data shared by all agents during one call.

Stored in session.userdata, so it survives every handoff (Sales -> Pricing -> Technical ...).
"""
from dataclasses import dataclass, field

FIELDS = ("name", "company", "needs", "product_interest", "budget", "team_size")


@dataclass
class CustomerState:
    name: str = ""
    company: str = ""
    needs: str = ""
    product_interest: str = ""
    budget: str = ""
    team_size: str = ""
    notes: list[str] = field(default_factory=list)
    handoffs: list[str] = field(default_factory=list)

    def update(self, note: str = "", **fields: str) -> list[str]:
        """Save any non-empty values. Returns the names of what changed."""
        changed: list[str] = []
        for key, value in fields.items():
            value = (value or "").strip()
            if key in FIELDS and value and getattr(self, key) != value:
                setattr(self, key, value)
                changed.append(key)
        note = (note or "").strip()
        if note and note not in self.notes:
            self.notes.append(note)
            changed.append("note")
        return changed

    def summary(self) -> str:
        lines = [f"- {key.replace('_', ' ')}: {getattr(self, key)}" for key in FIELDS if getattr(self, key)]
        lines += [f"- note: {n}" for n in self.notes]
        if self.handoffs:
            lines.append("- already spoke with: " + ", ".join(self.handoffs))
        return "\n".join(lines) if lines else "Nothing is known about this customer yet."
