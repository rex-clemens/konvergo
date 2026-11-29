"""Fenêtre principale de Konvergo, organisée comme un logiciel de CAO Windows.

    ┌ Menus : Fichier · Édition · Affichage · Insertion · Outils · Aide ─────────┐
    │ Barres d'outils : Standard · Insertion · Vues                                │
    ├──────────────┬───────────────────────────────────────────┬─────────────────┤
    │ Arbre de     │ Zone graphique (Modèle 3D · Usinage)      │ Propriétés      │
    │ construction │                                           │                 │
    ├──────────────┴───────────────────────────────────────────┴─────────────────┤
    │ Sortie : Messages · Synthèse · Preuves · Gamme · Programme ISO · Formules    │
    └ Barre d'état ────────────────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import copy
import html
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QFont, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDockWidget, QFileDialog, QFormLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QToolBar, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget, QHBoxLayout,
)

from konvergo import __version__
from konvergo.gui.dialogs import MaterialDialog, NewProjectDialog
from konvergo.gui.icons import FEATURE_ICONS, icon
from konvergo.gui.profile_view import ProfileView
from konvergo.gui.proofs import ProofsEditor
from konvergo.gui.properties import (
    FabricationEditor, FeatureEditor, InfoPanel, MechanismEditor, ParamsEditor, RecordEditor, StudioEditor, StudyEditor,
)
from konvergo.gui.viewer3d import MATERIAL_COLORS, Viewer3D, save_rgba
from konvergo.library import Library
from konvergo.model.document import Feature
from konvergo.model.features import FEATURE_TYPES, bounding_box
from konvergo.paths import data_dir, user_dir
from konvergo.pipeline import build, build_part
from konvergo.project import KINDS, Project, ProjectError
from konvergo.session import Session
from konvergo.turning.part import AxialHole, Groove, Section, Thread
from konvergo.turning.planner import PlanError

EXAMPLES = {"arbre-etage": "Arbre étagé (tournage)", "axe-filete": "Axe fileté, percé, gorge (tournage)",
            "platine": "Platine de fixation (modeleur 3D)",
            "salle-serveurs": "Salle de serveurs : refroidissement des baies (laboratoire)"}
MAX_RECENT = 8
WORKBENCHES = [("conception", "Conception", "design"), ("methodes", "Méthodes", "gamme"),
               ("maillage", "Maillage", "mesh"), ("simulation", "Simulation", "sim"),
               ("mouvement", "Mouvement", "motion"), ("studio", "Studio", "studio")]
FIELDS = {"Von Mises": ("vm", "MPa"), "Déplacement": ("umag", "mm"), "Température": ("T", "°C"),
          "Vitesse (fluide)": ("vitesse", "m/s"), "Pression (fluide)": ("pression", "Pa")}
LABELS = {
    "deplacement_max_mm": "Déplacement maximal (mm)", "von_mises_max_MPa": "Von Mises maximal (MPa)",
    "von_mises_p99_MPa": "Von Mises p99, hors pics (MPa)", "coefficient_securite": "Coefficient de sécurité (Re / σmax)",
    "T_min_C": "Température mini (°C)", "T_max_C": "Température maxi (°C)", "chaleur_evacuee_W": "Chaleur évacuée (W)",
    "converge": "Maillage convergé", "taille_mm": "Taille (mm)", "elements": "Éléments",
    "reynolds": "Nombre de Reynolds", "vitesse_entree_m_s": "Vitesse d'entrée (m/s)", "vitesse_max_m_s": "Vitesse maxi (m/s)",
    "trainee_N_par_m": "Traînée (N par m de profondeur)", "coefficient_trainee": "Coefficient de traînée Cd",
    "h_moyen_W_m2K": "Coefficient d'échange h moyen (W/(m²·K))", "nusselt": "Nombre de Nusselt",
    "chaleur_W_par_m": "Chaleur cédée (W par m de profondeur)", "maillage": "Grille", "pas_de_temps": "Pas de temps",
    "fluide": "Fluide", "section_mm2": "Section de la pièce (mm²)", "coefficient_portance": "Coefficient de portance Cl",
    "trainee_N": "Traînée (N)", "portance_N": "Portance (N)", "iterations_solveur": "Itérations du solveur",
    "cas_openfoam": "Dossier du cas OpenFOAM", "hauteur_section_mm": "Hauteur de la coupe (mm)",
    "course_mm": "Course (mm)", "vitesse_max_m_s": "Vitesse maxi (m/s)", "acceleration_max_m_s2": "Accélération maxi (m/s²)",
    "obliquite_max_deg": "Obliquité maxi de la bielle (°)", "periode_s": "Période (s)",
    "debattement_balancier_deg": "Débattement du balancier (°)", "transmission_min_deg": "Angle de transmission mini (°)",
    "transmission_max_deg": "Angle de transmission maxi (°)", "grashof": "Type (Grashof)",
    "puissance_IT_kW_par_m": "Puissance informatique (kW par m de rangée)",
    "debit_serveurs_m3_s_par_m": "Débit aspiré par les serveurs (m³/s par m)",
    "debit_souffle_m3_s_par_m": "Débit soufflé (m³/s par m)", "vitesse_soufflage_m_s": "Vitesse au soufflage (m/s)",
    "T_soufflage_C": "Température de soufflage (°C)", "T_aspiration_max_C": "Aspiration des serveurs, maxi (°C)",
    "T_aspiration_moy_C": "Aspiration des serveurs, moyenne (°C)", "T_reprise_C": "Température de reprise (°C)",
    "RCI_HI_pct": "RCI haut (%, 100 = aucune surchauffe)", "RCI_LO_pct": "RCI bas (%, 100 = aucun surrefroidissement)",
    "RTI_pct": "RTI (%, 100 = idéal)", "bilan_energie_pct": "Écart du bilan d'énergie (%)",
    "T_air_max_C": "Air le plus chaud (°C)", "confinement": "Confinement", "temps_simule_s": "Temps simulé (s)",
    "puissance_air_kW_par_m": "Puissance évacuée par l'air (kW par m)",
    "puissance_liquide_kW_par_m": "Puissance évacuée par liquide (kW par m)",
    "debit_eau_L_min_par_m": "Débit d'eau du circuit liquide (L/min par m)",
    "T_chaleur_fatale_C": "Température de la chaleur fatale TWH (°C)", "classe_ashrae": "Classe ASHRAE",
}


def label(key: str) -> str:
    return LABELS.get(key, key)


def fmt_value(v) -> str:
    if isinstance(v, bool):
        return "oui" if v else "non"
    return f"{v:.4g}" if isinstance(v, float) else str(v)
ISO_COARSE = [(3, 0.5), (4, 0.7), (5, 0.8), (6, 1.0), (8, 1.25), (10, 1.5), (12, 1.75), (16, 2.0), (20, 2.5),
              (24, 3.0), (30, 3.5), (36, 4.0), (42, 4.5), (48, 5.0)]


def settings() -> QSettings:
    return QSettings("Konvergo", "Konvergo")


def recent_projects() -> list[str]:
    value = settings().value("recent", [])
    if isinstance(value, str):
        value = [value]
    return [p for p in (value or []) if (Path(p) / "konvergo.json").exists()]


def remember_project(path: Path) -> None:
    items = [str(path)] + [p for p in recent_projects() if Path(p) != Path(path)]
    settings().setValue("recent", items[:MAX_RECENT])


def fit_to_screen(win: QMainWindow) -> None:
    """La fenêtre ne doit jamais déborder de l'écran (mise à l'échelle Windows, changement d'écran…)."""
    screen = win.screen() or QApplication.primaryScreen()
    if screen is None or win.isMaximized():
        return
    area = screen.availableGeometry()
    frame = win.frameGeometry()
    w = min(frame.width(), area.width())
    h = min(frame.height(), area.height())
    x = min(max(frame.x(), area.x()), area.right() - w + 1)
    y = min(max(frame.y(), area.y()), area.bottom() - h + 1)
    if (w, h) != (frame.width(), frame.height()):
        win.resize(w - (frame.width() - win.width()), h - (frame.height() - win.height()))
    win.move(x, y)


