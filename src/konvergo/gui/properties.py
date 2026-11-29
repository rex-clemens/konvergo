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
    pick_requested = Signal(bool)  # sélection d'arêtes à la souris activée / désactivée

    def __init__(self, feature: Feature, ftype: FeatureType, status: str = "", parent=None, env: dict | None = None):
        super().__init__(parent)
        self.feature, self.ftype = feature, ftype
        self.env = env or {}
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

    def _open_sketcher(self, editor) -> None:
        from konvergo.gui.sketcher import SketchDialog

        plane = str(self.feature.params.get("plane", "XY"))
        dlg = SketchDialog(editor.toPlainText(), self.env, plane, self)
        if dlg.exec():
            editor.setPlainText(dlg.text())  # déclenche la mise à jour de la fonction

    def _pick_toggled(self, on: bool) -> None:
        if on and self.feature.params.get("edges") != "sélection manuelle":
            self.feature.params["edges"] = "sélection manuelle"
        self.pick_button.setText("Terminer la sélection" if on else "Choisir les arêtes dans la vue 3D")
        self.pick_requested.emit(on)

    def toggle_point(self, pt: tuple) -> list:
        """Ajoute ou retire une arête (par son milieu) ; renvoie la sélection."""
        from konvergo.model.features import parse_points

        pts = parse_points(self.feature.params.get("picked", ""))
        near = [q for q in pts if sum((a - b) ** 2 for a, b in zip(q, pt)) < 1e-4]
        pts = [q for q in pts if q not in near] if near else pts + [tuple(pt)]
        text = "; ".join(",".join(f"{c:g}" for c in q) for q in pts)
        self.picked_edit.blockSignals(True)
        self.picked_edit.setText(text)
        self.picked_edit.blockSignals(False)
        self.feature.params["picked"] = text
        self.feature.params["edges"] = "sélection manuelle"
        self._timer.stop()
        self.changed.emit()
        return pts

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
            draw = QPushButton("Esquisser…")
            draw.setToolTip("Ouvrir l'esquisseur graphique")
            draw.clicked.connect(lambda _=False, ed=w: self._open_sketcher(ed))
            v.addWidget(draw)
            if f.help:
                v.addWidget(_help(f.help))
            return box
        if f.kind == "edges":
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            self.picked_edit = QLineEdit(str(val))
            self.picked_edit.setPlaceholderText("x,y,z ; x,y,z …")
            self.picked_edit.textChanged.connect(lambda t, k=f.name: self._set(k, t))
            self.pick_button = QPushButton("Choisir les arêtes dans la vue 3D")
            self.pick_button.setCheckable(True)
            self.pick_button.toggled.connect(self._pick_toggled)
            v.addWidget(self.picked_edit)
            v.addWidget(self.pick_button)
            v.addWidget(_help("Clic sur une arête : ajoutée (orange) ; nouveau clic : retirée. "
                              "Rotation : clic-glisser. Recliquer le bouton pour terminer."))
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
                from konvergo.cad import CAD_FILTER
                path, _ = QFileDialog.getOpenFileName(self, "Fichier CAO", "", CAD_FILTER)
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


