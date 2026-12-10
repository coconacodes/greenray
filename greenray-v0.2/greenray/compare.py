"""Side-by-side comparison of two packs (Module 10).

A comparison counts flagged wording on each pack. It is not a green ranking:
it never says one pack is greener, better or worse, only how many phrases on
each would need checking.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import config
from .pipeline import FLAGGED, NOTHING_FLAGGED, STATE_UNREADABLE, ScanResult

DISCLAIMER = "This is not a green ranking. It is a wording comparison."
# Words a comparison must never use (on top of config.FORBIDDEN_VERDICT_WORDS).
COMPARE_FORBIDDEN = ("greener", "better", "worse", "winner", "best", "cleaner", "safer")


@dataclass
class PackSummary:
    name: str
    state: str
    red: int
    amber: int
    unreadable: int              # phrases read below 0.55 confidence (grey ? boxes)
    flagged_phrases: list[str]
    result: ScanResult

    @property
    def claims(self) -> list[str]:
        """The flagged wording, e.g. 'eco friendly (R)'."""
        return [f"{f['matched']} ({config.SEVERITY_LETTER[f['severity']]})"
                for f in self.result.flags] if self.state == FLAGGED else []

    @property
    def readable(self) -> bool:
        return self.state != STATE_UNREADABLE

    def headline(self) -> str:
        if self.state == STATE_UNREADABLE:
            return f"{self.name}: unreadable."
        tail = f", {self.unreadable} unreadable" if self.unreadable else ""
        if self.state == NOTHING_FLAGGED:
            return (f"{self.name}: nothing flagged by our {self.result.rule_count} rules "
                    f"(not a certificate){tail}.")
        return f"{self.name}: {_n(self.red, 'RED flag')}, {_n(self.amber, 'AMBER flag')}{tail}."


@dataclass
class Comparison:
    a: PackSummary
    b: PackSummary
    summary: str

    @property
    def packs(self) -> tuple[PackSummary, PackSummary]:
        return self.a, self.b

    def table(self) -> list[tuple[str, str, str]]:
        """Rows of the side-by-side table: (row, Pack A, Pack B)."""
        def cell(p: PackSummary, value) -> str:
            return str(value) if p.readable else "unreadable"
        a, b = self.a, self.b
        return [
            ("Claims found", "; ".join(a.claims) or "none", "; ".join(b.claims) or "none"),
            ("RED flags", cell(a, a.red), cell(b, b.red)),
            ("AMBER flags", cell(a, a.amber), cell(b, b.amber)),
            ("UNREADABLE phrases", str(a.unreadable), str(b.unreadable)),
            ("State", a.state, b.state),
        ]

    def console(self) -> str:
        rows = [("", self.a.name, self.b.name)] + self.table()
        w0 = max(len(r[0]) for r in rows)
        w1 = max(len(r[1]) for r in rows)
        lines = ["Comparison (wording only):"]
        lines += [f"  {r[0]:<{w0}}  {r[1]:<{w1}}  {r[2]}" for r in rows]
        lines.append(self.summary)
        return "\n".join(lines)


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def summarize(result: ScanResult, name: str) -> PackSummary:
    flags = result.flags if result.state == FLAGGED else []
    flagged = [f"{f['severity']}: {f['matched']} (Annex I point {f['annex_point']})" for f in flags]
    return PackSummary(name=name, state=result.state, red=result.count("RED"),
                       amber=result.count("AMBER"), unreadable=len(result.unreadable_phrases),
                       flagged_phrases=flagged, result=result)


def _difference(a: PackSummary, b: PackSummary, severity: str) -> str:
    x, y = (a.red, b.red) if severity == "RED" else (a.amber, b.amber)
    if x == y:
        return f"{a.name} and {b.name} have the same number of {severity} flags ({x})."
    d = abs(x - y)
    word = "fewer" if x < y else "more"
    return f"{a.name} has {d} {word} {severity} flag{'' if d == 1 else 's'} than {b.name}."


def compare(a: ScanResult, b: ScanResult, names: tuple[str, str] = ("Pack A", "Pack B")) -> Comparison:
    """Compare the flagged wording on two scanned packs."""
    pa, pb = summarize(a, names[0]), summarize(b, names[1])
    unreadable = [p for p in (pa, pb) if not p.readable]
    if unreadable:
        parts = [f"{p.name}: unreadable." for p in unreadable]
        parts.append("Rescan before comparing: GreenRay does not count flags on a pack it "
                     "could not read.")
    else:
        parts = [_difference(pa, pb, "RED"), _difference(pa, pb, "AMBER")]
    parts.append(DISCLAIMER)
    summary = " ".join(parts)
    check_wording(summary)
    return Comparison(pa, pb, summary)


def check_wording(text: str) -> None:
    """Raise if a comparison text ever ranks packs or gives a verdict."""
    low = text.lower()
    bad = [w for w in COMPARE_FORBIDDEN + config.FORBIDDEN_VERDICT_WORDS if w in low]
    if bad:
        raise ValueError(f"comparison text uses forbidden wording {bad}: {text!r}")