class MainWindow(QMainWindow):
    def __init__(self, session: Session, project_path: Path | None = None):
        super().__init__()
        self.session = session
        self.project: Project | None = None
        self.result = None  # BuildResult (tournage) ou PartResult (modeleur)
        self.dirty = False
        self._selection: tuple | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self.refresh)
        self.workbench = "conception"
        self.sim_results: dict[int, Path] = {}  # étude → dossier de résultats
        self.mesh_preview: Path | None = None
        self.studio = {"appearance": "Acier", "background": "dégradé clair", "resolution": "1920 × 1080 (Full HD)",
                       "edges": True}
        self._proc: QProcess | None = None
        self._motion = None
        self._frame = 0
        self._anim = QTimer(self)
        self._anim.setInterval(30)
        self._anim.timeout.connect(self._anim_step)
        self._pick_editor = None
        import tempfile

        self._tmp = Path(tempfile.mkdtemp(prefix="konvergo-"))

        self.setWindowIcon(QIcon(str(data_dir() / "branding" / "app-icon.png")))
        self.resize(1480, 900)
        self.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowTabbedDocks)
        self._create_actions()
        self._create_central()
        self._create_docks()
        self._create_menus()
        self._create_toolbars()
        self.status_info = QLabel()
        self.statusBar().addPermanentWidget(self.status_info)
        self.statusBar().addPermanentWidget(QLabel("  mm  "))
        self._set_project(None)
        if project_path:
            self.open_path(Path(project_path))

    # =========================================================== actions et menus
    def _act(self, key: str, text: str, slot, shortcut=None, ico: str | None = None, tip: str = "",
             checkable: bool = False) -> QAction:
        a = QAction(text, self)
        if ico:
            a.setIcon(icon(ico))
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(f"{text.replace('&', '').replace('…', '')} — {tip}")
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        self.actions_[key] = a
        return a

    def _create_actions(self) -> None:
        self.actions_: dict[str, QAction] = {}
        A = self._act
        A("new", "&Nouveau…", self.new_project, QKeySequence.New, "std:SP_FileIcon", "Créer un projet")
        A("open", "&Ouvrir…", self.open_project, QKeySequence.Open, "std:SP_DialogOpenButton", "Ouvrir un dossier de projet")
        A("save", "&Enregistrer", self.save_project, QKeySequence.Save, "std:SP_DialogSaveButton",
          "Enregistrer le projet et écrire les résultats (STEP, gamme, programme)")
        A("saveas", "Enregistrer &sous…", self.save_project_as, QKeySequence.SaveAs)
        A("close", "&Fermer", self.close_project, QKeySequence.Close)
        A("import", "&Importer un fichier CAO…", self.import_step, "Ctrl+I", "import",
          "Ajouter une pièce STEP, IGES, BREP, STL (ou un .zip de fichiers CAO) au modèle")
        A("archive_open", "Ouvrir une &archive…", self.open_archive, None, "archive",
          "Ouvrir une archive de projet (.kvz) ou un .zip de fichiers CAO")
        A("archive_save", "Exporter l'archive du &projet (.kvz)…", self.export_archive, None, "archive",
          "Un seul fichier avec le projet, ses imports et son historique, pour l'envoyer ou le sauvegarder")
        A("export", "E&xporter en STEP…", self.export_step, None, None, "Exporter la pièce au format STEP")
        A("outdir", "Ouvrir le dossier des &résultats", self.open_out_dir)
        A("quit", "&Quitter", self.close, QKeySequence.Quit)

        A("delete", "&Supprimer", self.delete_selected, QKeySequence.Delete, "std:SP_DialogDiscardButton",
          "Supprimer l'élément sélectionné")
        A("up", "&Monter", lambda: self.move_selected(-1), "Ctrl+Up", "std:SP_ArrowUp", "Déplacer vers le haut")
        A("down", "&Descendre", lambda: self.move_selected(1), "Ctrl+Down", "std:SP_ArrowDown", "Déplacer vers le bas")
        A("suppress", "Supprimer &temporairement", self.toggle_suppress, "Ctrl+Shift+S", None,
          "Désactiver ou réactiver la fonction sélectionnée")
        A("rebuild", "&Reconstruire", lambda: self.refresh(), "F5", "std:SP_BrowserReload", "Recalculer tout le projet")

        A("iso", "&Isométrique", lambda: self.viewer.view_iso(), "Ctrl+0", "view_iso", "Vue isométrique")
        A("front", "&Face", lambda: self.viewer.view_front(), "Ctrl+1", "view_front", "Vue de face")
        A("top", "&Dessus", lambda: self.viewer.view_top(), "Ctrl+5", "view_top", "Vue de dessus")
        A("right", "D&roite", lambda: self.viewer.view_right(), "Ctrl+3", "view_right", "Vue de droite")
        A("fit", "&Ajuster", lambda: self.viewer.fit(), "F", "view_fit", "Ajuster la vue à la pièce")
        A("stock", "Afficher le &brut", lambda on: self.viewer.toggle_stock(on), None, "stock", "Brut transparent", True)
        A("edges", "Afficher les a&rêtes", lambda on: self.viewer.toggle_edges(on), None, None, "Arêtes", True)
        self.actions_["stock"].setChecked(True)
        self.actions_["edges"].setChecked(True)

        for key, ft in FEATURE_TYPES.items():
            A(f"feat:{key}", f"{ft.label}…" if key == "import_step" else ft.label,
              (lambda _=False, k=key: self.insert_feature(k)), None, FEATURE_ICONS.get(key), ft.help or ft.label)
        A("t:section", "&Tronçon", self.add_section, "Ctrl+T", "section", "Ajouter un tronçon (vers le mandrin)")
        A("t:groove", "&Gorge", self.add_groove, None, "groove", "Ajouter une gorge")
        A("t:hole", "&Perçage axial", self.add_hole, None, "drill", "Ajouter un perçage axial")
        A("t:thread", "&Filetage", self.add_thread, None, "thread", "Ajouter un filetage ISO")

        self.wb_group = QActionGroup(self)
        self.wb_group.setExclusive(True)
        for key, label, ico in WORKBENCHES:
            act = A(f"wb:{key}", label, (lambda _=False, k=key: self.set_workbench(k)), None, ico,
                    f"Atelier {label}", True)
            self.wb_group.addAction(act)
        self.actions_["wb:conception"].setChecked(True)
        A("study:statique", "Étude &statique", lambda: self.new_study("statique"), None, "sim",
          "Nouvelle étude statique (contraintes, déplacements)")
        A("study:thermique", "Étude &thermique", lambda: self.new_study("thermique"), None, "sim",
          "Nouvelle étude thermique (conduction, convection)")
        A("study:fluide", "Étude &fluide (CFD 2D)", lambda: self.new_study("fluide"), None, "cfd",
          "Écoulement autour de la pièce : vitesse, pression, coefficient d'échange h")
        A("study:salle", "Étude &salle de serveurs", lambda: self.new_study("salle"), None, "server",
          "Refroidissement d'une salle de serveurs : allées chaudes et froides, baies, soufflage, reprise")
        A("study:openfoam", "Étude fluide &3D (OpenFOAM)", lambda: self.new_study("openfoam"), None, "cfd",
          "Écoulement 3D turbulent autour de la pièce, calculé par OpenFOAM")
        A("packs", "&Packs…", self.show_packs, None, "archive", "Installer, activer ou retirer des packs")
        A("run", "&Calculer", self.run_selected_study, "F9", "run", "Lancer le calcul de l'étude sélectionnée")
        A("mesh_now", "&Mailler", self.mesh_now, None, "mesh", "Mailler la pièce (aperçu)")
        A("milling", "Gamme de &fraisage", self.run_milling, "F6", "gamme",
          "Calculer la gamme de fraisage, le programme ISO et le contrôler par simulation")
        A("mech:bielle-manivelle", "&Bielle-manivelle", lambda: self.new_mechanism("bielle-manivelle"), None, "motion",
          "Nouveau mécanisme bielle-manivelle")
        A("mech:quadrilatere", "&Quadrilatère articulé", lambda: self.new_mechanism("quadrilatere"), None, "motion",
          "Nouveau quadrilatère articulé")
        A("play", "&Lecture / pause", self.toggle_play, "Space", "play", "Animer le mécanisme")
        A("gif", "Enregistrer une &vidéo (GIF)…", self.record_gif, None, "record", "Enregistrer l'animation")
        A("photo", "Prendre une &photo…", self.take_photo, "Ctrl+Shift+P", "studio", "Photo haute définition de la vue")
        A("version_save", "Enregistrer une &version…", self.save_version, "Ctrl+Alt+S", "version",
          "Garder une version datée du projet, avec un message")
        A("versions", "&Historique des versions…", self.show_versions, None, "version")
        A("material", "Nouveau &matériau…", self.new_material, None, "material", "Ajouter un matériau à ta bibliothèque")
        A("userdir", "&Dossier de personnalisation", self.open_user_dir, None, "std:SP_DirOpenIcon",
          "Formules, bibliothèques et extensions personnelles")
        A("plugins", "&Extensions…", self.show_plugins)
        A("docs", "&Documentation", lambda: QDesktopServices.openUrl(QUrl("https://github.com/ashbornarise/Konvergo#documentation")))
        A("about", "À &propos de Konvergo", self.about)

    def _create_menus(self) -> None:
        mb = self.menuBar()
        a = self.actions_
        m = mb.addMenu("&Fichier")
        m.addActions([a["new"], a["open"]])
        self.recent_menu = m.addMenu("Fichiers &récents")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        ex = m.addMenu("E&xemples")
        for key, label in EXAMPLES.items():
            ex.addAction(label, lambda k=key: self.open_example(k))
        m.addSeparator()
        m.addActions([a["save"], a["saveas"], a["close"]])
        m.addSeparator()
        m.addActions([a["version_save"], a["versions"]])
        m.addSeparator()
        m.addActions([a["import"], a["export"], a["outdir"]])
        m.addSeparator()
        m.addActions([a["archive_open"], a["archive_save"]])
        m.addSeparator()
        m.addAction(a["quit"])

        m = mb.addMenu("&Édition")
        m.addActions([a["delete"], a["up"], a["down"], a["suppress"]])
        m.addSeparator()
        m.addAction(a["rebuild"])

        m = mb.addMenu("&Affichage")
        m.addActions([a["iso"], a["front"], a["top"], a["right"], a["fit"]])
        m.addSeparator()
        m.addActions([a["stock"], a["edges"]])
        m.addSeparator()
        for dock in (self.tree_dock, self.props_dock, self.output_dock):
            m.addAction(dock.toggleViewAction())

        m = mb.addMenu("&Insertion")
        self.part_menu_actions = [a[f"feat:{k}"] for k in FEATURE_TYPES]
        self.turning_menu_actions = [a["t:section"], a["t:groove"], a["t:hole"], a["t:thread"]]
        sub = m.addMenu(icon("part"), "Modeleur 3D")
        sub.addActions(self.part_menu_actions)
        sub = m.addMenu(icon("turning"), "Tournage")
        sub.addActions(self.turning_menu_actions)
        sub = m.addMenu(icon("sim"), "Simulation")
        sub.addActions([a["study:statique"], a["study:thermique"], a["study:fluide"], a["study:openfoam"],
                        a["study:salle"], a["run"]])
        sub = m.addMenu(icon("motion"), "Mouvement")
        sub.addActions([a["mech:bielle-manivelle"], a["mech:quadrilatere"], a["play"], a["gif"]])
        m = mb.addMenu("A&teliers")
        m.addActions([a[f"wb:{k}"] for k, _, _ in WORKBENCHES])

        m = mb.addMenu("&Outils")
        m.addActions([a["photo"], a["mesh_now"]])
        m.addSeparator()
        m.addActions([a["packs"], a["material"], a["userdir"], a["plugins"]])
        m = mb.addMenu("&Aide")
        m.addActions([a["docs"], a["about"]])

    def _create_toolbars(self) -> None:
        a = self.actions_
        tb = self.addToolBar("Standard")
        tb.setObjectName("tb_standard")
        tb.setIconSize(QSize(20, 20))
        tb.addActions([a["new"], a["open"], a["save"]])
        tb.addSeparator()
        tb.addActions([a["rebuild"], a["delete"], a["up"], a["down"]])

        wb = self.addToolBar("Ateliers")
        wb.setObjectName("tb_workbenches")
        wb.setIconSize(QSize(20, 20))
        wb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        wb.addActions([a[f"wb:{k}"] for k, _, _ in WORKBENCHES])
        self.field_box = QComboBox()
        self.field_box.addItems(list(FIELDS))
        self.field_box.currentTextChanged.connect(lambda _t: self._update_view())
        self.scale_box = QComboBox()
        self.scale_box.addItems(["Déformée ×0", "Déformée ×1", "Déformée ×auto"])
        self.scale_box.setCurrentIndex(2)
        self.scale_box.currentTextChanged.connect(lambda _t: self._update_view())

        self.addToolBarBreak()
        self.insert_tb = self.addToolBar("Insertion")
        self.insert_tb.setObjectName("tb_insert")
        self.insert_tb.setIconSize(QSize(24, 24))
        self.insert_tb.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)

        tb = self.addToolBar("Vues")
        tb.setObjectName("tb_views")
        tb.setIconSize(QSize(20, 20))
        tb.addActions([a["iso"], a["front"], a["top"], a["right"], a["fit"]])
        tb.addSeparator()
        tb.addAction(a["stock"])

    def _fill_insert_toolbar(self) -> None:
        self.insert_tb.clear()
        if self.project is None:
            return
        a = self.actions_
        wb = self.workbench
        if wb == "conception":
            self.insert_tb.addActions(self.part_menu_actions if self.project.kind == "part" else self.turning_menu_actions)
        elif wb == "methodes":
            if self.project.kind == "part":
                self.insert_tb.addAction(a["milling"])
            else:
                self.insert_tb.addActions([a["rebuild"], a["save"]])
        elif wb == "maillage":
            self.insert_tb.addAction(a["mesh_now"])
        elif wb == "simulation":
            self.insert_tb.addActions([a["study:statique"], a["study:thermique"], a["study:fluide"],
                                       a["study:openfoam"], a["study:salle"], a["run"]])
            self.insert_tb.addSeparator()
            self.insert_tb.addWidget(QLabel(" Champ : "))
            self.insert_tb.addWidget(self.field_box)
            self.insert_tb.addWidget(self.scale_box)
        elif wb == "mouvement":
            self.insert_tb.addActions([a["mech:bielle-manivelle"], a["mech:quadrilatere"], a["play"], a["gif"]])
        elif wb == "studio":
            self.insert_tb.addAction(a["photo"])
        self.insert_tb.adjustSize()
        self.insert_tb.updateGeometry()

    def _fill_recent(self) -> None:
        self.recent_menu.clear()
        items = recent_projects()
        if not items:
            act = self.recent_menu.addAction("(aucun)")
            act.setEnabled(False)
        for i, p in enumerate(items, start=1):
            self.recent_menu.addAction(f"&{i}  {p}", lambda path=p: self.open_path(Path(path)))

    # =========================================================== zone centrale et panneaux
    def _create_central(self) -> None:
        self.stack = QStackedWidget()
        empty = QLabel("Aucun document ouvert.\n\nFichier > Nouveau (Ctrl+N)   ·   Fichier > Ouvrir (Ctrl+O)   ·   "
                       "Fichier > Exemples")
        empty.setAlignment(Qt.AlignCenter)
        empty.setStyleSheet("color: palette(mid); background: palette(window);")
        self.stack.addWidget(empty)
        self.viewer = Viewer3D()
        self.profile = ProfileView()
        self.views = QTabWidget()
        self.views.setDocumentMode(True)
        self.views.setTabPosition(QTabWidget.South)
        self.views.addTab(self.viewer, "Modèle 3D")
        self.views.addTab(self.profile, "Usinage")
        self.stack.addWidget(self.views)
        self.setCentralWidget(self.stack)

    def _create_docks(self) -> None:
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIconSize(QSize(18, 18))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.currentItemChanged.connect(lambda cur, _prev: self._select(cur))
        self.tree_dock = QDockWidget("Arbre de construction", self)
        self.tree_dock.setObjectName("dock_tree")
        self.tree_dock.setWidget(self.tree)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.tree_dock)

        self.props_scroll = QScrollArea()
        self.props_scroll.setWidgetResizable(True)
        self.props_scroll.setMinimumWidth(320)
        self.props_dock = QDockWidget("Propriétés", self)
        self.props_dock.setObjectName("dock_props")
        self.props_dock.setWidget(self.props_scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, self.props_dock)

        self.out_tabs = QTabWidget()
        self.out_tabs.setDocumentMode(True)
        self.messages = QTreeWidget()
        self.messages.setHeaderLabels(["", "Description", "Élément"])
        self.messages.setRootIsDecorated(False)
        self.messages.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.messages.setColumnWidth(0, 28)
        self.summary = QTextBrowser()
        self.proofs = ProofsEditor(self.session.formulas)
        self.proofs.changed.connect(self._proofs_changed)
        self.gamme_table = QTableWidget(0, 7)
        self.gamme_table.setHorizontalHeaderLabels(["Phase", "Opération", "Outil", "N (tr/min)", "f (mm/tr)", "Vc (m/min)", "Temps (min)"])
        self.gamme_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.gamme_table.verticalHeader().setVisible(False)
        self.gamme_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.program_text = QPlainTextEdit()
        self.program_text.setReadOnly(True)
        self.program_text.setFont(QFont("Consolas", 10))
        self.out_tabs.addTab(self.messages, "Messages")
        self.out_tabs.addTab(self.summary, "Synthèse")
        self.out_tabs.addTab(self.proofs, "Preuves")
        self.out_tabs.addTab(self.gamme_table, "Gamme")
        self.out_tabs.addTab(self.program_text, "Programme ISO")
        self.out_tabs.addTab(self._formula_tab(), "Formules")
        self.sim_text = QTextBrowser()
        self.out_tabs.addTab(self.sim_text, "Résultats")
        self.plot_tab = QWidget()
        pl = QVBoxLayout(self.plot_tab)
        self.plot_choice = QComboBox()
        self.plot_choice.currentTextChanged.connect(lambda _t: self._draw_plot())
        pl.addWidget(self.plot_choice)
        try:
            import pyqtgraph as pg

            self.plot = pg.PlotWidget(background="w")
            self.plot.showGrid(x=True, y=True, alpha=0.3)
            self.plot.setLabel("bottom", "Angle de manivelle (°)")
            pl.addWidget(self.plot, 1)
        except Exception:
            self.plot = None
        self.out_tabs.addTab(self.plot_tab, "Courbes")
        self.output_dock = QDockWidget("Sortie", self)
        self.output_dock.setObjectName("dock_output")
        self.output_dock.setWidget(self.out_tabs)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.output_dock)
        self.resizeDocks([self.tree_dock, self.props_dock], [290, 360], Qt.Horizontal)
        self.resizeDocks([self.output_dock], [250], Qt.Vertical)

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
        lay.addWidget(self.formula_info)
        self.formula_form = QFormLayout()
        lay.addLayout(self.formula_form)
        row = QHBoxLayout()
        btn = QPushButton("Évaluer")
        btn.clicked.connect(self._formula_eval)
        self.formula_result = QLabel()
        self.formula_result.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(btn)
        row.addWidget(self.formula_result, 1)
        lay.addLayout(row)
        lay.addStretch(1)
        self.formula_inputs: dict[str, QLineEdit] = {}
        self._formula_selected()
        return w

    def _formula_selected(self) -> None:
        fm = self.session.formulas.get(self.formula_box.currentData())
        while self.formula_form.rowCount():
            self.formula_form.removeRow(0)
        self.formula_inputs = {}
        for v in fm.inputs:
            edit = QLineEdit(f"{fm.tests[0]['inputs'].get(v.symbol, '')}" if fm.tests else "")
            edit.setPlaceholderText(v.unit)
            self.formula_inputs[v.symbol] = edit
            self.formula_form.addRow(f"{v.symbol} [{v.unit}]  {v.description}", edit)
        self.formula_info.setText(f"{fm.result.symbol} = {fm.expression}   [{fm.result.unit}]\n{fm.description}\n"
                                  f"Référence : {fm.reference}")
        self.formula_result.clear()

    def _formula_eval(self) -> None:
        fm = self.session.formulas.get(self.formula_box.currentData())
        try:
            values = {k: float(e.text().replace(",", ".")) for k, e in self.formula_inputs.items()}
            self.formula_result.setText(f"{fm.result.symbol} = {fm.evaluate(**values):.6g} {fm.result.unit}")
        except Exception as exc:  # saisie invalide : message, pas de plantage
            self.formula_result.setText(f"Erreur : {exc}")

    # =========================================================== état du projet
    def _set_project(self, project: Project | None) -> None:
        self._anim.stop()
        self.sim_results, self.mesh_preview, self._motion = {}, None, None
        if project is not None and project.path is not None:
            for i in range(len(project.studies)):  # résultats déjà calculés lors d'une session précédente
                folder = project.out_dir / "simulation" / f"etude-{i + 1}"
                if (folder / "resultat.json").exists():
                    self.sim_results[i] = folder
        self.project = project
        self.result = None
        self.dirty = False
        self._selection = None
        has = project is not None
        self.stack.setCurrentIndex(1 if has else 0)
        for key in ("save", "saveas", "close", "export", "outdir", "delete", "up", "down", "suppress", "rebuild",
                    "iso", "front", "top", "right", "fit", "stock", "edges"):
            self.actions_[key].setEnabled(has)
        is_part = has and project.kind == "part"
        self.actions_["import"].setEnabled(is_part)
        for act in self.part_menu_actions:
            act.setEnabled(is_part)
        for act in self.turning_menu_actions:
            act.setEnabled(has and not is_part)
        self.actions_["milling"].setEnabled(is_part)
        self.mill_result = None
        for key in ("study:statique", "study:thermique", "study:fluide", "study:openfoam", "study:salle", "run", "mesh_now", "mech:bielle-manivelle", "mech:quadrilatere",
                    "play", "gif", "photo", "version_save", "versions"):
            self.actions_[key].setEnabled(has)
        for key, _, _ in WORKBENCHES:
            self.actions_[f"wb:{key}"].setEnabled(has)
        self.views.setTabVisible(1, has and not is_part)
        for dock in (self.tree_dock, self.props_dock, self.output_dock):
            dock.setEnabled(has)
        self._fill_insert_toolbar()
        self.tree.clear()
        self.props_scroll.setWidget(QWidget())
        self.messages.clear()
        self.summary.clear()
        self.program_text.clear()
        self.gamme_table.setRowCount(0)
        if has:
            self.proofs.set_calculations(project.calculations)
            self._rebuild_tree()
            self.refresh(reframe=True)
        else:
            self.proofs.set_calculations([])
            self.viewer.clear()
            self.status_info.clear()
            self.statusBar().showMessage("Prêt")
        self._update_title()

    def _update_title(self) -> None:
        if self.project is None:
            self.setWindowTitle("Konvergo")
            return
        where = str(self.project.path) if self.project.path else "non enregistré"
        self.setWindowTitle(f"{self.project.name}{' *' if self.dirty else ''} — {where} — Konvergo")

    def mark_dirty(self) -> None:
        self.dirty = True
        self._update_title()
        self._timer.start()

    def _proofs_changed(self) -> None:
        if self.project is None:
            return
        try:
            self.project.calculations = self.proofs.calculations()
        except ValueError as exc:
            self.statusBar().showMessage(str(exc), 5000)
            return
        self.mark_dirty()

    # =========================================================== arbre de construction
    def _item(self, parent, text: str, ico: str, key: tuple | None) -> QTreeWidgetItem:
        it = QTreeWidgetItem(parent, [text])
        it.setIcon(0, icon(ico))
        it.setData(0, Qt.UserRole, key)
        return it

    def _rebuild_tree(self) -> None:
        p = self.project
        keep = self._selection
        self.tree.blockSignals(True)
        self.tree.clear()
        root = self._item(self.tree, p.name, "turning" if p.kind == "turning" else "part", ("project",))
        self._item(root, "Fabrication", "material", ("fab",))
        if p.kind == "turning":
            self._item(root, f"Brut  Ø{p.stock.diameter:g} × {p.stock.length:g}", "stock", ("stock",))
            sec = self._item(root, "Tronçons", "std:SP_DirIcon", ("folder", "sections"))
            for i, s in enumerate(p.part.sections):
                tol = f" {s.tolerance}" if s.tolerance else ""
                self._item(sec, f"Tronçon {i + 1}  Ø{s.diameter:g}{tol} × {s.length:g}", "section", ("section", i))
            gro = self._item(root, "Gorges", "std:SP_DirIcon", ("folder", "grooves"))
            for i, g in enumerate(p.part.grooves):
                self._item(gro, f"Gorge {i + 1}  à {g.z:g} · l {g.width:g} · Ø{g.diameter:g}", "groove", ("groove", i))
            hol = self._item(root, "Perçage axial", "std:SP_DirIcon", ("folder", "holes"))
            for i, h in enumerate(p.part.holes):
                self._item(hol, f"Perçage Ø{h.diameter:g} × {h.depth:g}", "drill", ("hole", i))
            thr = self._item(root, "Filetages", "std:SP_DirIcon", ("folder", "threads"))
            for i, t in enumerate(p.part.threads):
                d = p.part.sections[t.section - 1].diameter if 1 <= t.section <= len(p.part.sections) else 0
                self._item(thr, f"M{d:g}×{t.pitch:g}  sur tronçon {t.section}, l {t.length:g}", "thread", ("thread", i))
            self.gamme_item = self._item(root, "Gamme d'usinage", "gamme", ("gamme",))
        else:
            self._item(root, "Paramètres", "params", ("params",))
            for i, f in enumerate(p.model.features):
                self._item(root, f.name, FEATURE_ICONS.get(f.type, "part"), ("feature", i))
        st = self._item(root, "Études de simulation", "sim", ("folder", "studies"))
        for i, study in enumerate(p.studies):
            done = " ✓" if i in self.sim_results else ""
            self._item(st, f"{study.get('name', f'Étude {i + 1}')}{done}", "sim", ("study", i))
        me = self._item(root, "Mécanismes", "motion", ("folder", "mechanisms"))
        for i, mech in enumerate(p.mechanisms):
            self._item(me, mech.get("name", f"Mécanisme {i + 1}"), "motion", ("mech", i))
        self.tree.expandAll()
        self.tree.blockSignals(False)
        self._refresh_tree_status()
        target = self._find_item(keep) if keep else None
        self.tree.setCurrentItem(target or root)

    def _find_item(self, key: tuple) -> QTreeWidgetItem | None:
        def walk(item):
            if item.data(0, Qt.UserRole) == key:
                return item
            for k in range(item.childCount()):
                hit = walk(item.child(k))
                if hit:
                    return hit
            return None

        for k in range(self.tree.topLevelItemCount()):
            hit = walk(self.tree.topLevelItem(k))
            if hit:
                return hit
        return None

    def _refresh_tree_status(self) -> None:
        """Icônes d'état des fonctions (erreur, désactivée) et opérations de la gamme."""
        if self.project is None:
            return
        if self.project.kind == "part":
            log = {s.index: s for s in self.result.model.log} if self.result is not None else {}
            for i, f in enumerate(self.project.model.features):
                it = self._find_item(("feature", i))
                if it is None:
                    continue
                st = log.get(i)
                it.setText(0, f.name)
                if f.suppressed:
                    it.setIcon(0, icon("suppressed"))
                    it.setForeground(0, Qt.gray)
                elif st is not None and not st.ok:
                    it.setIcon(0, icon("error"))
                    it.setToolTip(0, st.message)
                else:
                    it.setIcon(0, icon(FEATURE_ICONS.get(f.type, "part")))
                    it.setToolTip(0, "")
                    it.setForeground(0, self.tree.palette().text())
        else:
            gi = getattr(self, "gamme_item", None)
            if gi is not None:
                gi.takeChildren()
                plan = getattr(self.result, "plan", None)
                for op in (plan.operations if plan else []):
                    self._item(gi, f"{op.phase}  {op.name}  ({op.tool_id})", "gamme", ("op", op.phase))
                gi.setExpanded(True)

    def _select(self, item: QTreeWidgetItem | None) -> None:
        if item is None or self.project is None:
            return
        key = item.data(0, Qt.UserRole)
        self._selection = key
        p = self.project
        editor: QWidget
        kind = key[0] if key else ""
        if kind == "fab":
            editor = FabricationEditor(p, self.session, p.kind == "turning")
            editor.changed.connect(self._structure_changed_soft)
            editor.new_material.connect(self.new_material)
        elif kind == "stock":
            editor = RecordEditor("Brut (barre)", p.stock, [
                ("diameter", "Diamètre", "float", 1, 500, " mm"), ("length", "Longueur", "float", 1, 3000, " mm"),
                ("face_allowance", "Surépaisseur de face", "float", 0, 20, " mm")])
            editor.changed.connect(self._structure_changed_soft)
        elif kind == "section":
            editor = RecordEditor(f"Tronçon {key[1] + 1}", p.part.sections[key[1]], [
                ("diameter", "Diamètre", "float", 0.1, 500, " mm"), ("length", "Longueur", "float", 0.1, 2000, " mm"),
                ("chamfer", "Chanfrein à 45° (arête droite)", "float", 0, 20, " mm"),
                ("tolerance", "Tolérance ISO", "tol", 0, 0, "")],
                "Les tronçons vont de la face Z0 (à droite) vers le mandrin, diamètres croissants.")
            editor.changed.connect(self._structure_changed_soft)
        elif kind == "groove":
            editor = RecordEditor(f"Gorge {key[1] + 1}", p.part.grooves[key[1]], [
                ("z", "Position du flanc droit (depuis Z0)", "float", 0, 2000, " mm"),
                ("width", "Largeur", "float", 0.1, 100, " mm"), ("diameter", "Diamètre de fond", "float", 0.1, 500, " mm")],
                "Usinée par plongées successives avec l'outil à gorge (largeur ≥ largeur d'outil).")
            editor.changed.connect(self._structure_changed_soft)
        elif kind == "hole":
            editor = RecordEditor("Perçage axial", p.part.holes[key[1]], [
                ("diameter", "Diamètre", "float", 0.5, 200, " mm"), ("depth", "Profondeur cylindrique", "float", 0.1, 1000, " mm"),
                ("tip_angle", "Angle de pointe du foret", "float", 60, 180, " °")],
                "Percé depuis la face Z0, sur l'axe, avec débourrages.")
            editor.changed.connect(self._structure_changed_soft)
        elif kind == "thread":
            editor = RecordEditor(f"Filetage {key[1] + 1}", p.part.threads[key[1]], [
                ("section", "Tronçon n°", "int", 1, 99, ""), ("pitch", "Pas ISO", "float", 0.2, 10, " mm"),
                ("length", "Longueur filetée", "float", 0.5, 1000, " mm")],
                "Filetage extérieur ISO métrique, cycle G76 (à vérifier sur la commande).")
            editor.changed.connect(self._structure_changed_soft)
        elif kind == "params":
            values = self.result.model.params if self.result is not None else {}
            err = "; ".join(self.result.model.errors) if self.result is not None else ""
            editor = ParamsEditor(p.model, values, err)
            editor.changed.connect(self.mark_dirty)
        elif kind == "study":
            editor = StudyEditor(p.studies[key[1]], self._study_text(key[1]))
            editor.changed.connect(self._study_edited)
            editor.run_requested.connect(self.run_selected_study)
            if self.workbench not in ("simulation", "maillage"):
                self.set_workbench("simulation", from_selection=True)
            self.out_tabs.setCurrentWidget(self.sim_text)
            if key[1] in self.sim_results:
                self.sim_text.setHtml(f"<h3>{html.escape(p.studies[key[1]].get('name', ''))}</h3>"
                                      + self._study_text(key[1]) + self._convergence_html(self.sim_results[key[1]]))
            else:
                self.sim_text.setHtml("<i>Étude pas encore calculée : Calculer (F9).</i>")
            self._update_view()
        elif kind == "mech":
            info = self._mech_info(key[1])
            editor = MechanismEditor(p.mechanisms[key[1]], info)
            editor.changed.connect(self._mech_edited)
            editor.play.connect(self.toggle_play)
            editor.record.connect(self.record_gif)
            editor.export_csv.connect(self.export_csv)
            if self.workbench != "mouvement":
                self.set_workbench("mouvement", from_selection=True)
            self.out_tabs.setCurrentWidget(self.plot_tab)
            self._load_motion(key[1])
        elif kind == "feature":
            feat = p.model.features[key[1]]
            status = ""
            if self.result is not None:
                st = next((s for s in self.result.model.log if s.index == key[1]), None)
                if st is not None and not st.ok:
                    status = f"Erreur : {st.message}"
            env = self.result.model.params if self.result is not None else {}
            editor = FeatureEditor(feat, FEATURE_TYPES[feat.type], status, env=env)
            editor.changed.connect(self._feature_edited)
            editor.pick_requested.connect(lambda on, ed=editor, idx=key[1]: self._pick_edges(on, ed, idx))
        elif kind == "op":
            plan = getattr(self.result, "plan", None)
            op = next((o for o in plan.operations if o.phase == key[1]), None) if plan else None
            text = "" if op is None else (
                f"Outil : {html.escape(op.tool.get('name', op.tool_id))}<br>N = {op.rpm} tr/min · f = {op.feed:g} mm/tr · "
                f"Vc = {op.vc:.0f} m/min<br>Temps : {op.time_min:.2f} min<br><br>" + "<br>".join(html.escape(n) for n in op.notes))
            editor = InfoPanel(f"Phase {key[1]}", text)
        elif kind == "folder":
            helps = {"studies": ("Études de simulation", "Atelier Simulation : Étude statique ou Étude thermique, "
                                                         "puis Calculer (F9)."),
                     "mechanisms": ("Mécanismes", "Atelier Mouvement : Bielle-manivelle ou Quadrilatère articulé."),
                     "sections": ("Tronçons", "Insertion > Tournage > Tronçon (Ctrl+T)."),
                     "grooves": ("Gorges", "Insertion > Tournage > Gorge."),
                     "holes": ("Perçage axial", "Insertion > Tournage > Perçage axial (un seul pour l'instant)."),
                     "threads": ("Filetages", "Insertion > Tournage > Filetage.")}
            t, h = helps[key[1]]
            editor = InfoPanel(t, h)
        else:
            editor = InfoPanel(p.name, f"{KINDS[p.kind]}<br>{html.escape(str(p.path) if p.path else 'Non enregistré')}"
                                       f"<br><br>{html.escape(p.notes)}")
        if self.workbench == "studio" and kind in ("project", "fab", ""):
            editor = self._studio_editor()
        self.props_scroll.setWidget(editor)

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None or self.project is None:
            return
        self.tree.setCurrentItem(item)
        key = item.data(0, Qt.UserRole) or ("",)
        menu = QMenu(self)
        if key[0] == "folder" and key[1] in ("sections", "grooves", "holes", "threads"):
            add = {"sections": self.actions_["t:section"], "grooves": self.actions_["t:groove"],
                   "holes": self.actions_["t:hole"], "threads": self.actions_["t:thread"]}[key[1]]
            menu.addAction(add)
        if key[0] == "folder" and key[1] == "studies":
            menu.addActions([self.actions_["study:statique"], self.actions_["study:thermique"]])
        if key[0] == "folder" and key[1] == "mechanisms":
            menu.addActions([self.actions_["mech:bielle-manivelle"], self.actions_["mech:quadrilatere"]])
        if key[0] == "study":
            menu.addAction(self.actions_["run"])
        if key[0] in ("section", "groove", "hole", "thread", "feature", "study", "mech"):
            menu.addActions([self.actions_["up"], self.actions_["down"]] if key[0] in ("section", "feature") else [])
            if key[0] == "feature":
                menu.addAction(self.actions_["suppress"])
            menu.addSeparator()
            menu.addAction(self.actions_["delete"])
        if self.project.kind == "part" and key[0] in ("project", "feature", "params"):
            ins = menu.addMenu("Insérer")
            ins.addActions(self.part_menu_actions)
        if not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _structure_changed_soft(self) -> None:
        """Une valeur a changé : on rafraîchit les libellés de l'arbre et on relance le calcul."""
        self.mark_dirty()
        QTimer.singleShot(0, self._relabel_tree)

    def _relabel_tree(self) -> None:
        if self.project is None:
            return
        p = self.project
        for k in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(k).setText(0, p.name)
        if p.kind == "turning":
            it = self._find_item(("stock",))
            if it:
                it.setText(0, f"Brut  Ø{p.stock.diameter:g} × {p.stock.length:g}")
            for i, s in enumerate(p.part.sections):
                it = self._find_item(("section", i))
                if it:
                    tol = f" {s.tolerance}" if s.tolerance else ""
                    it.setText(0, f"Tronçon {i + 1}  Ø{s.diameter:g}{tol} × {s.length:g}")
            for i, g in enumerate(p.part.grooves):
                it = self._find_item(("groove", i))
                if it:
                    it.setText(0, f"Gorge {i + 1}  à {g.z:g} · l {g.width:g} · Ø{g.diameter:g}")
            for i, h in enumerate(p.part.holes):
                it = self._find_item(("hole", i))
                if it:
                    it.setText(0, f"Perçage Ø{h.diameter:g} × {h.depth:g}")

    def _feature_edited(self) -> None:
        self.mark_dirty()
        self._relabel_features()

    def _relabel_features(self) -> None:
        for i, f in enumerate(self.project.model.features):
            it = self._find_item(("feature", i))
            if it:
                it.setText(0, f.name)

    # =========================================================== édition
    def _after_structure_change(self, select: tuple | None) -> None:
        self._selection = select
        self.mark_dirty()
        self._rebuild_tree()

    def add_section(self) -> None:
        secs = self.project.part.sections
        d = min((secs[-1].diameter + 6) if secs else 20.0, self.project.stock.diameter)
        secs.append(Section(d, 20.0, 0.5))
        self._after_structure_change(("section", len(secs) - 1))

    def add_groove(self) -> None:
        part = self.project.part
        if not part.sections:
            QMessageBox.information(self, "Konvergo", "Ajoute d'abord un tronçon.")
            return
        # par défaut : gorge de dégagement en bout du premier tronçon (fin de filet)
        a, b = part.section_span(0)
        s = part.sections[0]
        width = 3.0
        part.grooves.append(Groove(round(max(b - width, a + s.chamfer), 2), width, round(s.diameter - 3, 2)))
        self._after_structure_change(("groove", len(part.grooves) - 1))

    def add_hole(self) -> None:
        part = self.project.part
        if part.holes:
            QMessageBox.information(self, "Konvergo", "Un seul perçage axial est géré pour l'instant.")
            return
        if not part.sections:
            QMessageBox.information(self, "Konvergo", "Ajoute d'abord un tronçon.")
            return
        d1 = part.sections[0].diameter - 2 * part.sections[0].chamfer
        part.holes.append(AxialHole(round(max(min(8.0, d1 - 6), 2.0), 1), round(min(15.0, part.total_length / 3), 1)))
        self._after_structure_change(("hole", 0))

    def add_thread(self) -> None:
        part = self.project.part
        if not part.sections:
            QMessageBox.information(self, "Konvergo", "Ajoute d'abord un tronçon.")
            return
        s = part.sections[0]
        pitch = min(ISO_COARSE, key=lambda dp: abs(dp[0] - s.diameter))[1]
        a, b = part.section_span(0)
        length = s.length - s.chamfer - 2
        relief = [g.z for g in part.grooves if a <= g.z < b]  # on s'arrête devant la gorge de dégagement
        if relief:
            length = min(relief) - a
        part.threads.append(Thread(1, pitch, round(max(length, 1), 1)))
        self._after_structure_change(("thread", len(part.threads) - 1))

    def insert_feature(self, key: str, params: dict | None = None) -> None:
        if self.project is None or self.project.kind != "part":
            return
        ft = FEATURE_TYPES[key]
        values = ft.defaults()
        shape = self.result.model.shape if self.result is not None else None
        if shape is not None and key in ("hole", "extrude"):
            x0, y0, z0, x1, y1, z1 = bounding_box(shape)
            if key == "hole":
                values["positions"] = f"{(x0 + x1) / 2:g},{(y0 + y1) / 2:g},{z1:g}"
            else:
                values["offset"] = f"{z1:g}"
        if params:
            values.update(params)
        feats = self.project.model.features
        n = sum(1 for f in feats if f.type == key) + 1
        feats.append(Feature(key, f"{ft.label} {n}", values))
        self._after_structure_change(("feature", len(feats) - 1))

    def _selected_key(self) -> tuple | None:
        it = self.tree.currentItem()
        return it.data(0, Qt.UserRole) if it else None

    def delete_selected(self) -> None:
        key = self._selected_key()
        if not key or self.project is None:
            return
        lists = self._lists()
        if key[0] not in lists:
            return
        lst = lists[key[0]]
        lst.pop(key[1])
        if key[0] == "study":
            self.sim_results = {(i if i < key[1] else i - 1): f for i, f in self.sim_results.items() if i != key[1]}
        self._after_structure_change(None)

    def move_selected(self, delta: int) -> None:
        key = self._selected_key()
        lists = self._lists()
        if not key or key[0] not in ("section", "feature"):
            return
        lst = lists[key[0]]
        i, j = key[1], key[1] + delta
        if 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            self._after_structure_change((key[0], j))

    def toggle_suppress(self) -> None:
        key = self._selected_key()
        if key and key[0] == "feature":
            f = self.project.model.features[key[1]]
            f.suppressed = not f.suppressed
            self.mark_dirty()
            self._refresh_tree_status()

    def _lists(self) -> dict:
        p = self.project
        common = {"study": p.studies, "mech": p.mechanisms}
        if p.kind == "part":
            return {"feature": p.model.features, **common}
        return {"section": p.part.sections, "groove": p.part.grooves, "hole": p.part.holes, "thread": p.part.threads,
                **common}

    # =========================================================== calcul
    def refresh(self, reframe: bool = False) -> None:
        self._timer.stop()
        p = self.project
        if p is None:
            return
        msgs: list[tuple[str, str, str]] = []
        if p.kind == "part":
            self.result = build_part(p, self.session, write=False)
            r = self.result
            if self.workbench in ("conception", "methodes", "studio") and self._pick_editor is None:
                self.viewer.set_shape(r.model.shape, reframe=reframe)
            for err in r.model.errors:
                msgs.append(("error", err, "Paramètres"))
            for st in r.model.log:
                if st.suppressed:
                    msgs.append(("suppressed", "Fonction désactivée", st.name))
                elif not st.ok:
                    msgs.append(("error", st.message, st.name))
            if not p.model.features:
                msgs.append(("warning", "Modèle vide : Insertion > Modeleur 3D > Bloc pour commencer.", p.name))
            self._fill_proofs_messages(r.calculations, msgs)
            self.summary.setHtml(self._part_summary(r))
            info = (f"Volume {r.model.volume_mm3 / 1000:.2f} cm³ · masse {r.mass_kg:.3f} kg"
                    if r.model.shape is not None else "Aucun solide")
            self.status_info.setText(info)
        else:
            if self.workbench in ("conception", "methodes", "studio"):
                self.viewer.set_turning(p.part, p.stock, reframe=reframe)
            self.result = None
            if not p.part.sections:
                msgs.append(("warning", "Pièce vide : Insertion > Tournage > Tronçon (Ctrl+T) pour commencer.", p.name))
                self.profile.set_message("Pièce vide.")
                self._clear_turning_outputs()
                self.status_info.setText("")
            else:
                try:
                    self.result = build(p, self.session, write=False, with_cad=False)
                except (PlanError, ProjectError) as exc:
                    errors = exc.errors if isinstance(exc, PlanError) else [str(exc)]
                    msgs += [("error", e, "Pièce") for e in errors]
                    self.profile.set_message("Le projet n'est pas usinable tel quel :\n\n" + "\n".join(f"• {e}" for e in errors))
                    self._clear_turning_outputs()
                    self.status_info.setText("À corriger")
                if self.result is not None:
                    r = self.result
                    self.profile.set_plan(r.plan)
                    self.program_text.setPlainText(r.program)
                    self._fill_gamme(r)
                    msgs += [("error", e, "Simulation") for e in r.simulation.errors]
                    msgs += [("warning", w, "Méthodes") for w in r.plan.warnings]
                    msgs += [("info", n, "Simulation") for n in r.simulation.notes]
                    msgs += [("ok", c, "Simulation") for c in r.simulation.checks]
                    self._fill_proofs_messages(r.calculations, msgs)
                    self.summary.setHtml(self._turning_summary(r))
                    c = r.plan.costs
                    self.status_info.setText(f"Cycle {c['cycle_min']:.2f} min · {c['unit_cost']:.2f} €/pièce · "
                                             f"{'programme OK' if r.simulation.ok else 'programme en ERREUR'}")
        self._fill_messages(msgs)
        self._refresh_tree_status()
        n_err = sum(1 for m in msgs if m[0] == "error")
        self.statusBar().showMessage("Prêt" if not n_err else f"{n_err} erreur(s) : voir Sortie > Messages")
        if self._selection and self._selection[0] in ("params", "feature", "op"):
            pass  # l'éditeur ouvert garde la saisie en cours ; l'état s'affiche dans l'arbre et les messages
        self._update_title()

    def _fill_proofs_messages(self, calcs, msgs) -> None:
        self.proofs.set_results(calcs)
        for c in calcs:
            if not c.ok:
                msgs.append(("error", f"Preuve non conforme : {c.message}", c.label))

    def _clear_turning_outputs(self) -> None:
        self.program_text.clear()
        self.gamme_table.setRowCount(0)
        self.proofs.set_results([])
        self.summary.clear()

    def _fill_messages(self, msgs) -> None:
        self.messages.clear()
        order = {"error": 0, "warning": 1, "info": 2, "suppressed": 3, "ok": 4}
        for level, text, source in sorted(msgs, key=lambda m: order.get(m[0], 9)):
            it = QTreeWidgetItem(self.messages, ["", text, source])
            it.setIcon(0, icon({"info": "std:SP_MessageBoxInformation"}.get(level, level)))
            it.setToolTip(1, text)

    def _fill_gamme(self, r) -> None:
        ops = r.plan.operations
        self.gamme_table.setRowCount(len(ops))
        for i, op in enumerate(ops):
            for c, v in enumerate([op.phase, op.name, op.tool_id, op.rpm, f"{op.feed:g}", f"{op.vc:.0f}", f"{op.time_min:.2f}"]):
                self.gamme_table.setItem(i, c, QTableWidgetItem(str(v)))

    @staticmethod
    def _table(rows: list[tuple[str, str]]) -> str:
        body = "".join(f"<tr><td style='padding:2px 14px 2px 0'>{html.escape(k)}</td><td><b>{v}</b></td></tr>" for k, v in rows)
        return f"<table cellspacing='0'>{body}</table>"

    def _proofs_html(self, calcs) -> str:
        if not calcs:
            return "<p>Aucune preuve : onglet « Preuves » pour en ajouter.</p>"
        rows = []
        for c in calcs:
            val = "—" if c.value is None else f"{c.value:.4g} {html.escape(c.unit)}"
            verdict = "<span style='color:#107C10'>conforme</span>" if c.ok else \
                f"<span style='color:#C42B1C'>non conforme ({html.escape(c.message)})</span>"
            rows.append((c.label, f"{val} — {verdict}"))
        return self._table(rows)

    def _turning_summary(self, r) -> str:
        c = r.plan.costs
        rows = [
            ("Matière", html.escape(r.plan.material.get("name", r.plan.material_id))),
            ("Temps de cycle", f"{c['cycle_min']:.2f} min ({r.plan.tool_changes} changements d'outil)"),
            ("Coût unitaire", f"{c['unit_cost']:.2f} € (machine {c['machine_cost']:.2f} €, matière {c['material_cost']:.2f} €)"),
            ("Série", f"{self.project.quantity} pièce(s) : {c['batch_cost']:.2f} €"),
            ("Masse pièce / brut", f"{c['part_mass_kg']:.3f} kg / {c['stock_mass_kg']:.3f} kg"),
            ("Rugosité théorique", f"Rt ≈ {r.plan.finish_roughness_um:.1f} µm"),
            ("Programme", "contrôlé, conforme" if r.simulation.ok else "<span style='color:#C42B1C'>en erreur</span>"),
        ]
        return f"<h3>{html.escape(self.project.name)}</h3>{self._table(rows)}<h4>Preuves</h4>{self._proofs_html(r.calculations)}"

    def _part_summary(self, r) -> str:
        m = r.model
        rows = [("Matière", html.escape(self.session.library.material(self.project.material).get("name", "")))]
        if m.shape is not None:
            x0, y0, z0, x1, y1, z1 = m.bbox
            rows += [
                ("Volume", f"{m.volume_mm3:.1f} mm³"),
                ("Masse", f"{r.mass_kg:.3f} kg"),
                ("Encombrement", f"{x1 - x0:.1f} × {y1 - y0:.1f} × {z1 - z0:.1f} mm"),
                ("Brut estimé (+3 mm/face)", f"{' × '.join(f'{v:g}' for v in r.stock_dims)} mm, {r.stock_mass_kg:.3f} kg, "
                                             f"{r.material_cost:.2f} €"),
            ]
        ok = sum(1 for s in m.log if s.ok and not s.suppressed)
        rows.append(("Fonctions", f"{ok} / {len(m.log)} reconstruites"))
        note = ("<p><i>Gamme et programme de fraisage : prévus dans une phase ultérieure (voir la feuille de route).</i></p>")
        return f"<h3>{html.escape(self.project.name)}</h3>{self._table(rows)}<h4>Preuves</h4>{self._proofs_html(r.calculations)}{note}"

    # =========================================================== ateliers
    def set_workbench(self, key: str, from_selection: bool = False) -> None:
        if self.project is None:
            return
        if key == "methodes" and self.project.kind == "part":
            self.statusBar().showMessage("Atelier Méthodes : gamme et programme disponibles pour les pièces de tournage "
                                         "(fraisage prévu dans une phase ultérieure).", 6000)
        if self._pick_editor is not None:
            self._pick_editor.pick_button.setChecked(False)
        self.workbench = key
        self.actions_[f"wb:{key}"].setChecked(True)
        if key != "mouvement":
            self._anim.stop()
        self._fill_insert_toolbar()
        tabs = {"methodes": self.gamme_table, "simulation": self.sim_text, "maillage": self.sim_text,
                "mouvement": self.plot_tab}
        if key in tabs:
            self.out_tabs.setCurrentWidget(tabs[key])
        self.views.setCurrentIndex(1 if key == "methodes" and self.project.kind == "turning" else 0)
        if not from_selection:
            target = {"simulation": ("folder", "studies"), "mouvement": ("folder", "mechanisms")}.get(key)
            if key == "simulation" and self.project.studies:
                target = ("study", 0)
            if key == "mouvement" and self.project.mechanisms:
                target = ("mech", 0)
            item = self._find_item(target) if target else None
            if item is not None:
                self.tree.setCurrentItem(item)
            elif key == "studio":
                self.props_scroll.setWidget(self._studio_editor())
            elif key == "maillage":
                self.props_scroll.setWidget(InfoPanel("Maillage", self._mesh_text()))
        self._update_view(reframe=True)

    def _update_view(self, reframe: bool = False) -> None:
        """Contenu de la zone graphique selon l'atelier."""
        p = self.project
        if p is None:
            return
        wb = self.workbench
        self.viewer.set_base_color(MATERIAL_COLORS.get(self.studio["appearance"], MATERIAL_COLORS["Acier"])
                                   if wb == "studio" else MATERIAL_COLORS["Acier"])
        self.viewer.show_edges = bool(self.studio["edges"]) if wb == "studio" else self.actions_["edges"].isChecked()
        lathe = p.kind == "turning"
        if wb == "maillage" and self.mesh_preview is not None:
            import numpy as np

            data = np.load(self.mesh_preview / "maillage.npz")
            self.viewer.set_mesh_skin(data["nodes"], data["tris"], lathe=lathe)
        elif wb == "simulation" and self._current_study() in self.sim_results and \
                (self.sim_results[self._current_study()] / "resultat_openfoam.npz").exists():
            import numpy as np

            data = np.load(self.sim_results[self._current_study()] / "resultat_openfoam.npz")
            self.viewer.set_points(data["points"], data["vitesse"], "Vitesse", "m/s")
            if reframe:
                self.viewer.view_top()
            return
        elif wb == "simulation" and self._current_study() in self.sim_results and \
                (self.sim_results[self._current_study()] / "resultat_cfd.npz").exists():
            import numpy as np

            from konvergo.cfd import grid_mesh

            data = np.load(self.sim_results[self._current_study()] / "resultat_cfd.npz")
            nodes, tris = grid_mesh(data["x"], data["y"], data["solid"])
            name = self.field_box.currentText()
            key = {"Pression (fluide)": "pression", "Température": "temperature"}.get(name, "vitesse")
            label, unit = {"pression": ("Pression", "Pa"), "temperature": ("Température", "°C"),
                           "vitesse": ("Vitesse", "m/s")}[key]
            self.viewer.set_field(nodes, tris, data[key].ravel(), label, unit, overlay=self._flow_overlay(data))
            if reframe:
                self.viewer.view_top()
            return
        elif wb == "simulation" and self._current_study() in self.sim_results:
            from konvergo.sim.study import load_result

            fields, meta = load_result(self.sim_results[self._current_study()])
            name = self.field_box.currentText()
            key, unit = FIELDS[name]
            if key not in fields:
                key, unit = ("T", "°C") if "T" in fields else ("vm", "MPa")
                name = "Température" if key == "T" else "Von Mises"
            disp = fields.get("u")
            scale = 0.0
            if disp is not None and self.scale_box.currentIndex() > 0:
                import numpy as np

                umax = float(np.abs(disp).max()) or 1.0
                ext = float(np.ptp(fields["nodes"], axis=0).max())
                scale = 1.0 if self.scale_box.currentIndex() == 1 else 0.08 * ext / umax
            self.viewer.set_field(fields["nodes"], fields["tris"], fields[key], name, unit, disp, scale, lathe=lathe)
        elif wb == "mouvement" and self._motion is not None:
            self.viewer.set_mechanism(self._motion, self._frame)
            if reframe:
                self.viewer.view_top()
            return
        elif lathe:
            self.viewer.set_turning(p.part, p.stock)
        else:
            shape = self.result.model.shape if self.result is not None else None
            self.viewer.set_shape(shape)
        if reframe:
            self.viewer.view_iso()

    # =========================================================== fraisage
    def run_milling(self) -> None:
        from konvergo.milling import DrillCycle, MillingError
        from konvergo.pipeline import build_milling

        if self.project is None or self.project.kind != "part":
            return
        if self.workbench != "methodes":
            self.set_workbench("methodes", from_selection=True)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        self.statusBar().showMessage("Gamme de fraisage : tranches, passes, programme, simulation…")
        QApplication.processEvents()
        try:
            res = build_milling(self.project, self.session, write=self.project.path is not None)
        except (MillingError, ProjectError, ValueError) as exc:
            QApplication.restoreOverrideCursor()
            self._fill_messages([("error", str(exc), "Fraisage")])
            self.statusBar().showMessage("Fraisage impossible : voir Sortie > Messages", 8000)
            return
        QApplication.restoreOverrideCursor()
        self.mill_result = res
        plan = res.plan
        self.gamme_table.setHorizontalHeaderLabels(["Phase", "Opération", "Outil", "N (tr/min)", "Vf (mm/min)",
                                                    "Vc (m/min)", "Temps (min)"])
        self.gamme_table.setRowCount(len(plan.operations))
        for i, op in enumerate(plan.operations):
            for c, v in enumerate([op.phase, op.name, op.tool_id, op.rpm, f"{op.feed:.0f}", f"{op.vc:.0f}", f"{op.time_min:.2f}"]):
                self.gamme_table.setItem(i, c, QTableWidgetItem(str(v)))
        self.program_text.setPlainText(res.program)
        sim = res.simulation
        msgs = [("error", e, "Simulation") for e in sim.errors] + [("warning", w, "Méthodes") for w in plan.warnings]
        msgs += [("info", n, "Simulation") for n in sim.notes] + [("ok", c, "Simulation") for c in sim.checks]
        self._fill_messages(msgs)
        import numpy as np

        paths, pos = [], None
        for op in plan.operations:
            for mv in op.moves:
                if isinstance(mv, DrillCycle):
                    for x, y in mv.points:
                        paths.append((np.array([[x, y, mv.r_plane], [x, y, mv.z_bottom]]), False))
                    continue
                p = (mv.x, mv.y, mv.z)
                if pos is not None:
                    paths.append((np.array([pos, p]), mv.rapid))
                pos = p
        self.viewer.set_shape(self.result.model.shape if self.result is not None else None)
        self.viewer.set_toolpaths(paths)
        c = plan.costs
        self.status_info.setText(f"Fraisage : cycle {c['cycle_min']:.1f} min · {c['unit_cost']:.2f} €/pièce · "
                                 f"{'programme OK' if sim.ok else 'programme en ERREUR'}")
        self.out_tabs.setCurrentWidget(self.messages)
        self.statusBar().showMessage("Gamme de fraisage calculée et contrôlée" if sim.ok else
                                     "Programme de fraisage en erreur : voir Messages", 8000)

    # =========================================================== simulation
    def _current_study(self) -> int | None:
        key = self._selected_key()
        if key and key[0] == "study":
            return key[1]
        return 0 if self.project and self.project.studies else None

    def new_study(self, kind: str) -> None:
        if self.project is None:
            return
        if kind == "openfoam":
            n = sum(1 for s in self.project.studies if s.get("type") == kind) + 1
            self.project.studies.append({"name": f"OpenFOAM {n}", "type": "openfoam", "fluid": "air",
                                         "velocity": 2.0, "iterations": 400, "refinement": 2})
            self.workbench = "simulation"
            self.actions_["wb:simulation"].setChecked(True)
            self._fill_insert_toolbar()
            self._after_structure_change(("study", len(self.project.studies) - 1))
            return
        if kind == "salle":
            from konvergo.room import ROOM_DEFAULTS

            n = sum(1 for s in self.project.studies if s.get("type") == kind) + 1
            self.project.studies.append({"name": f"Salle de serveurs {n}", "type": "salle", **ROOM_DEFAULTS})
            self.workbench = "simulation"
            self.actions_["wb:simulation"].setChecked(True)
            self._fill_insert_toolbar()
            self._after_structure_change(("study", len(self.project.studies) - 1))
            return
        if kind == "fluide":
            n = sum(1 for s in self.project.studies if s.get("type") == kind) + 1
            self.project.studies.append({"name": f"Fluide {n}", "type": "fluide", "fluid": "air", "velocity": 0.5,
                                         "T_in": 20.0, "T_wall": 80.0, "cells": 60})
            self.workbench = "simulation"
            self.actions_["wb:simulation"].setChecked(True)
            self._fill_insert_toolbar()
            self._after_structure_change(("study", len(self.project.studies) - 1))
            return
        loads = ([{"kind": "encastrement", "target": "zmin", "values": {}},
                  {"kind": "force", "target": "zmax", "values": {"fz": -1000.0}}] if kind == "statique" else
                 [{"kind": "temperature", "target": "zmax", "values": {"T": 80.0}},
                  {"kind": "convection", "target": "zmin", "values": {"h": 15.0, "T_inf": 20.0}}])
        n = sum(1 for s in self.project.studies if s.get("type") == kind) + 1
        self.project.studies.append({"name": f"{kind.capitalize()} {n}", "type": kind,
                                     "mesh": {"size": 0, "auto_refine": kind == "statique", "tolerance": 3, "max_iter": 4},
                                     "loads": loads})
        self.workbench = "simulation"
        self.actions_["wb:simulation"].setChecked(True)
        self._fill_insert_toolbar()
        self._after_structure_change(("study", len(self.project.studies) - 1))

    @staticmethod
    def _flow_overlay(data) -> list:
        """Lignes de courant (gris foncé) et contours des baies (noir) au-dessus du champ, en mm."""
        import numpy as np

        if "u" not in data.files:
            return []
        from konvergo.room import streamlines

        x, y = data["x"], data["y"]
        out = []
        for line in streamlines(x, y, data["u"], data["v"], data["solid"]):
            out.append((np.column_stack([line * 1000, np.full(len(line), 1.0)]), (0.12, 0.14, 0.18, 0.85), 1.2))
        h = float(x[1] - x[0]) * 1000
        if "racks" in data.files:
            from scipy.ndimage import find_objects, label as nd_label

            lab, _n = nd_label(data["racks"])
            for sl in find_objects(lab):
                j0, j1, i0, i1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
                xa, xb, ya, yb = i0 * h, i1 * h, j0 * h, j1 * h
                out.append((np.array([[xa, ya, 2], [xb, ya, 2], [xb, yb, 2], [xa, yb, 2], [xa, ya, 2]]),
                            (0.0, 0.0, 0.0, 1.0), 2.5))
        J, I = np.nonzero(data["solid"])
        for j, i in zip(J, I):  # cloisons de confinement
            out.append((np.array([[i * h, j * h, 2], [(i + 1) * h, j * h, 2], [(i + 1) * h, (j + 1) * h, 2],
                                  [i * h, (j + 1) * h, 2], [i * h, j * h, 2]]), (0.25, 0.25, 0.25, 1.0), 1.5))
        return out

    def _study_edited(self) -> None:
        idx = self._current_study()
        if idx is not None:
            self.sim_results.pop(idx, None)  # résultats périmés
        self.dirty = True
        self._update_title()
        if idx is not None:
            it = self._find_item(("study", idx))
            if it:
                it.setText(0, self.project.studies[idx].get("name", "Étude"))

    def _study_text(self, idx: int) -> str:
        folder = self.sim_results.get(idx)
        if folder is None:
            return "<i>Pas encore calculée.</i>"
        import json

        meta = json.loads((folder / "resultat.json").read_text(encoding="utf-8"))
        sm = meta["summary"]
        rows = [f"{html.escape(label(k))} : <b>{fmt_value(v)}</b>" for k, v in sm.items()
                if k not in ("convergence", "maillage", "effort_applique_N", "reaction_N") and v is not None]
        if meta.get("kind") == "salle":
            rows.append("<i>Coupe 2D par mètre de rangée, turbulence Chen-Xu : idéal pour comparer des "
                        "aménagements (confinement, débit, température de soufflage). Recommandé ASHRAE A1 : "
                        "18–27 °C à l'aspiration ; RCI ≥ 96 % = bon ; RTI &lt; 100 % = air soufflé qui contourne "
                        "les baies, &gt; 100 % = recirculation d'air chaud.</i>")
        if meta.get("kind") == "fluide":
            rows.append("<i>CFD 2D laminaire : valeurs indicatives (h, traînée) ; reporte h en « convection » dans "
                        "une étude thermique.</i>")
        mesh = sm.get("maillage", {})
        if isinstance(mesh, dict):  # étude éléments finis (pour une étude fluide, la grille est déjà listée)
            rows.append(f"Maillage : {mesh.get('elements', '?')} éléments T10, {mesh.get('nodes', '?')} nœuds, "
                        f"qualité mini {mesh.get('quality_min', 0):.2f}")
        else:
            rows.append(f"Grille : {html.escape(str(mesh))}")
        rows += [f"<span style='color:#C42B1C'>⚠ {html.escape(w)}</span>" for w in meta.get("warnings", [])]
        practices = meta.get("bonnes_pratiques", [])
        if practices:
            colors = {"ok": "#1E7B34", "à améliorer": "#C8780A", "info": "#5A6270"}
            rows.append("<b>Bonnes pratiques (code de conduite européen, JRC 2025)</b>")
            rows += [f"<span style='color:{colors.get(b['statut'], '#000')}'>■</span> <b>{html.escape(b['pratique'])} "
                     f"{html.escape(b['titre'])}</b> ({html.escape(b['statut'])}) : {html.escape(b['detail'])}"
                     for b in practices]
        return "<br>".join(rows)

    def _write_shape(self) -> Path | None:
        from konvergo.cad import write_step
        from konvergo.pipeline import project_shape

        shape = project_shape(self.project)
        if shape is None:
            QMessageBox.information(self, "Konvergo", "La pièce est vide : rien à mailler ni à calculer.")
            return None
        path = self._tmp / "piece.step"
        write_step(shape, path)
        return path

    def _start_worker(self, job: dict, on_done) -> bool:
        import json

        from konvergo.sim.worker import worker_command

        if self._proc is not None:
            QMessageBox.information(self, "Konvergo", "Un calcul est déjà en cours.")
            return False
        job_path = self._tmp / f"job-{id(job)}.json"
        job_path.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        cmd = worker_command(job_path)
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.SeparateChannels)
        self._proc = proc
        self._proc_error = ""
        self.sim_text.setHtml("<b>Calcul en cours…</b>")

        def read() -> None:
            for line in bytes(proc.readAllStandardOutput()).decode("utf-8", "replace").splitlines():
                if line.startswith("PROGRESS "):
                    self.statusBar().showMessage(line[9:])
                    self.sim_text.append(html.escape(line[9:]))
                elif line.startswith("ERROR "):
                    self._proc_error = line[6:]

        def finished(code, _status) -> None:
            read()
            self._proc = None
            QApplication.restoreOverrideCursor()
            if code != 0 or self._proc_error:
                err = self._proc_error or bytes(proc.readAllStandardError()).decode("utf-8", "replace")[-800:]
                self.sim_text.append(f"<span style='color:#C42B1C'><b>Échec :</b> {html.escape(err)}</span>")
                self._fill_messages([("error", err, "Simulation")])
                self.statusBar().showMessage("Calcul en échec : voir Sortie > Résultats", 8000)
                return
            on_done()

        proc.readyReadStandardOutput.connect(read)
        proc.finished.connect(finished)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        proc.start(cmd[0], cmd[1:])
        return True

    def wait_worker(self, timeout_ms: int = 600000) -> None:
        """Attend la fin du calcul (tests, scripts)."""
        if self._proc is not None:
            self._proc.waitForFinished(timeout_ms)
            QApplication.processEvents()

    def run_selected_study(self) -> None:
        if self.project is None:
            return
        idx = self._current_study()
        if idx is None:
            QMessageBox.information(self, "Konvergo", "Crée d'abord une étude (Insertion > Simulation).")
            return
        if self.project.studies[idx].get("type") == "salle":
            step = ""  # étude de local : la pièce n'intervient pas
        else:
            step = self._write_shape()
            if step is None:
                return
        out = (self.project.out_dir if self.project.path else self._tmp) / "simulation" / f"etude-{idx + 1}"
        job = {"step": str(step), "study": self.project.studies[idx], "out": str(out),
               "material": self.session.library.material(self.project.material)}

        def done() -> None:
            self.sim_results[idx] = out
            it = self._find_item(("study", idx))
            if it:
                it.setText(0, f"{self.project.studies[idx].get('name', 'Étude')} ✓")
            self.sim_text.setHtml(f"<h3>{html.escape(self.project.studies[idx].get('name', ''))}</h3>"
                                  + self._study_text(idx) + self._convergence_html(out))
            if self.workbench != "simulation":
                self.set_workbench("simulation", from_selection=True)
            self._update_view(reframe=True)
            if self._selected_key() == ("study", idx):
                self._select(self.tree.currentItem())
            self.statusBar().showMessage("Calcul terminé", 6000)

        self._start_worker(job, done)

    @staticmethod
    def _convergence_html(folder: Path) -> str:
        import json

        meta = json.loads((folder / "resultat.json").read_text(encoding="utf-8"))
        conv = meta["summary"].get("convergence", []) if isinstance(meta["summary"].get("convergence"), list) else []
        if not conv:
            return ""
        keys = [k for k in conv[0] if k not in ("taille_mm", "elements")]
        head = "".join(f"<th>{html.escape(label(k))}</th>" for k in ["taille_mm", "elements", *keys])
        rows = "".join("<tr>" + "".join(f"<td>{v:.4g}</td>" if isinstance(v, float) else f"<td>{v}</td>"
                                        for v in [c["taille_mm"], c["elements"], *[c[k] for k in keys]]) + "</tr>"
                       for c in conv)
        return f"<h4>Amélioration du maillage</h4><table border='1' cellspacing='0' cellpadding='3'><tr>{head}</tr>{rows}</table>"

    def mesh_now(self) -> None:
        if self.project is None:
            return
        step = self._write_shape()
        if step is None:
            return
        idx = self._current_study()
        size = float(self.project.studies[idx].get("mesh", {}).get("size", 0) or 0) if idx is not None else 0.0
        out = self._tmp / "maillage"

        def done() -> None:
            import json

            self.mesh_preview = out
            info = json.loads((out / "maillage.json").read_text(encoding="utf-8"))
            self.props_scroll.setWidget(InfoPanel("Maillage", self._mesh_text(info)))
            if self.workbench != "maillage":
                self.set_workbench("maillage", from_selection=True)
            self._update_view(reframe=True)
            self.statusBar().showMessage("Maillage terminé", 6000)

        self._start_worker({"mode": "mesh", "step": str(step), "size": size, "out": str(out)}, done)

    def _mesh_text(self, info: dict | None = None) -> str:
        intro = ("Tétraèdres quadratiques à 10 nœuds (Gmsh), affinés automatiquement dans les zones courbes "
                 "(trous, congés). La taille vient de l'étude sélectionnée (0 = automatique).<br>"
                 "Outils > Mailler, puis regarde la vue. Les numéros de surfaces servent de cibles "
                 "« surfaces:3,7 » dans les études.")
        if not info:
            return intro
        st = info["stats"]
        rows = "".join(f"<tr><td>{s['id']}</td><td>{html.escape(s['type'])}</td><td>{s['faces']}</td></tr>"
                       for s in info["surfaces"])
        return (f"{intro}<br><br><b>{st['elements']}</b> éléments, <b>{st['nodes']}</b> nœuds, taille "
                f"{st['size_mm']:.2f} mm, qualité mini {st['quality_min']:.2f} (moyenne {st['quality_mean']:.2f})"
                f"<br><br><table border='1' cellspacing='0' cellpadding='2'><tr><th>Surface</th><th>Type</th>"
                f"<th>Faces</th></tr>{rows}</table>")

    # =========================================================== mouvement
    def new_mechanism(self, kind: str) -> None:
        from konvergo.motion import MECHANISMS

        if self.project is None:
            return
        spec = MECHANISMS[kind]
        self.project.mechanisms.append({"type": kind, "name": spec["label"], "params": dict(spec["params"])})
        self.workbench = "mouvement"
        self.actions_["wb:mouvement"].setChecked(True)
        self._fill_insert_toolbar()
        self._after_structure_change(("mech", len(self.project.mechanisms) - 1))

    def _current_mech(self) -> int | None:
        key = self._selected_key()
        if key and key[0] == "mech":
            return key[1]
        return 0 if self.project and self.project.mechanisms else None

    def _load_motion(self, idx: int) -> None:
        from konvergo.motion import MechanismError, solve

        try:
            self._motion = solve(self.project.mechanisms[idx])
        except MechanismError as exc:
            self._motion = None
            self._fill_messages([("error", str(exc), self.project.mechanisms[idx].get("name", ""))])
            self.viewer.clear()
            return
        self._frame = 0
        self.plot_choice.blockSignals(True)
        self.plot_choice.clear()
        self.plot_choice.addItems(list(self._motion.outputs))
        self.plot_choice.blockSignals(False)
        self._draw_plot()
        self._update_view(reframe=True)

    def _mech_info(self, idx: int) -> str:
        from konvergo.motion import MechanismError, solve

        try:
            m = solve(self.project.mechanisms[idx])
        except MechanismError as exc:
            return f"<span style='color:#C42B1C'>{html.escape(str(exc))}</span>"
        return "<br>".join(f"{html.escape(label(k))} : <b>{fmt_value(v)}</b>" for k, v in m.info.items())

    def _mech_edited(self) -> None:
        self.dirty = True
        self._update_title()
        idx = self._current_mech()
        if idx is not None:
            it = self._find_item(("mech", idx))
            if it:
                it.setText(0, self.project.mechanisms[idx].get("name", "Mécanisme"))
            playing = self._anim.isActive()
            self._load_motion(idx)
            if playing and self._motion is not None:
                self._anim.start()

    def _draw_plot(self) -> None:
        if self.plot is None or self._motion is None:
            return
        import numpy as np

        name = self.plot_choice.currentText() or next(iter(self._motion.outputs))
        self.plot.clear()
        self.plot.setLabel("left", f"{name} ({self._motion.units[name]})")
        self.plot.plot(np.degrees(self._motion.theta), self._motion.outputs[name], pen={"color": "#0078D4", "width": 2})
        self._cursor = self.plot.addLine(x=0, pen={"color": "#E8762B", "width": 1})

    def toggle_play(self) -> None:
        if self._motion is None:
            idx = self._current_mech()
            if idx is None:
                QMessageBox.information(self, "Konvergo", "Crée d'abord un mécanisme (Insertion > Mouvement).")
                return
            self._load_motion(idx)
        if self._motion is None:
            return
        if self.workbench != "mouvement":
            self.set_workbench("mouvement", from_selection=True)
        if self._anim.isActive():
            self._anim.stop()
        else:
            self._anim.start()

    def _anim_step(self) -> None:
        if self._motion is None:
            self._anim.stop()
            return
        self._frame = (self._frame + 4) % len(self._motion.theta)
        self.viewer.show_frame(self._frame)
        if self.plot is not None and getattr(self, "_cursor", None) is not None:
            import math

            self._cursor.setValue(math.degrees(self._motion.theta[self._frame]))

    def record_gif(self, path: str | None = None, frames: int = 72, size=(720, 480)) -> Path | None:
        if self._motion is None:
            self.toggle_play()
            self._anim.stop()
        if self._motion is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la vidéo", "mecanisme.gif", "GIF animé (*.gif)")
            if not path:
                return None
        from PIL import Image

        was = self._anim.isActive()
        self._anim.stop()
        QApplication.setOverrideCursor(Qt.BusyCursor)
        try:
            n = len(self._motion.theta)
            images = []
            for k in range(frames):
                self.viewer.show_frame(k * n // frames)
                rgb = self.viewer.render_rgb(*size)
                images.append(Image.fromarray(rgb).convert("P", palette=Image.ADAPTIVE, colors=128))
            images[0].save(path, save_all=True, append_images=images[1:], duration=40, loop=0, optimize=True)
        finally:
            QApplication.restoreOverrideCursor()
            if was:
                self._anim.start()
        self.statusBar().showMessage(f"Vidéo enregistrée : {path}", 8000)
        return Path(path)

    def export_csv(self) -> None:
        from konvergo.motion import to_csv

        if self._motion is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exporter les courbes", "mecanisme.csv", "CSV (*.csv)")
        if path:
            Path(path).write_text(to_csv(self._motion), encoding="utf-8-sig")
            self.statusBar().showMessage(f"Courbes exportées : {path}", 8000)

    # =========================================================== packs
    def show_packs(self) -> None:
        from konvergo.gui.dialogs import PacksDialog

        dlg = PacksDialog(self)
        dlg.exec()
        if dlg.changed:  # rechargement des formules, bibliothèques et extensions
            self.session = Session.create()
            self.proofs.formulas = self.session.formulas
            if self.project is not None:
                self._set_project(self.project) if not self.dirty else self.refresh()
            self.statusBar().showMessage("Packs mis à jour : formules, bibliothèques et extensions rechargées.", 8000)

    # =========================================================== studio
    def _studio_editor(self) -> StudioEditor:
        ed = StudioEditor(self.studio)
        ed.changed.connect(self._update_view)
        ed.shoot.connect(self.take_photo)
        return ed

    def take_photo(self, path: str | None = None) -> Path | None:
        if self.project is None:
            return None
        if path is None:
            default = f"{self.project.name}.png"
            path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la photo", default, "Image PNG (*.png)")
            if not path:
                return None
        w, h = StudioEditor.RESOLUTIONS.get(self.studio["resolution"], (1920, 1080))
        QApplication.setOverrideCursor(Qt.BusyCursor)
        try:
            save_rgba(self.viewer.photo(w, h, self.studio["background"]), path)
        except Exception as exc:
            QMessageBox.warning(self, "Konvergo", f"Photo impossible : {exc}")
            return None
        finally:
            QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(f"Photo enregistrée : {path} ({w} × {h})", 8000)
        return Path(path)

    # =========================================================== sélection d'arêtes
    def _pick_edges(self, on: bool, editor, index: int) -> None:
        from konvergo.model.build import build_model
        from konvergo.model.document import PartModel
        from konvergo.model.features import parse_points

        try:
            self.viewer.edge_picked.disconnect()
        except (RuntimeError, TypeError):
            pass
        if on:
            self._pick_editor = editor
            before = PartModel(self.project.model.params, self.project.model.features[:index])
            shape = build_model(before, self.project.path).shape  # on choisit les arêtes AVANT le congé
            self.viewer.set_shape(shape)
            self.viewer.pick_mode = True
            self.viewer.set_highlight(parse_points(editor.feature.params.get("picked", "")))
            self.viewer.edge_picked.connect(lambda pt: self.viewer.set_highlight(editor.toggle_point(pt)))
            self.statusBar().showMessage("Sélection d'arêtes : clique sur les arêtes (clic-glisser pour tourner).")
        else:
            self._pick_editor = None
            self.viewer.pick_mode = False
            self.viewer.set_highlight([])
            self.refresh()

    # =========================================================== versions
    def save_version(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        from konvergo.versions import save_version

        if self.project is None:
            return
        if self.project.path is None or self.dirty:
            if not self.save_project():
                return
        msg, ok = QInputDialog.getText(self, "Enregistrer une version", "Message (ce qui a changé) :")
        if ok:
            v = save_version(self.project, msg)
            self.statusBar().showMessage(f"Version {v.id} enregistrée", 6000)

    def show_versions(self) -> None:
        from konvergo.gui.dialogs import VersionsDialog

        if self.project is None:
            return
        if self.project.path is None:
            QMessageBox.information(self, "Konvergo", "Enregistre d'abord le projet.")
            return
        dlg = VersionsDialog(self.project, self)
        if dlg.exec() and dlg.restored is not None:
            self._set_project(dlg.restored)
            self.statusBar().showMessage("Version restaurée (l'état précédent a été gardé comme version).", 8000)

    # =========================================================== fichiers
    def _confirm_discard(self) -> bool:
        if self.project is None or not self.dirty:
            return True
        ans = QMessageBox.question(self, "Konvergo", f"Enregistrer les modifications de « {self.project.name} » ?",
                                   QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if ans == QMessageBox.Save:
            return self.save_project()
        return ans == QMessageBox.Discard

    def new_project(self) -> None:
        if not self._confirm_discard():
            return
        dlg = NewProjectDialog(self.session.library, self)
        if dlg.exec() and dlg.project is not None:
            remember_project(dlg.project.path)
            self._set_project(dlg.project)

    def open_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Ouvrir un projet Konvergo (dossier contenant konvergo.json)")
        if folder:
            self.open_path(Path(folder))

    def open_path(self, path: Path) -> None:
        if not self._confirm_discard():
            return
        try:
            project = Project.load(path)
        except ProjectError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))
            return
        remember_project(project.path)
        self._set_project(project)

    def open_example(self, key: str) -> None:
        if not self._confirm_discard():
            return
        project = Project.load(data_dir() / "examples" / key)
        project.path = None  # copie non enregistrée : l'exemple installé n'est jamais modifié
        self._set_project(project)

    def close_project(self) -> None:
        if self._confirm_discard():
            self._set_project(None)

    def save_project(self) -> bool:
        if self.project is None:
            return False
        if self.project.path is None:
            return self.save_project_as()
        try:
            self.project.save()
            if self.project.kind == "part":
                self.result = build_part(self.project, self.session, write=True)
                files = self.result.files
            else:
                files = build(self.project, self.session, write=True).files if self.project.part.sections else {}
        except (ProjectError, PlanError, OSError) as exc:
            QMessageBox.warning(self, "Konvergo", f"Projet enregistré, mais résultats non écrits :\n{exc}")
            files = {}
        self.dirty = False
        remember_project(self.project.path)
        self._update_title()
        self.statusBar().showMessage(f"Enregistré : {self.project.path}"
                                     + (f" ({', '.join(f.name for f in files.values())})" if files else ""), 8000)
        return True

    def save_project_as(self) -> bool:
        if self.project is None:
            return False
        folder = QFileDialog.getExistingDirectory(self, "Enregistrer le projet dans le dossier…")
        if not folder:
            return False
        target = Path(folder)
        if (target / "konvergo.json").exists() and target != self.project.path:
            if QMessageBox.question(self, "Konvergo", "Ce dossier contient déjà un projet. Le remplacer ?") != QMessageBox.Yes:
                return False
        self.project.path = target
        return self.save_project()

    def import_step(self) -> None:
        if self.project is None or self.project.kind != "part":
            QMessageBox.information(self, "Konvergo", "Ouvre ou crée d'abord un projet de pièce (Fichier > Nouveau).")
            return
        from konvergo.cad import CAD_FILTER

        path, _ = QFileDialog.getOpenFileName(self, "Importer un fichier CAO", "",
                                              f"{CAD_FILTER};;Archive de fichiers CAO (*.zip)")
        if path:
            if path.lower().endswith(".zip"):
                self._import_cad_archive(Path(path))
            else:
                self._import_cad_file(Path(path))

    def _import_cad_file(self, src: Path) -> None:
        file_ref = str(src)
        if self.project.path is not None:  # copie dans le projet : il reste autonome et versionnable
            dest_dir = self.project.path / "imports"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / src.name
            if src.resolve() != dest.resolve():
                shutil.copy2(src, dest)
            file_ref = f"imports/{src.name}"
        self.insert_feature("import_step", {"file": file_ref})

    def _import_cad_archive(self, path: Path) -> None:
        import tempfile

        from konvergo import archive

        try:
            content = archive.inspect(path)
            if content.kind == "projet":
                self._open_project_archive(path, content)
                return
            if content.kind != "cao":
                raise archive.ArchiveError("Aucun fichier CAO (STEP, IGES, BREP, STL) dans cette archive.")
            names = content.cad_files
            if len(names) > 1:
                from PySide6.QtWidgets import QInputDialog

                choice, ok = QInputDialog.getItem(self, "Importer depuis l'archive",
                                                  f"{len(names)} fichiers CAO. Lequel importer ?",
                                                  ["(tous)"] + names, 0, False)
                if not ok:
                    return
                if choice != "(tous)":
                    names = [choice]
            base = self.project.path / "imports" / path.stem if self.project.path else Path(tempfile.mkdtemp())
            files = archive.extract_cad(path, base)
            keep = {n.replace("\\", "/") for n in names}
            for f in files:
                rel = f.relative_to(base.resolve()).as_posix()
                if rel not in keep:
                    continue
                ref = f"imports/{path.stem}/{rel}" if self.project.path else str(f)
                self.insert_feature("import_step", {"file": ref})
        except archive.ArchiveError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))

    def open_archive(self) -> None:
        from konvergo import archive

        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir une archive", "",
                                              "Archives Konvergo et zip (*.kvz *.zip)")
        if not path:
            return
        try:
            content = archive.inspect(Path(path))
        except archive.ArchiveError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))
            return
        if content.kind == "projet":
            self._open_project_archive(Path(path), content)
        elif content.kind == "cao":
            if self.project is None or self.project.kind != "part":
                QMessageBox.information(self, "Konvergo", "Cette archive contient des fichiers CAO : ouvre ou crée "
                                        "d'abord un projet de pièce, puis importe-les.")
                return
            self._import_cad_archive(Path(path))
        else:
            QMessageBox.warning(self, "Konvergo", "Cette archive ne contient ni projet Konvergo ni fichier CAO.")

    def _open_project_archive(self, path: Path, content) -> None:
        from konvergo import archive

        if not self._confirm_discard():
            return
        parent = QFileDialog.getExistingDirectory(self, "Dossier où extraire le projet")
        if not parent:
            return
        dest = Path(parent) / path.stem
        n = 2
        while dest.exists():
            dest = Path(parent) / f"{path.stem} ({n})"
            n += 1
        try:
            archive.extract_project(path, dest)
            project = Project.load(dest)
        except (archive.ArchiveError, ProjectError) as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))
            return
        remember_project(project.path)
        self._set_project(project)
        self.statusBar().showMessage(f"Projet extrait dans {dest}", 8000)

    def export_archive(self) -> None:
        from konvergo import archive

        if self.project is None:
            return
        if self.project.path is None or self.dirty:
            if not self.save_project():
                return
        path, _ = QFileDialog.getSaveFileName(self, "Exporter l'archive du projet",
                                              str(self.project.path.parent / f"{self.project.path.name}.kvz"),
                                              "Archive Konvergo (*.kvz)")
        if not path:
            return
        with_results = QMessageBox.question(self, "Konvergo", "Inclure les résultats calculés (dossier out/) ?\n"
                                            "Non : archive plus légère, les résultats se recalculent.") == QMessageBox.Yes
        try:
            out = archive.pack_project(self.project.path, Path(path), with_results)
        except archive.ArchiveError as exc:
            QMessageBox.warning(self, "Konvergo", str(exc))
            return
        self.statusBar().showMessage(f"Archive écrite : {out} ({out.stat().st_size / 1024:.0f} Ko)", 8000)

    def export_step(self) -> None:
        if self.project is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Exporter en STEP", f"{self.project.name}.step", "STEP (*.step)")
        if not path:
            return
        from konvergo.cad import export_step, write_step

        try:
            if self.project.kind == "part":
                if self.result is None or self.result.model.shape is None:
                    raise OSError("aucun solide à exporter")
                write_step(self.result.model.shape, Path(path))
            else:
                export_step(self.project.part, Path(path))
        except Exception as exc:
            QMessageBox.warning(self, "Konvergo", f"Export impossible : {exc}")
            return
        self.statusBar().showMessage(f"STEP exporté : {path}", 8000)

    def open_out_dir(self) -> None:
        if self.project is None or self.project.path is None:
            QMessageBox.information(self, "Konvergo", "Enregistre d'abord le projet.")
            return
        self.project.out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.project.out_dir)))

    # =========================================================== outils
    def new_material(self) -> None:
        dlg = MaterialDialog(self.session.library, self)
        if dlg.exec() and dlg.key:
            self.session.library = Library.load()
            if self.project is not None:
                self.project.material = dlg.key
                self.mark_dirty()
                self._select(self.tree.currentItem())
            self.statusBar().showMessage(f"Matériau « {dlg.key} » ajouté à ta bibliothèque", 6000)

    def open_user_dir(self) -> None:
        for sub in ("formulas", "library", "plugins"):
            (user_dir() / sub).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(user_dir())))

    def show_plugins(self) -> None:
        lines = []
        for p in self.session.registry.plugins:
            state = "chargée" if p.loaded else f"désactivée : {p.error}"
            lines.append(f"• {p.name} {p.version} — {state}\n   {p.source}")
        QMessageBox.information(self, "Extensions",
                                f"Dossier : {user_dir() / 'plugins'}\n\n" + "\n".join(lines)
                                + f"\n\nPost-processeurs : {', '.join(self.session.registry.postprocessors)}")

    def about(self) -> None:
        QMessageBox.about(
            self, "À propos de Konvergo",
            f"<b>Konvergo {__version__}</b><br>De l'idée à la fabrication dans un seul projet.<br><br>"
            "Logiciel libre sous licence MPL-2.0.<br>Noyau géométrique OpenCASCADE (OCP), interface Qt (PySide6), "
            "affichage OpenGL (pyqtgraph).<br><br>Les résultats sont des estimations à valider avant usage industriel.",
        )

    def closeEvent(self, event):  # noqa: N802 (API Qt)
        if self._confirm_discard():
            settings().setValue("geometry", self.saveGeometry())
            settings().setValue("state", self.saveState())
            event.accept()
        else:
            event.ignore()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Konvergo")
    app.setOrganizationName("Konvergo")
    if "windows11" in [s.lower() for s in __import__("PySide6.QtWidgets", fromlist=["QStyleFactory"]).QStyleFactory.keys()]:
        app.setStyle("windows11")
    app.setWindowIcon(QIcon(str(data_dir() / "branding" / "app-icon.png")))
    session = Session.create()
    path = Path(argv[0]) if argv else None
    win = MainWindow(session, path)
    geo = settings().value("geometry")
    if geo is not None and not os.environ.get("KONVERGO_SCREENSHOT"):
        win.restoreGeometry(geo)
        win.restoreState(settings().value("state"))
        fit_to_screen(win)
        win.show()
    elif os.environ.get("KONVERGO_SCREENSHOT"):
        win.show()
    else:
        win.showMaximized()  # premier lancement : plein écran de travail
    shot = os.environ.get("KONVERGO_SCREENSHOT")
    if shot:  # captures d'écran automatiques (tests, documentation)
        for _ in range(3):
            app.processEvents()
        example = os.environ.get("KONVERGO_SCREENSHOT_EXAMPLE")
        if example:
            win.open_example(example if example in EXAMPLES else "arbre-etage")
            sel = os.environ.get("KONVERGO_SCREENSHOT_SELECT")
            if sel:
                kind, _, idx = sel.partition(":")
                it = win._find_item((kind, int(idx)) if idx else (kind,))
                if it:
                    win.tree.setCurrentItem(it)
            for _ in range(3):
                app.processEvents()
        win.grab().save(shot)
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
