"""A validation problem that a person can act on."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True, order=True)
class Issue:
    code: str
    path: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)

    def __str__(self) -> str:
        return f"{self.code} at {self.path or '(document)'}: {self.message}"
