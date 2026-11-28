"""Panneau Propriétés : éditeurs générés à partir de la description des objets."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from konvergo.model.document import Feature, PartModel
from konvergo.model.features import FeatureType


def _title(text: str) -> QLabel:
    lab = QLabel(text)
    f = lab.font()
    f.setBold(True)
    f.setPointSizeF(f.pointSizeF() + 1)
    lab.setFont(f)
    return lab


def _help(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color: palette(mid);")
    return lab


class FeatureEditor(QWidget):
    """Éditeur d'une fonction du modeleur (champs générés depuis FeatureType)."""

    changed = Signal()

    def __init__(self, feature: Feature, ftype: FeatureType, status: str = "", parent=None):
        super().__init__(parent)
        self.feature, self.ftype = feature, ftype
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(450)  # on attend la fin de la frappe avant de reconstruire
        self._timer.timeout.connect(self.changed)
        lay = QVBoxLayout(self)
        lay.addWidget(_title(ftype.label))
        if ftype.help:
            lay.addWidget(_help(ftype.help))
        if status:
            st = QLabel(status)
            st.setWordWrap(True)
            st.setStyleSheet("color: #C42B1C;")
            lay.addWidget(st)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        name = QLineEdit(feature.name)
        name.textChanged.connect(lambda t: self._set_name(t))
        form.addRow("Nom", name)
        for f in ftype.fields:
            form.addRow(f.label, self._widget(f))
        lay.addLayout(form)
        lay.addWidget(_help("Les valeurs numériques acceptent des expressions des paramètres, ex. « L/2 - a »."))
        lay.addStretch(1)

    def _set_name(self, text: str) -> None:
        self.feature.name = text.strip() or self.ftype.label
        self._timer.start()

    def _set(self, key: str, value: Any, immediate: bool = False) -> None:
        self.feature.params[key] = value
        if immediate:
            self._timer.stop()
            self.changed.emit()
        else:
            self._timer.start()

    def _widget(self, f) -> QWidget:
        val = self.feature.params.get(f.name, f.default)
        if f.kind == "choice":
            w = QComboBox()
            w.addItems(list(f.choices))
            w.setCurrentText(str(val))
            w.currentTextChanged.connect(lambda t, k=f.name: self._set(k, t, True))
            return w
        if f.kind == "bool":
            w = QCheckBox()
            w.setChecked(bool(val) if not isinstance(val, str) else val.lower() in ("1", "true", "oui"))
            w.toggled.connect(lambda b, k=f.name: self._set(k, b, True))
            return w
        if f.kind == "int":
            w = QSpinBox()
            w.setRange(1, 360)
            try:
                w.setValue(int(float(val)))
            except (TypeError, ValueError):
                w.setValue(1)
            w.valueChanged.connect(lambda v, k=f.name: self._set(k, v))
            return w
        if f.kind == "profiles":
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            w = QPlainTextEdit(str(val))
            w.setFont(QFont("Consolas", 10))
            w.setMinimumHeight(90)
            w.textChanged.connect(lambda k=f.name, ed=w: self._set(k, ed.toPlainText()))
            v.addWidget(w)
            if f.help:
                v.addWidget(_help(f.help))
            return box
        if f.kind == "file":
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            w = QLineEdit(str(val))
            w.textChanged.connect(lambda t, k=f.name: self._set(k, t))
            b = QPushButton("…")
            b.setFixedWidth(28)

            def browse(_=False, ed=w):
                path, _ = QFileDialog.getOpenFileName(self, "Fichier STEP", "", "STEP (*.step *.stp)")
                if path:
                    ed.setText(path)

            b.clicked.connect(browse)
            h.addWidget(w, 1)
            h.addWidget(b)
            return box
        w = QLineEdit(str(val))
        if f.help:
            w.setToolTip(f.help)
        w.textChanged.connect(lambda t, k=f.name: self._set(k, t))
        return w


