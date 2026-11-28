"""Fenêtre principale de Konvergo."""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QFont, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
    QToolBar, QVBoxLayout, QWidget,
)

from konvergo import __version__
from konvergo.gui.profile_view import ProfileView
from konvergo.gui.theme import STYLESHEET
from konvergo.paths import data_dir, user_dir
from konvergo.pipeline import BuildResult, build
from konvergo.project import Project, ProjectError
from konvergo.session import Session
from konvergo.turning.part import Section, Stock, TurnedPart
from konvergo.turning.planner import PlanError

EXAMPLE = data_dir() / "examples" / "arbre-etage"


def _spin(value: float, lo: float, hi: float, decimals: int = 2, suffix: str = " mm") -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setValue(value)
    box.setSuffix(suffix)
    return box


class MainWindow(QMainWindow):
    def __init__(self, session: Session, project_path: Path | None = None):
        super().__init__()
        self.session = session
        self.result: BuildResult | None = None
        self.setWindowTitle("Konvergo")
        self.setWindowIcon(QIcon(str(data_dir() / "branding" / "app-icon.png")))
        self.resize(1280, 800)

        self._build_toolbar()
        self._build_ui()
        self.statusBar().showMessage(f"Konvergo {__version__}")

        if project_path:
            self.load_project(Project.load(project_path))
        else:
            example = Project.load(EXAMPLE)
            example.path = None  # copie non enregistrée : on ne modifie jamais l'exemple installé
            self.load_project(example)

    # --- construction de l'interface ---------------------------------------
    def _build_toolbar(self) -> None:
        tb = QToolBar("Principal")
        tb.setMovable(False)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(data_dir() / "branding" / "marque-64.png")).scaledToHeight(26, Qt.SmoothTransformation))
        logo.setContentsMargins(6, 0, 10, 0)
        tb.addWidget(logo)
        actions = [
            ("Nouveau", QKeySequence.New, self.new_project),
            ("Ouvrir…", QKeySequence.Open, self.open_project),
            ("Enregistrer", QKeySequence.Save, self.save_project),
            ("Enregistrer sous…", QKeySequence.SaveAs, self.save_project_as),
            ("Calculer", QKeySequence("F5"), lambda: self.compute()),
            ("Dossier des résultats", None, self.open_out_dir),
            ("À propos", None, self.about),
        ]
        for label, shortcut, slot in actions:
            act = QAction(label, self)
            if shortcut:
                act.setShortcut(shortcut)
            act.triggered.connect(slot)
            tb.addAction(act)
        self.addToolBar(tb)

    def _build_ui(self) -> None:
        lib = self.session.library

        # Panneau de gauche : paramètres du projet
        left = QWidget()
        lv = QVBoxLayout(left)

        g_proj = QGroupBox("Projet")
        f = QFormLayout(g_proj)
        self.name_edit = QLineEdit()
        self.material_box = QComboBox()
        for key, mat in sorted(lib.materials.items()):
            self.material_box.addItem(mat.get("name", key), key)
        self.machine_box = QComboBox()
        for key, mach in sorted(lib.machines.items()):
            self.machine_box.addItem(mach.get("name", key), key)
        self.post_box = QComboBox()
        for key, post in self.session.registry.postprocessors.items():
            self.post_box.addItem(post.name, key)
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 1_000_000)
        f.addRow("Nom", self.name_edit)
        f.addRow("Matière", self.material_box)
        f.addRow("Machine", self.machine_box)
        f.addRow("Commande", self.post_box)
        f.addRow("Quantité", self.qty_spin)
        lv.addWidget(g_proj)

        g_stock = QGroupBox("Brut (barre)")
        f = QFormLayout(g_stock)
        self.stock_d = _spin(40, 1, 500)
        self.stock_l = _spin(120, 1, 2000)
        self.stock_face = _spin(1, 0, 20)
        f.addRow("Diamètre", self.stock_d)
        f.addRow("Longueur", self.stock_l)
        f.addRow("Surépaisseur de face", self.stock_face)
        lv.addWidget(g_stock)

        g_part = QGroupBox("Pièce : tronçons de droite (Z0) à gauche")
        pv = QVBoxLayout(g_part)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Ø (mm)", "Longueur", "Chanfrein", "Tolérance"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        pv.addWidget(self.table)
        row = QHBoxLayout()
        add = QPushButton("+ Tronçon")
        add.clicked.connect(self.add_section)
        rem = QPushButton("− Supprimer")
        rem.clicked.connect(self.remove_section)
        row.addWidget(add)
        row.addWidget(rem)
        pv.addLayout(row)
        self.parting = QCheckBox("Tronçonner la pièce en fin de cycle")
        pv.addWidget(self.parting)
        lv.addWidget(g_part, 1)

        go = QPushButton("Calculer  (F5)")
        go.setObjectName("primary")
        go.clicked.connect(lambda: self.compute())
        lv.addWidget(go)

        # Centre : vue + onglets
        self.view = ProfileView()
        self.tabs = QTabWidget()
        self.gamme_table = QTableWidget(0, 7)
        self.gamme_table.setHorizontalHeaderLabels(["Phase", "Opération", "Outil", "N (tr/min)", "f (mm/tr)", "Vc (m/min)", "Temps (min)"])
        self.gamme_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.gamme_table.verticalHeader().setVisible(False)
        self.gamme_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.program_text = QPlainTextEdit()
        self.program_text.setReadOnly(True)
        self.program_text.setFont(QFont("Consolas", 10))
        self.summary = QTextBrowser()
        self.tabs.addTab(self.summary, "Synthèse")
        self.tabs.addTab(self.gamme_table, "Gamme")
        self.tabs.addTab(self.program_text, "Programme ISO")
        self.tabs.addTab(self._formula_tab(), "Formules")
        self.tabs.addTab(self._plugins_tab(), "Extensions")

        center = QSplitter(Qt.Vertical)
        center.addWidget(self.view)
        center.addWidget(self.tabs)
        center.setSizes([420, 360])

        split = QSplitter(Qt.Horizontal)
        split.addWidget(left)
        split.addWidget(center)
        split.setSizes([380, 900])
        self.setCentralWidget(split)

    def _formula_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.formula_box = QComboBox()
        for fm in self.session.formulas.all():
            self.formula_box.addItem(f"{fm.domain} · {fm.name}", fm.id)
        self.formula_box.currentIndexChanged.connect(self._formula_selected)
        lay.addWidget(self.formula_box)
        self.formula_info = QLabel()
        self.formula_info.setWordWrap(True)
        self.formula_info.setTextFormat(Qt.RichText)
        lay.addWidget(self.formula_info)
        self.formula_form = QFormLayout()
        lay.addLayout(self.formula_form)
        btn = QPushButton("Évaluer")
        btn.clicked.connect(self._formula_eval)
        self.formula_result = QLabel()
        self.formula_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row = QHBoxLayout()
        row.addWidget(btn)
        row.addWidget(self.formula_result, 1)
        lay.addLayout(row)
        lay.addStretch(1)
        self.formula_inputs: dict[str, QLineEdit] = {}
        self._formula_selected()
        return w

    def _plugins_tab(self) -> QWidget:
        text = QTextBrowser()
        rows = []
        for p in self.session.registry.plugins:
            state = "chargée" if p.loaded else f"<b>désactivée</b> : {html.escape(p.error)}"
            rows.append(f"<li><b>{html.escape(p.name)}</b> {html.escape(p.version)} — {state}<br><small>{html.escape(p.source)}</small></li>")
        text.setHtml(
            f"<p>Dossier des extensions : <code>{html.escape(str(user_dir() / 'plugins'))}</code></p><ul>{''.join(rows)}</ul>"
            f"<p>Post-processeurs : {', '.join(self.session.registry.postprocessors)}</p>"
        )
        return text

    # --- formules -----------------------------------------------------------
    def _formula_selected(self) -> None:
        fm = self.session.formulas.get(self.formula_box.currentData())
        while self.formula_form.rowCount():
            self.formula_form.removeRow(0)
        self.formula_inputs = {}
        for v in fm.inputs:
            edit = QLineEdit()
            edit.setPlaceholderText(v.unit)
            if fm.tests:
                edit.setText(f"{fm.tests[0]['inputs'].get(v.symbol, '')}")
            self.formula_inputs[v.symbol] = edit
            self.formula_form.addRow(f"{v.symbol} [{v.unit}] — {v.description}", edit)
        self.formula_info.setText(
            f"<b>{html.escape(fm.result.symbol)} = {html.escape(fm.expression)}</b> [{html.escape(fm.result.unit)}]<br>"
            f"{html.escape(fm.description)}<br><small>Référence : {html.escape(fm.reference)}</small>"
        )
        self.formula_result.clear()

    def _formula_eval(self) -> None:
        fm = self.session.formulas.get(self.formula_box.currentData())
        try:
            values = {k: float(e.text().replace(",", ".")) for k, e in self.formula_inputs.items()}
            self.formula_result.setText(f"<b>{fm.result.symbol} = {fm.evaluate(**values):.6g} {fm.result.unit}</b>")
        except Exception as exc:  # saisie invalide : message, pas de plantage
            self.formula_result.setText(f"<span style='color:#B00020'>{html.escape(str(exc))}</span>")

    # --- projet <-> formulaire ----------------------------------------------
    def load_project(self, project: Project) -> None:
        self.project = project
        self.name_edit.setText(project.name)
        self._select(self.material_box, project.material)
        self._select(self.machine_box, project.machine)
        self._select(self.post_box, project.postprocessor)
        self.qty_spin.setValue(project.quantity)
        self.stock_d.setValue(project.stock.diameter)
        self.stock_l.setValue(project.stock.length)
        self.stock_face.setValue(project.stock.face_allowance)
        self.table.setRowCount(0)
        for s in project.part.sections:
            self._append_row(s)
        self.parting.setChecked(project.part.parting_off)
        self._update_title()
        self.compute()

    @staticmethod
    def _select(box: QComboBox, key: str) -> None:
        idx = box.findData(key)
        if idx >= 0:
            box.setCurrentIndex(idx)

    def _append_row(self, s: Section) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, val in enumerate([f"{s.diameter:g}", f"{s.length:g}", f"{s.chamfer:g}", s.tolerance or ""]):
            self.table.setItem(r, c, QTableWidgetItem(val))

    def add_section(self) -> None:
        last_d = 20.0
        if self.table.rowCount():
            try:
                last_d = float(self.table.item(self.table.rowCount() - 1, 0).text().replace(",", ".")) + 5
            except (AttributeError, ValueError):
                pass
        self._append_row(Section(last_d, 10, 0.5))

    def remove_section(self) -> None:
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows or [self.table.rowCount() - 1]:
            if r >= 0:
                self.table.removeRow(r)

    def form_to_project(self) -> Project:
        sections = []
        for r in range(self.table.rowCount()):
            def cell(c: int) -> str:
                item = self.table.item(r, c)
                return item.text().strip().replace(",", ".") if item else ""
            try:
                sections.append(Section(float(cell(0)), float(cell(1)), float(cell(2) or 0), cell(3) or None))
            except ValueError as exc:
                raise ProjectError(f"Tronçon {r + 1} : valeur non numérique ({exc}).") from exc
        p = self.project
        p.name = self.name_edit.text().strip() or "Sans nom"
        p.material = self.material_box.currentData()
        p.machine = self.machine_box.currentData()
        p.postprocessor = self.post_box.currentData()
        p.quantity = self.qty_spin.value()
        p.stock = Stock(self.stock_d.value(), self.stock_l.value(), self.stock_face.value())
        p.part = TurnedPart(sections, self.parting.isChecked())
        return p

    # --- actions -------------------------------------------------------------
    def compute(self, write: bool = False) -> None:
        try:
            project = self.form_to_project()
            self.result = build(project, self.session, write=write and project.path is not None, with_cad=write)
        except PlanError as exc:
            self._show_errors(exc.errors)
            return
        except ProjectError as exc:
            self._show_errors([str(exc)])
            return
        r = self.result
        self.view.set_plan(r.plan)
        self.program_text.setPlainText(r.program)
        self._fill_gamme(r)
        self.summary.setHtml(self._summary_html(r))
        state = "Programme contrôlé : OK" if r.simulation.ok else "Programme contrôlé : ERREURS"
        self.statusBar().showMessage(f"{state}  ·  cycle {r.plan.costs['cycle_min']:.2f} min  ·  "
                                     f"coût unitaire {r.plan.costs['unit_cost']:.2f} €")

    def _show_errors(self, errors: list[str]) -> None:
        self.result = None
        self.view.set_message("Le projet n'est pas usinable tel quel :\n\n" + "\n".join(f"• {e}" for e in errors))
        self.summary.setHtml("<h3 style='color:#B00020'>À corriger</h3><ul>"
                             + "".join(f"<li>{html.escape(e)}</li>" for e in errors) + "</ul>")
        self.program_text.clear()
        self.gamme_table.setRowCount(0)
        self.tabs.setCurrentWidget(self.summary)
        self.statusBar().showMessage("Projet à corriger")

    def _fill_gamme(self, r: BuildResult) -> None:
        ops = r.plan.operations
        self.gamme_table.setRowCount(len(ops))
        for i, op in enumerate(ops):
            vals = [op.phase, op.name, op.tool_id, op.rpm, f"{op.feed:g}", f"{op.vc:.0f}", f"{op.time_min:.2f}"]
            for c, v in enumerate(vals):
                self.gamme_table.setItem(i, c, QTableWidgetItem(str(v)))

    def _summary_html(self, r: BuildResult) -> str:
        c = r.plan.costs
        e = html.escape
        parts = [
            f"<h3>{e(self.project.name)}</h3>",
            f"<p><b>Temps de cycle</b> {c['cycle_min']:.2f} min &nbsp; <b>Coût unitaire</b> {c['unit_cost']:.2f} € "
            f"(machine {c['machine_cost']:.2f} €, matière {c['material_cost']:.2f} €) &nbsp; "
            f"<b>Série</b> {self.project.quantity} pièces : {c['batch_cost']:.2f} €</p>",
            f"<p>Masse pièce finie {c['part_mass_kg']:.3f} kg ; brut {c['stock_mass_kg']:.3f} kg. "
            f"Rugosité théorique en finition Rt ≈ {r.plan.finish_roughness_um:.1f} µm.</p>",
            "<h4>Contrôle du programme</h4><ul>",
            *[f"<li style='color:#1B7F3B'>✓ {e(x)}</li>" for x in r.simulation.checks],
            *[f"<li style='color:#B00020'>✗ {e(x)}</li>" for x in r.simulation.errors],
            "</ul>",
        ]
        if r.calculations:
            parts.append("<h4>Calculs de bureau d'études</h4><ul>")
            for calc in r.calculations:
                val = "—" if calc.value is None else f"{calc.value:.4g} {e(calc.unit)}"
                color = "#1B7F3B" if calc.ok else "#B00020"
                verdict = "OK" if calc.ok else f"non conforme : {e(calc.message)}"
                parts.append(f"<li>{e(calc.label)} : <b>{val}</b> <span style='color:{color}'>{verdict}</span></li>")
            parts.append("</ul>")
        if r.plan.warnings:
            parts.append("<h4>Points d'attention</h4><ul>" + "".join(f"<li>{e(w)}</li>" for w in r.plan.warnings) + "</ul>")
        if self.project.path is None:
            parts.append("<p><i>Projet non enregistré : « Enregistrer » écrit le STEP, la gamme et le programme dans le dossier du projet.</i></p>")
        elif r.files:
            parts.append("<p>Fichiers : " + ", ".join(e(str(p.name)) for p in r.files.values()) + "</p>")
        parts.append("<p><small>Estimation : conditions de coupe et programme à valider par une personne qualifiée, "
                     "et à simuler sur la commande avant usinage.</small></p>")
        return "".join(parts)

    def _update_title(self) -> None:
        where = str(self.project.path) if self.project.path else "non enregistré"
        self.setWindowTitle(f"Konvergo · {self.project.name} ({where})")

    def new_project(self) -> None:
        example = Project.load(EXAMPLE)
        example.path = None
        example.name = "Nouveau projet"
        self.load_project(example)

    def open_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Ouvrir un dossier de projet Konvergo")
        if not folder:
            return
        try:
            self.load_project(Project.load(folder))
        except ProjectError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))

    def save_project(self) -> None:
        if self.project.path is None:
            self.save_project_as()
            return
        try:
            self.form_to_project().save()
        except ProjectError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))
            return
        self.compute(write=True)
        self._update_title()

    def save_project_as(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choisir (ou créer) le dossier du projet")
        if not folder:
            return
        self.project.path = Path(folder)
        self.save_project()

    def open_out_dir(self) -> None:
        if self.project.path is None:
            QMessageBox.information(self, "Konvergo", "Enregistre d'abord le projet.")
            return
        out = self.project.out_dir
        out.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out)))

    def about(self) -> None:
        QMessageBox.about(
            self, "À propos de Konvergo",
            f"<h3>Konvergo {__version__}</h3><p>De l'idée à la fabrication dans un seul projet.</p>"
            "<p>Logiciel libre sous licence MPL-2.0. Noyau géométrique OpenCASCADE (via build123d / OCP), "
            "interface Qt (PySide6).</p><p>Les résultats sont des estimations à valider avant usage industriel.</p>",
        )


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Konvergo")
    app.setOrganizationName("Konvergo")
    app.setStyleSheet(STYLESHEET)
    app.setWindowIcon(QIcon(str(data_dir() / "branding" / "app-icon.png")))
    session = Session.create()
    path = Path(argv[0]) if argv else None
    win = MainWindow(session, path)
    win.show()
    if os.environ.get("KONVERGO_SCREENSHOT"):  # capture d'écran automatique (tests, documentation)
        app.processEvents()
        win.grab().save(os.environ["KONVERGO_SCREENSHOT"])
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
