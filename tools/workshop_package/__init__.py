"""Portable model projects. Native replay requires eshkol-run on PATH."""
from pathlib import Path

from .workshop import amend, load, loads, program, publish, record, replay, validate
from .discovery import discover


def studies():
    """Map names to packaged JSON examples."""
    return {p.stem: p for p in sorted((Path(__file__).parent / "library").glob("*.json"))}


__all__ = ["amend", "discover", "load", "loads", "program", "publish", "record", "replay", "studies", "validate"]
