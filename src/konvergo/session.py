"""Session : formules + bibliothèques + extensions, chargées une fois."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from konvergo.formulas import FormulaLibrary
from konvergo.library import Library
from konvergo.plugins import Registry, load_plugins


@dataclass
class Session:
    formulas: FormulaLibrary
    library: Library
    registry: Registry

    @classmethod
    def create(cls, include_user: bool = True, extra_plugin_dirs: list[Path] | None = None) -> "Session":
        formulas = FormulaLibrary.default(include_user=include_user)
        library = Library.load(include_user=include_user)
        registry = load_plugins(formulas, extra_plugin_dirs, include_user=include_user)
        return cls(formulas, library, registry)

    def tools_by_position(self, machine_id: str) -> dict[int, dict]:
        turret = self.library.machine(machine_id)["turret"]
        out = {}
        for tid in turret.values():
            tool = self.library.tool(tid)
            out[int(tool.get("position", 0))] = tool
        return out
