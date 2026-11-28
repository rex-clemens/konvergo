"""Onglet « Preuves » : tes vérifications de bureau d'études, reliées à ta pièce.

Chaque ligne = une formule de la bibliothèque, ses entrées et une limite.
Une entrée peut être un nombre ou une référence à la pièce, par exemple
d = part.sections[0].diameter : si tu modifies la pièce, la preuve est recalculée.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from konvergo.formulas import FormulaLibrary
from konvergo.project import Calculation

COLS = ["Intitulé", "Formule", "Entrées (symbole=valeur ; …)", "Limite max", "Résultat", "Verdict"]


def parse_inputs(text: str) -> dict[str, float | str]:
    out: dict[str, float | str] = {}
    for chunk in text.replace("\n", ";").split(";"):
        if not chunk.strip():
            continue
        key, sep, val = chunk.partition("=")
        if not sep:
            raise ValueError(f"« {chunk.strip()} » : écrire symbole=valeur")
        val = val.strip()
        try:
            out[key.strip()] = float(val.replace(",", "."))
        except ValueError:
            out[key.strip()] = val
    return out


def format_inputs(inputs: dict) -> str:
    return " ; ".join(f"{k}={v:g}" if isinstance(v, (int, float)) else f"{k}={v}" for k, v in inputs.items())


class ProofsEditor(QWidget):
    changed = Signal()

    def __init__(self, formulas: FormulaLibrary, parent=None):
        super().__init__(parent)
        self.formulas = formulas
        self._loading = False
        lay = QVBoxLayout(self)
        help_ = QLabel("Ajoute tes vérifications. Une entrée peut viser ta pièce : "
                       "<code>part.sections[0].diameter</code>, <code>part.sections[1].length</code>, "
                       "<code>stock.diameter</code>, <code>quantity</code> (tronçons numérotés à partir de 0).")
        help_.setWordWrap(True)
        lay.addWidget(help_)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(1, 260)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemChanged.connect(self._item_changed)
        lay.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("+ Preuve")
        add.clicked.connect(lambda: self.add_row(None))
        rem = QPushButton("− Supprimer")
        rem.clicked.connect(self.remove_selected)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        lay.addLayout(row)

    # --- lignes -----------------------------------------------------------
    def _formula_combo(self, selected: str | None) -> QComboBox:
        combo = QComboBox()
        for f in self.formulas.all():
            combo.addItem(f"{f.name} ({f.id})", f.id)
        if selected:
            idx = combo.findData(selected)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        combo.currentIndexChanged.connect(lambda _=None, c=combo: self._formula_changed(c))
        return combo

    def add_row(self, calc: Calculation | None) -> None:
        self._loading = True
        r = self.table.rowCount()
        self.table.insertRow(r)
        combo = self._formula_combo(calc.formula if calc else "rdm.contrainte_flexion_arbre")
        self.table.setCellWidget(r, 1, combo)
        label = calc.label if calc else "Nouvelle vérification"
        inputs = format_inputs(calc.inputs) if calc else self._template(combo.currentData())
        limit = "" if not calc or calc.limit is None else f"{calc.limit:g}"
        for c, val in ((0, label), (2, inputs), (3, limit)):
            self.table.setItem(r, c, QTableWidgetItem(val))
        for c in (4, 5):
            item = QTableWidgetItem("")
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(r, c, item)
        self._loading = False
        if calc is None:
            self.changed.emit()

    def _template(self, formula_id: str) -> str:
        f = self.formulas.get(formula_id)
        return " ; ".join(f"{v.symbol}=" for v in f.inputs)

    def _formula_changed(self, combo: QComboBox) -> None:
        for r in range(self.table.rowCount()):
            if self.table.cellWidget(r, 1) is combo:
                self.table.item(r, 2).setText(self._template(combo.currentData()))
        self.changed.emit()

    def remove_selected(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        if rows:
            self.changed.emit()

    def _item_changed(self, item) -> None:
        if not self._loading and item.column() in (0, 2, 3):
            self.changed.emit()

    # --- données ------------------------------------------------------------
    def set_calculations(self, calcs: list[Calculation]) -> None:
        self.table.setRowCount(0)
        for c in calcs:
            self.add_row(c)

    def calculations(self) -> list[Calculation]:
        """Lève ValueError si une ligne est mal écrite."""
        out = []
        for r in range(self.table.rowCount()):
            label = self.table.item(r, 0).text().strip() or f"Preuve {r + 1}"
            formula = self.table.cellWidget(r, 1).currentData()
            try:
                inputs = parse_inputs(self.table.item(r, 2).text())
            except ValueError as exc:
                raise ValueError(f"Preuve « {label} » : {exc}") from exc
            limit_txt = self.table.item(r, 3).text().strip().replace(",", ".")
            try:
                limit = float(limit_txt) if limit_txt else None
            except ValueError as exc:
                raise ValueError(f"Preuve « {label} » : limite non numérique") from exc
            out.append(Calculation(label, formula, inputs, limit))
        return out

    def set_results(self, results) -> None:
        self._loading = True
        for r in range(self.table.rowCount()):
            res = results[r] if results and r < len(results) else None
            val, verdict, color = "", "", None
            if res is not None:
                val = "—" if res.value is None else f"{res.value:.4g} {res.unit}"
                verdict = "OK" if res.ok else (res.message or "non conforme")
                color = QColor("#1B7F3B") if res.ok else QColor("#B00020")
            self.table.item(r, 4).setText(val)
            it = self.table.item(r, 5)
            it.setText(verdict)
            if color:
                it.setForeground(color)
        self._loading = False