class StudyEditor(QWidget):
    """Étude de simulation : type, maillage, conditions aux limites."""

    changed = Signal()
    run_requested = Signal()

    def __init__(self, study: dict, result_text: str = "", parent=None):
        from konvergo.sim.study import LOAD_HELP, LOAD_KINDS, STUDY_TYPES, TARGETS

        super().__init__(parent)
        self.study = study
        self._loading = True
        self.LOAD_KINDS, self.TARGETS = LOAD_KINDS, TARGETS
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Étude de simulation"))
        form = QFormLayout()
        name = QLineEdit(study.get("name", "Étude"))
        name.textChanged.connect(lambda t: self._set("name", t))
        form.addRow("Nom", name)
        kind = QLabel(STUDY_TYPES.get(study.get("type", "statique"), ""))
        kind.setWordWrap(True)
        form.addRow("Type", kind)
        if study.get("type") == "fluide":
            self._cfd_form(form, lay, result_text)
            return
        if study.get("type") == "openfoam":
            self._openfoam_form(form, lay, result_text)
            return
        if study.get("type") == "salle":
            self._room_form(form, lay, result_text)
            return
        mesh = study.setdefault("mesh", {})
        size = QDoubleSpinBox()
        size.setRange(0, 1000)
        size.setDecimals(2)
        size.setSuffix(" mm")
        size.setSpecialValueText("automatique")
        size.setValue(float(mesh.get("size", 0) or 0))
        size.valueChanged.connect(lambda v: self._mesh("size", float(v)))
        form.addRow("Taille de maille", size)
        auto = QCheckBox("Améliorer le maillage jusqu'à convergence")
        auto.setChecked(bool(mesh.get("auto_refine", True)))
        auto.toggled.connect(lambda b: self._mesh("auto_refine", bool(b)))
        form.addRow("", auto)
        tol = QDoubleSpinBox()
        tol.setRange(0.5, 20)
        tol.setSuffix(" %")
        tol.setValue(float(mesh.get("tolerance", 3)))
        tol.valueChanged.connect(lambda v: self._mesh("tolerance", float(v)))
        form.addRow("Tolérance de convergence", tol)
        it = QSpinBox()
        it.setRange(1, 6)
        it.setValue(int(mesh.get("max_iter", 4)))
        it.valueChanged.connect(lambda v: self._mesh("max_iter", int(v)))
        form.addRow("Itérations maxi", it)
        lay.addLayout(form)
        lay.addWidget(QLabel("<b>Conditions aux limites et chargements</b>"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Type", "Cible", "Valeurs"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setMinimumHeight(140)
        for ld in study.setdefault("loads", []):
            self._row(ld)
        self.table.itemChanged.connect(lambda _: self._sync())
        lay.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("Ajouter")
        add.clicked.connect(self._add)
        rem = QPushButton("Supprimer")
        rem.clicked.connect(self._remove)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        lay.addLayout(row)
        kinds = LOAD_KINDS[study.get("type", "statique")]
        lay.addWidget(_help("<br>".join(f"<b>{k}</b> : {LOAD_HELP[k]}" for k in kinds)
                            + "<br><b>Cibles</b> : " + ", ".join(TARGETS) + ", surfaces:1,2"))
        run = QPushButton("Lancer le calcul (F9)")
        run.clicked.connect(self.run_requested)
        lay.addWidget(run)
        if result_text:
            res = QLabel(result_text)
            res.setWordWrap(True)
            res.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(res)
        lay.addStretch(1)
        self._loading = False

    def _cfd_form(self, form, lay, result_text: str) -> None:
        from konvergo.cfd import FLUIDS

        st = self.study
        fluid = QComboBox()
        for key, f in FLUIDS.items():
            fluid.addItem(f["label"], key)
        fluid.setCurrentIndex(max(fluid.findData(st.get("fluid", "air")), 0))
        fluid.currentIndexChanged.connect(lambda _i: self._set("fluid", fluid.currentData()))
        form.addRow("Fluide", fluid)
        for key, label, lo, hi, dec, suffix, default in (
                ("velocity", "Vitesse d'entrée", 0.001, 50, 3, " m/s", 0.5),
                ("T_in", "Température du fluide", -50, 500, 1, " °C", 20.0),
                ("T_wall", "Température de la pièce", -50, 1000, 1, " °C", 80.0),
                ("cells", "Mailles dans la hauteur du canal", 20, 200, 0, "", 60),
                ("section_z", "Hauteur de la coupe (0 = mi-hauteur)", -10000, 10000, 2, " mm", 0.0)):
            w = QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(dec)
            w.setSuffix(suffix)
            w.setValue(float(st.get(key, default)))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, k=key: self._set(k, int(v) if k == "cells" else float(v)))
            form.addRow(label, w)
        lay.addLayout(form)
        lay.addWidget(_help("La section de la pièce à mi-hauteur est placée dans un canal (3 fois sa largeur), "
                            "le fluide arrive de la gauche. Konvergo calcule l'écoulement laminaire 2D, la traînée et "
                            "le coefficient d'échange h, à reporter en « convection » dans une étude thermique. "
                            "Écoulement turbulent ou 3D : OpenFOAM (étape suivante)."))
        run = QPushButton("Lancer le calcul (F9)")
        run.clicked.connect(self.run_requested)
        lay.addWidget(run)
        if result_text:
            res = QLabel(result_text)
            res.setWordWrap(True)
            res.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(res)
        lay.addStretch(1)
        self._loading = False

    def _room_form(self, form, lay, result_text: str) -> None:
        from konvergo.room import ASHRAE_CLASSES, CONTAINMENTS, ROOM_DEFAULTS

        st = self.study
        conf = QComboBox()
        conf.addItems(list(CONTAINMENTS))
        conf.setCurrentText(str(st.get("confinement", "aucun")))
        conf.currentTextChanged.connect(lambda t: self._set("confinement", t))
        form.addRow("Confinement", conf)
        cls = QComboBox()
        for key, (lo, hi) in ASHRAE_CLASSES.items():
            cls.addItem(f"{key} (admissible {lo:.0f} à {hi:.0f} °C)", key)
        cls.setCurrentIndex(max(cls.findData(str(st.get("classe_ashrae", "A1"))), 0))
        cls.currentIndexChanged.connect(lambda _i: self._set("classe_ashrae", cls.currentData()))
        form.addRow("Classe ASHRAE des serveurs", cls)
        for key, label, lo, hi, dec, suffix in (
                ("puissance_baie_kW", "Puissance par baie", 0, 300, 1, " kW"),
                ("delta_T_serveurs", "Échauffement dans les serveurs", 1, 40, 1, " K"),
                ("T_soufflage", "Température de soufflage", 5, 35, 1, " °C"),
                ("taux_soufflage", "Débit soufflé / débit serveurs", 0.3, 3, 2, ""),
                ("part_liquide", "Part évacuée par liquide (0 à 0,95)", 0, 0.95, 2, ""),
                ("T_eau_entree", "Eau du circuit liquide, entrée", 5, 60, 1, " °C"),
                ("delta_T_eau", "Échauffement de l'eau", 1, 30, 1, " K"),
                ("longueur_salle", "Largeur de la coupe de salle", 3, 40, 2, " m"),
                ("hauteur_salle", "Hauteur sous plafond", 2, 10, 2, " m"),
                ("largeur_allee_froide", "Largeur de l'allée froide", 0.6, 5, 2, " m"),
                ("hauteur_baie", "Hauteur des baies", 0.5, 3, 2, " m"),
                ("profondeur_baie", "Profondeur des baies", 0.4, 2, 2, " m"),
                ("largeur_baie", "Largeur d'une baie", 0.3, 1.2, 2, " m"),
                ("largeur_reprise", "Largeur des reprises au plafond", 0.1, 3, 2, " m"),
                ("cellule", "Taille des mailles", 0.02, 0.3, 3, " m"),
                ("duree", "Durée simulée maximale", 10, 1200, 0, " s")):
            w = QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(dec)
            w.setSuffix(suffix)
            w.setValue(float(st.get(key, ROOM_DEFAULTS[key])))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, k=key: self._set(k, float(v)))
            form.addRow(label, w)
        lay.addLayout(form)
        lay.addWidget(_help("Coupe transversale d'une salle : allée froide au centre (soufflage par le faux plancher), "
                            "une rangée de baies de chaque côté, allées chaudes et reprises au plafond. Résultats "
                            "par mètre de rangée : températures d'aspiration (ASHRAE A1), indices RCI et RTI, bilan "
                            "d'énergie. Pour comparer deux aménagements, duplique l'étude et change un paramètre."))
        run = QPushButton("Lancer le calcul (F9)")
        run.clicked.connect(self.run_requested)
        lay.addWidget(run)
        if result_text:
            res = QLabel(result_text)
            res.setWordWrap(True)
            res.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(res)
        lay.addStretch(1)
        self._loading = False

    def _openfoam_form(self, form, lay, result_text: str) -> None:
        from konvergo.openfoam import FLUIDS

        st = self.study
        fluid = QComboBox()
        for key, f in FLUIDS.items():
            fluid.addItem(f["label"], key)
        fluid.setCurrentIndex(max(fluid.findData(st.get("fluid", "air")), 0))
        fluid.currentIndexChanged.connect(lambda _i: self._set("fluid", fluid.currentData()))
        form.addRow("Fluide", fluid)
        for key, label, lo, hi, dec, suffix, default in (
                ("velocity", "Vitesse d'entrée", 0.01, 300, 3, " m/s", 2.0),
                ("iterations", "Itérations du solveur", 50, 20000, 0, "", 400),
                ("refinement", "Niveau de raffinement près de la pièce", 0, 5, 0, "", 2)):
            w = QDoubleSpinBox()
            w.setRange(lo, hi)
            w.setDecimals(dec)
            w.setSuffix(suffix)
            w.setValue(float(st.get(key, default)))
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, k=key: self._set(k, float(v) if k == "velocity" else int(v)))
            form.addRow(label, w)
        lay.addLayout(form)
        lay.addWidget(_help("Konvergo écrit un cas OpenFOAM complet (STL, blockMesh, snappyHexMesh, k-ω SST, "
                            "coefficients d'effort, coupe à mi-hauteur) et le calcule dans WSL si OpenFOAM y est "
                            "installé. Sinon, le cas reste prêt à lancer (./Allrun) sur un poste Linux."))
        run = QPushButton("Lancer le calcul (F9)")
        run.clicked.connect(self.run_requested)
        lay.addWidget(run)
        if result_text:
            res = QLabel(result_text)
            res.setWordWrap(True)
            res.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(res)
        lay.addStretch(1)
        self._loading = False

    def _set(self, key, value) -> None:
        self.study[key] = value
        self.changed.emit()

    def _mesh(self, key, value) -> None:
        self.study.setdefault("mesh", {})[key] = value
        self.changed.emit()

    def _row(self, ld: dict) -> None:
        from konvergo.gui.proofs import format_inputs

        r = self.table.rowCount()
        self.table.insertRow(r)
        kind = QComboBox()
        kind.addItems(list(self.LOAD_KINDS[self.study.get("type", "statique")]))
        kind.setCurrentText(ld.get("kind", ""))
        kind.currentTextChanged.connect(lambda _t: self._sync())
        self.table.setCellWidget(r, 0, kind)
        target = QComboBox()
        target.setEditable(True)
        target.addItems(list(self.TARGETS))
        target.setCurrentText(ld.get("target", "xmin"))
        target.currentTextChanged.connect(lambda _t: self._sync())
        self.table.setCellWidget(r, 1, target)
        self.table.setItem(r, 2, QTableWidgetItem(format_inputs(ld.get("values", {}))))

    def _sync(self) -> None:
        from konvergo.gui.proofs import parse_inputs

        if self._loading:
            return
        loads = []
        for r in range(self.table.rowCount()):
            try:
                values = parse_inputs(self.table.item(r, 2).text() if self.table.item(r, 2) else "")
            except ValueError:
                continue
            loads.append({"kind": self.table.cellWidget(r, 0).currentText(),
                          "target": self.table.cellWidget(r, 1).currentText().strip(),
                          "values": {k: v for k, v in values.items() if isinstance(v, float)}})
        self.study["loads"] = loads
        self.changed.emit()

    def _add(self) -> None:
        kinds = list(self.LOAD_KINDS[self.study.get("type", "statique")])
        defaults = {"encastrement": {}, "force": {"fz": -1000.0}, "pression": {"p": 1.0}, "temperature": {"T": 80.0},
                    "convection": {"h": 15.0, "T_inf": 20.0}, "flux": {"q": 1000.0}}
        kind = kinds[min(len(self.study.get("loads", [])), len(kinds) - 1)]
        ld = {"kind": kind, "target": "xmax", "values": defaults[kind]}
        self.study.setdefault("loads", []).append(ld)
        self._loading = True
        self._row(ld)
        self._loading = False
        self.changed.emit()

    def _remove(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            self.table.removeRow(r)
        if rows:
            self._sync()


class MechanismEditor(QWidget):
    changed = Signal()
    play = Signal()
    record = Signal()
    export_csv = Signal()

    def __init__(self, mech: dict, info: str = "", parent=None):
        from konvergo.motion import MECHANISMS

        super().__init__(parent)
        self.mech = mech
        spec = MECHANISMS[mech.get("type", "bielle-manivelle")]
        lay = QVBoxLayout(self)
        lay.addWidget(_title(spec["label"]))
        lay.addWidget(_help(spec["help"]))
        form = QFormLayout()
        name = QLineEdit(mech.get("name", spec["label"]))
        name.textChanged.connect(self._set_name)
        form.addRow("Nom", name)
        params = mech.setdefault("params", dict(spec["params"]))
        for key, default in spec["params"].items():
            w = QDoubleSpinBox()
            w.setRange(-10000 if key == "e" else 0.01, 100000)
            w.setDecimals(2)
            w.setSuffix(" tr/min" if key == "rpm" else " mm")
            w.setKeyboardTracking(False)
            w.setValue(float(params.get(key, default)))
            w.valueChanged.connect(lambda v, k=key: self._set(k, float(v)))
            form.addRow(key, w)
        lay.addLayout(form)
        row = QHBoxLayout()
        for text, sig in (("Lecture / pause", self.play), ("Vidéo GIF…", self.record), ("Export CSV…", self.export_csv)):
            b = QPushButton(text)
            b.clicked.connect(sig)
            row.addWidget(b)
        lay.addLayout(row)
        if info:
            lab = QLabel(info)
            lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(lab)
        lay.addStretch(1)

    def _set_name(self, t: str) -> None:
        self.mech["name"] = t
        self.changed.emit()

    def _set(self, key: str, value: float) -> None:
        self.mech.setdefault("params", {})[key] = value
        self.changed.emit()


class StudioEditor(QWidget):
    """Réglages du studio photo."""

    changed = Signal()
    shoot = Signal()

    RESOLUTIONS = {"1280 × 720": (1280, 720), "1920 × 1080 (Full HD)": (1920, 1080),
                   "2560 × 1440": (2560, 1440), "3840 × 2160 (4K)": (3840, 2160), "2000 × 2000 (carré)": (2000, 2000)}

    def __init__(self, settings: dict, parent=None):
        from konvergo.gui.viewer3d import MATERIAL_COLORS, STUDIO_BACKGROUNDS

        super().__init__(parent)
        self.settings = settings
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Studio photo"))
        lay.addWidget(_help("Oriente la vue à la souris (ou avec les vues standard), règle l'apparence, puis prends "
                            "la photo. Elle reprend ce qu'affiche la vue : modèle, résultat de simulation ou mécanisme."))
        form = QFormLayout()
        for key, label, items in (("appearance", "Apparence", list(MATERIAL_COLORS)),
                                  ("background", "Fond", list(STUDIO_BACKGROUNDS)),
                                  ("resolution", "Résolution", list(self.RESOLUTIONS))):
            box = QComboBox()
            box.addItems(items)
            box.setCurrentText(settings.get(key, items[0]))
            box.currentTextChanged.connect(lambda t, k=key: self._set(k, t))
            form.addRow(label, box)
        edges = QCheckBox("Afficher les arêtes")
        edges.setChecked(bool(settings.get("edges", True)))
        edges.toggled.connect(lambda b: self._set("edges", bool(b)))
        form.addRow("", edges)
        lay.addLayout(form)
        shoot = QPushButton("Prendre la photo…")
        shoot.clicked.connect(self.shoot)
        lay.addWidget(shoot)
        lay.addStretch(1)

    def _set(self, key, value) -> None:
        self.settings[key] = value
        self.changed.emit()
