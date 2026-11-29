# Recette PyInstaller : produit dist/Konvergo/ avec deux exécutables
#   Konvergo.exe      interface graphique (sans console)
#   konvergo-cli.exe  ligne de commande (tests, scripts, intégration)
# Lancer avec : pyinstaller packaging/konvergo.spec --noconfirm   (voir packaging/build.ps1)

from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
ICON = str(ROOT / "packaging" / "konvergo.ico")

datas = [(str(SRC / "konvergo" / "data"), "konvergo/data")]
binaries = collect_dynamic_libs("OCP")
# Gmsh (mailleur, GPL) : sa DLL doit être à côté du module gmsh, à la racine de _internal
import glob
import sys as _sys
binaries += [(dll, ".") for dll in glob.glob(str(Path(_sys.prefix) / "Lib" / "gmsh-*.dll"))]
hiddenimports = collect_submodules("konvergo") + collect_submodules("pyqtgraph.opengl") + collect_submodules("OpenGL.platform") + ["OpenGL.arrays.numpymodule", "OpenGL.arrays.ctypesarrays", "OpenGL.arrays.lists", "OpenGL.arrays.numbers", "OpenGL.arrays.strings", "OpenGL.arrays.nones"]
# Modules OCP importés à l'exécution (imports locaux dans konvergo.cad)
hiddenimports += [
    "OCP.BRepBuilderAPI", "OCP.BRepPrimAPI", "OCP.gp", "OCP.BRepGProp", "OCP.GProp",
    "OCP.BRepCheck", "OCP.IFSelect", "OCP.Interface", "OCP.STEPControl", "OCP.Message",
    "OCP.BRep", "OCP.BRepAdaptor", "OCP.BRepMesh", "OCP.GCPnts", "OCP.TopAbs", "OCP.TopExp", "OCP.TopLoc", "OCP.TopoDS",
    "OCP.BRepAlgoAPI", "OCP.BRepFilletAPI", "OCP.Bnd", "OCP.BRepBndLib", "OCP.GeomAbs",
    "gmsh", "scipy.sparse", "scipy.sparse.linalg", "scipy.sparse.linalg._dsolve", "PIL.Image", "PIL.GifImagePlugin",
    "PIL.PngImagePlugin", "shapely", "shapely.geometry", "shapely.ops", "OCP.BRepClass3d", "OCP.BRepLProp", "OCP.StlAPI", "OCP.IGESControl", "OCP.BRepTools",
]
# Gros modules inutiles à Konvergo
excludes = [
    "tkinter", "matplotlib", "IPython", "sklearn", "sympy", "pandas", "build123d",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
    "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf",
]


def analysis(script):
    return Analysis(
        [str(ROOT / "packaging" / script)],
        pathex=[str(SRC)],
        binaries=binaries,
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=excludes,
        noarchive=False,
    )


a_gui = analysis("entry_gui.py")
a_cli = analysis("entry_cli.py")

exe_gui = EXE(
    PYZ(a_gui.pure), a_gui.scripts, [],
    exclude_binaries=True, name="Konvergo", icon=ICON, console=False,
    version=str(ROOT / "packaging" / "version_info.txt"),
)
exe_cli = EXE(
    PYZ(a_cli.pure), a_cli.scripts, [],
    exclude_binaries=True, name="konvergo-cli", icon=ICON, console=True,
    version=str(ROOT / "packaging" / "version_info.txt"),
)
coll = COLLECT(
    exe_gui, a_gui.binaries, a_gui.datas,
    exe_cli, a_cli.binaries, a_cli.datas,
    name="Konvergo",
)
