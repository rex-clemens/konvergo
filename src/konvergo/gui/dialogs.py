"""Boîtes de dialogue : nouveau projet, nouveau matériau."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from konvergo.library import Library
from konvergo.paths import user_dir
from konvergo.project import Project
from konvergo.turning.part import Stock, TurnedPart


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower() or "projet"


def default_projects_dir() -> Path:
    return Path.home() / "Documents" / "Konvergo"


def _spin(value, lo, hi, decimals=2, suffix=""):
    b = QDoubleSpinBox()
    b.setRange(lo, hi)
    b.setDecimals(decimals)
    b.setValue(value)
    b.setSuffix(suffix)
    return b


class NewProjectDialog(QDialog):
    """Nouveau projet : choix du modèle (tournage ou modeleur), nom, emplacement, matière."""

    def __init__(self, library: Library, parent=None):
        from PySide6.QtCore import QSize, Qt
        from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem, QStackedWidget

        from konvergo.gui.icons import icon
        from konvergo.project import KINDS

        super().__init__(parent)
        self.setWindowTitle("Nouveau")
        self.setMinimumSize(640, 420)
        self.project: Project | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Modèles :"))
        self.templates = QListWidget()
        self.templates.setViewMode(QListView.IconMode)
        self.templates.setIconSize(QSize(48, 48))
        self.templates.setGridSize(QSize(190, 92))
        self.templates.setMovement(QListView.Static)
        self.templates.setMaximumHeight(110)
        self.descriptions = {
            "turning": "Pièce de révolution : tronçons, gorges, perçage axial, filetage. "
                       "Gamme, temps, coûts et programme ISO contrôlé.",
            "part": "Pièce quelconque : paramètres, blocs, extrusions d'esquisse, révolutions, perçages, "
                    "congés, chanfreins, import STEP. Masse, brut estimé, preuves.",
        }
        for kind, label in KINDS.items():
            it = QListWidgetItem(icon("turning" if kind == "turning" else "part"), label)
            it.setData(Qt.UserRole, kind)
            it.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.templates.addItem(it)
        self.templates.setCurrentRow(0)
        lay.addWidget(self.templates)
        self.desc = QLabel()
        self.desc.setWordWrap(True)
        lay.addWidget(self.desc)

        form = QFormLayout()
        self.name = QLineEdit("Pièce1")
        self.location = QLineEdit(str(default_projects_dir()))
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.location, 1)
        rl.addWidget(browse)
        self.folder_preview = QLabel()
        self.material = QComboBox()
        for key, mat in sorted(library.materials.items()):
            self.material.addItem(mat.get("name", key), key)
        self.material.setCurrentIndex(max(self.material.findData("C45"), 0))
        self.machine = QComboBox()
        for key, mach in sorted(library.machines.items()):
            self.machine.addItem(mach.get("name", key), key)
        self.stock_d = _spin(40, 1, 500, suffix=" mm")
        self.stock_l = _spin(120, 1, 2000, suffix=" mm")
        form.addRow("Nom :", self.name)
        form.addRow("Emplacement :", row)
        form.addRow("Dossier créé :", self.folder_preview)
        form.addRow("Matière :", self.material)
        self.turning_box = QGroupBox("Tournage")
        tf = QFormLayout(self.turning_box)
        tf.addRow("Machine :", self.machine)
        tf.addRow("Brut, diamètre :", self.stock_d)
        tf.addRow("Brut, longueur :", self.stock_l)
        lay.addLayout(form)
        lay.addWidget(self.turning_box)
        lay.addStretch(1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Créer")
        buttons.button(QDialogButtonBox.Cancel).setText("Annuler")
        buttons.accepted.connect(self._create)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.name.textChanged.connect(self._preview)
        self.location.textChanged.connect(self._preview)
        self.templates.currentItemChanged.connect(lambda *_: self._kind_changed())
        self._preview()
        self._kind_changed()

    def kind(self) -> str:
        from PySide6.QtCore import Qt

        it = self.templates.currentItem()
        return it.data(Qt.UserRole) if it else "turning"

    def _kind_changed(self) -> None:
        self.desc.setText(self.descriptions[self.kind()])
        self.turning_box.setVisible(self.kind() == "turning")

    def target(self) -> Path:
        return Path(self.location.text().strip()) / slugify(self.name.text())

    def _preview(self) -> None:
        self.folder_preview.setText(str(self.target()))

    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Emplacement", self.location.text())
        if folder:
            self.location.setText(folder)

    def _create(self) -> None:
        from konvergo.model.document import PartModel

        target = self.target()
        if target.exists() and any(target.iterdir()):
            QMessageBox.warning(self, "Konvergo", f"Le dossier {target} existe déjà et n'est pas vide.")
            return
        kind = self.kind()
        project = Project(
            name=self.name.text().strip() or "Pièce1",
            material=self.material.currentData(),
            machine=self.machine.currentData(),
            stock=Stock(self.stock_d.value(), self.stock_l.value(), 1.0) if kind == "turning" else Stock(0, 0, 0),
            part=TurnedPart([], parting_off=True),
            quantity=1,
            kind=kind,
            model=PartModel() if kind == "part" else None,
        )
        try:
            project.save(target)
        except OSError as exc:
            QMessageBox.warning(self, "Konvergo", f"Impossible de créer le projet : {exc}")
            return
        self.project = project
        self.accept()


def material_to_toml(key: str, m: dict) -> str:
    def q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    t = m["turning"]
    return (
        f"\n[{key}]\n"
        f"name = {q(m['name'])}\n"
        f"density = {m['density']:g}\nprice_per_kg = {m['price_per_kg']:g}\n"
        f"E = {m['E']:g}\nRe = {m['Re']:g}\nkc = {m['kc']:g}\n"
        f"turning.rough = {{ vc = {t['rough']['vc']:g}, f = {t['rough']['f']:g}, ap = {t['rough']['ap']:g} }}\n"
        f"turning.finish = {{ vc = {t['finish']['vc']:g}, f = {t['finish']['f']:g}, "
        f"allowance_x = {t['finish']['allowance_x']:g}, allowance_z = {t['finish']['allowance_z']:g} }}\n"
        f"turning.parting = {{ vc = {t['parting']['vc']:g}, f = {t['parting']['f']:g} }}\n"
    )


class MaterialDialog(QDialog):
    """Ajoute un matériau à la bibliothèque personnelle (%APPDATA%\\Konvergo\\library\\materials.toml)."""

    def __init__(self, library: Library, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nouveau matériau (bibliothèque personnelle)")
        self.library = library
        self.key: str | None = None
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.key_edit = QLineEdit("MonAcier")
        self.name = QLineEdit("Mon acier")
        self.density = _spin(7850, 100, 25000, 0, " kg/m³")
        self.price = _spin(2.5, 0, 1000, 2, " €/kg")
        self.E = _spin(210000, 100, 1e6, 0, " MPa")
        self.Re = _spin(300, 1, 5000, 0, " MPa")
        self.kc = _spin(2000, 100, 10000, 0, " N/mm²")
        form.addRow("Identifiant (sans espace)", self.key_edit)
        form.addRow("Nom affiché", self.name)
        form.addRow("Masse volumique", self.density)
        form.addRow("Prix", self.price)
        form.addRow("Module d'Young E", self.E)
        form.addRow("Limite élastique Re", self.Re)
        form.addRow("Effort spécifique kc", self.kc)
        lay.addLayout(form)

        cut = QGroupBox("Conditions de coupe en tournage (outil carbure)")
        cf = QFormLayout(cut)
        self.r_vc, self.r_f, self.r_ap = _spin(200, 1, 2000, 0, " m/min"), _spin(0.25, 0.01, 2, 3, " mm/tr"), _spin(2, 0.1, 10, 2, " mm")
        self.f_vc, self.f_f = _spin(250, 1, 2000, 0, " m/min"), _spin(0.1, 0.01, 1, 3, " mm/tr")
        self.p_vc, self.p_f = _spin(100, 1, 1000, 0, " m/min"), _spin(0.05, 0.005, 0.5, 3, " mm/tr")
        cf.addRow("Ébauche : Vc", self.r_vc)
        cf.addRow("Ébauche : f", self.r_f)
        cf.addRow("Ébauche : ap", self.r_ap)
        cf.addRow("Finition : Vc", self.f_vc)
        cf.addRow("Finition : f", self.f_f)
        cf.addRow("Tronçonnage : Vc", self.p_vc)
        cf.addRow("Tronçonnage : f", self.p_f)
        lay.addWidget(cut)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Ajouter à ma bibliothèque")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def material(self) -> dict:
        return {
            "name": self.name.text().strip() or self.key_edit.text().strip(),
            "density": self.density.value(), "price_per_kg": self.price.value(),
            "E": self.E.value(), "Re": self.Re.value(), "kc": self.kc.value(),
            "turning": {
                "rough": {"vc": self.r_vc.value(), "f": self.r_f.value(), "ap": self.r_ap.value()},
                "finish": {"vc": self.f_vc.value(), "f": self.f_f.value(), "allowance_x": 0.25, "allowance_z": 0.10},
                "parting": {"vc": self.p_vc.value(), "f": self.p_f.value()},
            },
        }

    def _save(self) -> None:
        key = self.key_edit.text().strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", key):
            QMessageBox.warning(self, "Konvergo", "Identifiant : lettres, chiffres, - ou _ uniquement.")
            return
        path = user_dir() / "library" / "materials.toml"
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        if re.search(rf"^\[{re.escape(key)}\]\s*$", existing, flags=re.M):
            QMessageBox.warning(self, "Konvergo", f"« {key} » existe déjà dans ta bibliothèque ({path}).")
            return
        if key in self.library.materials:
            ok = QMessageBox.question(self, "Konvergo",
                                      f"« {key} » existe dans la bibliothèque intégrée. Le remplacer par ta version ?")
            if ok != QMessageBox.Yes:
                return
        path.parent.mkdir(parents=True, exist_ok=True)
        header = "" if existing else "# Ma bibliothèque de matériaux Konvergo (modifiable à la main)\n"
        path.write_text(existing + header + material_to_toml(key, self.material()), encoding="utf-8")
        self.key = key
        self.accept()


class VersionsDialog(QDialog):
    """Historique des versions : liste, différences avec l'état actuel, restauration."""

    def __init__(self, project: Project, parent=None):
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter

        from konvergo.versions import list_versions

        super().__init__(parent)
        self.setWindowTitle(f"Historique des versions — {project.name}")
        self.resize(900, 560)
        self.project = project
        self.restored: Project | None = None
        lay = QVBoxLayout(self)
        split = QSplitter()
        self.list = QListWidget()
        for v in list_versions(project):
            it = QListWidgetItem(f"{v.date.replace('T', ' ')}   {v.message}")
            it.setData(256, v)  # Qt.UserRole
            self.list.addItem(it)
        self.diff = QPlainTextEdit()
        self.diff.setReadOnly(True)
        self.diff.setFont(QFont("Consolas", 9))
        split.addWidget(self.list)
        split.addWidget(self.diff)
        split.setSizes([360, 540])
        lay.addWidget(split, 1)
        if self.list.count() == 0:
            self.diff.setPlainText("Aucune version pour l'instant : Fichier > Enregistrer une version (Ctrl+Alt+S).")
        self.list.currentItemChanged.connect(self._show)
        buttons = QDialogButtonBox()
        restore = buttons.addButton("Restaurer cette version", QDialogButtonBox.ActionRole)
        restore.clicked.connect(self._restore)
        buttons.addButton("Fermer", QDialogButtonBox.RejectRole).clicked.connect(self.reject)
        lay.addWidget(buttons)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _version(self):
        it = self.list.currentItem()
        return it.data(256) if it else None

    def _show(self, *_):
        from konvergo.versions import diff

        v = self._version()
        if v is not None:
            self.diff.setPlainText(diff(self.project, v))

    def _restore(self) -> None:
        from konvergo.versions import restore

        v = self._version()
        if v is None:
            return
        if QMessageBox.question(self, "Konvergo", f"Restaurer la version du {v.date.replace('T', ' ')} ?\n"
                                "L'état actuel sera d'abord gardé comme version.") != QMessageBox.Yes:
            return
        self.restored = restore(self.project, v)
        self.accept()