class ParamsEditor(QWidget):
    """Table des paramètres du modeleur : nom, expression, valeur calculée."""

    changed = Signal()

    def __init__(self, model: PartModel, values: dict[str, float], error: str = "", parent=None):
        super().__init__(parent)
        self.model = model
        self._loading = True
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Paramètres"))
        lay.addWidget(_help("Un paramètre peut utiliser les précédents (ex. e = L / 10). "
                            "Utilise-les dans les fonctions et dans les preuves (params.e)."))
        if error:
            st = QLabel(error)
            st.setWordWrap(True)
            st.setStyleSheet("color: #C42B1C;")
            lay.addWidget(st)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nom", "Expression", "Valeur"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        for name, expr in model.params.items():
            self._row(name, expr, values.get(name))
        self.table.itemChanged.connect(self._edited)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = QPushButton("Ajouter")
        add.clicked.connect(self._add)
        rem = QPushButton("Supprimer")
        rem.clicked.connect(self._remove)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        lay.addLayout(row)
        self._loading = False

    def _row(self, name: str, expr: str, value: float | None) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(name))
        self.table.setItem(r, 1, QTableWidgetItem(expr))
        it = QTableWidgetItem("" if value is None else f"{value:g}")
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, 2, it)

    def _sync(self) -> None:
        params = {}
        for r in range(self.table.rowCount()):
            name = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            expr = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            if name:
                params[name] = expr or "0"
        self.model.params = params
        self.changed.emit()

    def _edited(self, item) -> None:
        if not self._loading and item.column() in (0, 1):
            self._sync()

    def _add(self) -> None:
        existing = {self.table.item(r, 0).text() for r in range(self.table.rowCount())}
        k = 1
        while f"p{k}" in existing:
            k += 1
        self._loading = True
        self._row(f"p{k}", "10", None)
        self._loading = False
        self._sync()

    def _remove(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        if rows:
            self._sync()


class RecordEditor(QWidget):
    """Formulaire simple sur un objet (tronçon, gorge, perçage, filetage, brut)."""

    changed = Signal()

    def __init__(self, title: str, obj: Any, fields: list[tuple], help_text: str = "", parent=None):
        """fields : (attribut, libellé, type, mini, maxi, suffixe) ; type ∈ float, int, tol, bool."""
        super().__init__(parent)
        self.obj = obj
        lay = QVBoxLayout(self)
        lay.addWidget(_title(title))
        if help_text:
            lay.addWidget(_help(help_text))
        form = QFormLayout()
        for attr, label, kind, lo, hi, suffix in fields:
            val = getattr(obj, attr)
            if kind == "float":
                w = QDoubleSpinBox()
                w.setRange(lo, hi)
                w.setDecimals(3)
                w.setSuffix(suffix)
                w.setValue(float(val))
                w.setKeyboardTracking(False)
                w.valueChanged.connect(lambda v, a=attr: self._set(a, float(v)))
            elif kind == "int":
                w = QSpinBox()
                w.setRange(int(lo), int(hi))
                w.setSuffix(suffix)
                w.setValue(int(val))
                w.valueChanged.connect(lambda v, a=attr: self._set(a, int(v)))
            elif kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(val))
                w.toggled.connect(lambda b, a=attr: self._set(a, bool(b)))
            else:  # tolérance ISO (texte libre, vide = aucune)
                w = QComboBox()
                w.setEditable(True)
                w.addItems(["", "h6", "h7", "h8", "h9", "h11", "g6", "f7", "js6", "js7"])
                w.setCurrentText(val or "")
                w.currentTextChanged.connect(lambda t, a=attr: self._set(a, t.strip() or None))
            form.addRow(label, w)
        lay.addLayout(form)
        lay.addStretch(1)

    def _set(self, attr: str, value: Any) -> None:
        setattr(self.obj, attr, value)
        self.changed.emit()


class FabricationEditor(QWidget):
    changed = Signal()
    new_material = Signal()

    def __init__(self, project, session, turning: bool, parent=None):
        super().__init__(parent)
        self.project = project
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Projet et fabrication"))
        form = QFormLayout()
        name = QLineEdit(project.name)
        name.textChanged.connect(lambda t: self._set("name", t.strip() or "Sans nom"))
        form.addRow("Nom", name)
        mat_row = QWidget()
        h = QHBoxLayout(mat_row)
        h.setContentsMargins(0, 0, 0, 0)
        mat = QComboBox()
        for key, m in sorted(session.library.materials.items()):
            mat.addItem(m.get("name", key), key)
        mat.setCurrentIndex(max(mat.findData(project.material), 0))
        mat.currentIndexChanged.connect(lambda _: self._set("material", mat.currentData()))
        newm = QPushButton("Nouveau…")
        newm.clicked.connect(self.new_material)
        h.addWidget(mat, 1)
        h.addWidget(newm)
        form.addRow("Matière", mat_row)
        if turning:
            mach = QComboBox()
            for key, m in sorted(session.library.machines.items()):
                mach.addItem(m.get("name", key), key)
            mach.setCurrentIndex(max(mach.findData(project.machine), 0))
            mach.currentIndexChanged.connect(lambda _: self._set("machine", mach.currentData()))
            form.addRow("Machine", mach)
            post = QComboBox()
            for key, pp in session.registry.postprocessors.items():
                post.addItem(pp.name, key)
            post.setCurrentIndex(max(post.findData(project.postprocessor), 0))
            post.currentIndexChanged.connect(lambda _: self._set("postprocessor", post.currentData()))
            form.addRow("Commande", post)
            num = QSpinBox()
            num.setRange(1, 9999)
            num.setValue(project.program_number)
            num.valueChanged.connect(lambda v: self._set("program_number", int(v)))
            form.addRow("N° de programme", num)
        qty = QSpinBox()
        qty.setRange(1, 1_000_000)
        qty.setValue(project.quantity)
        qty.valueChanged.connect(lambda v: self._set("quantity", int(v)))
        form.addRow("Quantité", qty)
        lay.addLayout(form)
        lay.addStretch(1)

    def _set(self, attr: str, value: Any) -> None:
        setattr(self.project, attr, value)
        self.changed.emit()


class InfoPanel(QWidget):
    def __init__(self, title: str, text: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.addWidget(_title(title))
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(body)
        lay.addStretch(1)
