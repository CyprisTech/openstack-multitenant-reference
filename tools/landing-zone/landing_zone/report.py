"""The report of a run: its steps, their status and duration, and what they measured (JSON)."""

import json
import time
from dataclasses import asdict, dataclass, field


@dataclass
class StepReport:
    name: str
    status: str = "running"  # running, ok, failed, not-ported
    seconds: float = 0.0
    measures: dict = field(default_factory=dict)
    error: str = ""


@dataclass
class Report:
    scenario: str
    profile: str
    mode: str
    dry_run: bool
    started: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    steps: list = field(default_factory=list)
    durations: list = field(default_factory=list)  # applies and destroys of the stacks

    def step(self, name):
        entry = StepReport(name)
        self.steps.append(entry)
        return entry

    @property
    def ok(self):
        return all(s.status in ("ok", "not-ported") for s in self.steps)

    def write(self, path):
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")

    def summary(self):
        """One line per step, the name column as wide as the longest name; then the guide sections
        the steps ran, one per line under the step's name. Coloured on a terminal only."""
        from . import style  # noqa: PLC0415 (the report itself needs no terminal)

        lines = [f"{self.scenario} ({self.profile}, {self.mode}){' dry run' if self.dry_run else ''}"]
        width = max([len(s.name) for s in self.steps] + [4])
        for s in self.steps:
            measures = ", ".join(f"{k}={v}" for k, v in s.measures.items() if k != "guide")
            status = style.status(f"{s.status:<10}")
            lines.append(f"  {status} {s.name:<{width}} {s.seconds:7.0f} s  {measures}".rstrip())
        guides = [(s.name, s.measures["guide"].split(", ")) for s in self.steps if s.measures.get("guide")]
        if guides:
            lines.append("guides:")
            for name, paths in guides:
                for n, path in enumerate(paths):
                    lines.append(f"  {name if n == 0 else '':<{width}} {path}")
        return "\n".join(lines)


def run_title(command, scenario, campaign=False):
    """How a run names itself: "campaign <scenario>", or "lz <command> <scenario>"; the scenario of a
    deployment is named after its command, and is not repeated ("lz deploy", not "lz deploy deploy")."""
    label = "campaign" if campaign else f"lz {command}"
    return label if scenario == command else f"{label} {scenario}"