class PacksDialog(QDialog):
    """Gestionnaire de packs : installés et disponibles, installation, activation, suppression."""

    def __init__(self, parent=None):
        from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget

        super().__init__(parent)
        self.setWindowTitle("Packs Konvergo")
        self.resize(860, 460)
        self.changed = False
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Les packs ajoutent des matériaux, des formules, des normes, des extensions ou des outils. "
                             "Le cœur de Konvergo reste léger ; on n'installe que ce dont on a besoin."))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Pack", "Version", "État", "Contenu", "Identifiant"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, slot in (("Installer / mettre à jour", self._download), ("Installer depuis un fichier…", self._from_file),
                           ("Activer / désactiver", self._toggle), ("Désinstaller", self._remove)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Fermer")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.status = QLabel()
        lay.addWidget(self.status)
        self._fill()

    def _fill(self) -> None:
        from PySide6.QtWidgets import QTableWidgetItem

        from konvergo import packs

        inst = {p.id: p for p in packs.installed()}
        rows = list(inst.values()) + [p for p in packs.catalog() if p.id not in inst]
        cat = {p.id: p for p in packs.catalog()}
        self.table.setRowCount(len(rows))
        for r, p in enumerate(rows):
            if p.id in inst:
                state = "activé" if p.enabled else "désactivé"
                newer = cat.get(p.id)
                if newer and newer.version != p.version:
                    state += f" (mise à jour {newer.version})"
            else:
                state = f"disponible ({p.size_mb:.1f} Mo)"
            for c, val in enumerate([p.name, p.version, state, ", ".join(p.provides), p.id]):
                self.table.setItem(r, c, QTableWidgetItem(val))

    def _selected_id(self):
        r = self.table.currentRow()
        return self.table.item(r, 4).text() if r >= 0 and self.table.item(r, 4) else None

    def _run(self, fn, ok_msg) -> None:
        from PySide6.QtWidgets import QApplication

        from konvergo.packs import PackError

        QApplication.setOverrideCursor(Qt.BusyCursor)
        try:
            fn()
            self.changed = True
            self.status.setText(ok_msg)
        except (PackError, OSError) as exc:
            QMessageBox.warning(self, "Packs", str(exc))
        finally:
            QApplication.restoreOverrideCursor()
        self._fill()

    def _download(self) -> None:
        from konvergo import packs

        pid = self._selected_id()
        entry = next((p for p in packs.catalog() if p.id == pid), None)
        if entry is None:
            QMessageBox.information(self, "Packs", "Choisis un pack du catalogue.")
            return
        self._run(lambda: packs.download(entry), f"« {entry.name} » installé (empreinte SHA-256 vérifiée).")

    def _from_file(self) -> None:
        from konvergo import packs

        path, _ = QFileDialog.getOpenFileName(self, "Installer un pack", "", "Pack Konvergo (*.kvpack)")
        if path:
            self._run(lambda: packs.install_file(Path(path)), "Pack installé depuis le fichier.")

    def _toggle(self) -> None:
        from konvergo import packs

        pid = self._selected_id()
        inst = {p.id: p for p in packs.installed()}
        if pid in inst:
            self._run(lambda: packs.set_enabled(pid, not inst[pid].enabled), "État du pack modifié.")

    def _remove(self) -> None:
        from konvergo import packs

        pid = self._selected_id()
        if pid and QMessageBox.question(self, "Packs", f"Désinstaller « {pid} » ?") == QMessageBox.Yes:
            self._run(lambda: packs.uninstall(pid), "Pack désinstallé.")
