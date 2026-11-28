"""CFD 2D validée sur des cas de référence ; esquisseur graphique."""

import os
import warnings

import numpy as np
import pytest

from konvergo.cfd import CFDError, run_channel, solve_flow

warnings.simplefilter("ignore", RuntimeWarning)

GHIA_RE100 = [(0.9766, 0.84123), (0.9531, 0.68717), (0.8516, 0.23151), (0.7344, 0.00332), (0.6172, -0.13641),
              (0.5, -0.20581), (0.4531, -0.21090), (0.2813, -0.15662), (0.1719, -0.10150), (0.1016, -0.06434),
              (0.0625, -0.04192)]


def test_poiseuille_profile_and_pressure_drop():
    H, L, ny, nu, U = 0.01, 0.1, 20, 1e-6, 2e-3
    h = H / ny
    f = solve_flow(int(L / h), ny, h, nu, "canal", U, t_end=4 * L / U)
    uc, _ = f.centers()
    nx = f.nx
    y = (np.arange(ny) + 0.5) * h
    exact = 6 * U * (y / H) * (1 - y / H)
    assert np.abs(uc[:, int(0.8 * nx)] - exact).max() < 0.01 * U
    i1, i2 = int(0.6 * nx), int(0.8 * nx)
    dpdx = (f.p[:, i1].mean() - f.p[:, i2].mean()) / ((i2 - i1) * h)
    assert dpdx == pytest.approx(12 * nu * U / H ** 2, rel=0.02)


def test_lid_driven_cavity_matches_ghia_re100():
    n = 64
    f = solve_flow(n, n, 1 / n, 0.01, "cavite", 1.0, tol=1e-5, max_steps=60000)
    uc, _ = f.centers()
    ucl = (uc[:, n // 2 - 1] + uc[:, n // 2]) / 2
    y = (np.arange(n) + 0.5) / n
    assert max(abs(np.interp(yy, y, ucl) - gu) for yy, gu in GHIA_RE100) < 0.015


def test_heated_plates_reach_nusselt_7_54():
    H, nu, Pr, k = 0.01, 1.5e-5, 0.71, 0.026
    ny = 16
    h = H / ny
    L = 8 * H
    U = 20 * nu / (2 * H)
    f = solve_flow(int(L / h), ny, h, nu, "canal", U, t_end=4 * L / U, max_steps=400000,
                   thermal={"alpha": nu / Pr, "T_in": 20.0, "T_wall": 80.0, "walls_hot": True})
    uc, _ = f.centers()
    i = int(4 * H / h)
    Tb = (uc[:, i] * f.T[:, i]).sum() / uc[:, i].sum()
    q = k * ((80 - f.T[0, i]) + (80 - f.T[-1, i])) / (h / 2)
    nusselt = q / (2 * (80 - Tb)) * 2 * H / k
    assert nusselt == pytest.approx(7.54, rel=0.03)


def test_channel_around_part_section_and_turbulence_refused():
    from shapely.geometry import box

    sq = box(-10, -10, 10, 10)
    res = run_channel(sq, {"fluid": "air", "velocity": 0.05, "cells": 30, "T_in": 20, "T_wall": 60})
    sm = res["summary"]
    assert sm["trainee_N_par_m"] > 0 and sm["h_moyen_W_m2K"] > 0 and sm["chaleur_W_par_m"] > 0
    assert res["vitesse"][~res["solid"]].max() > 0.05  # accélération autour de l'obstacle
    with pytest.raises(CFDError, match="turbulent"):
        run_channel(sq, {"fluid": "eau", "velocity": 2.0})


# ---------------------------------------------------------------- esquisseur
def test_sketch_text_roundtrip_and_geometry():
    from konvergo.gui.sketcher import geometry, parse_sketch, sketch_text

    text = "rect cx=0 cy=0 w=L h=l/2\n- circle cx=10 cy=0 d=8\npoly 0,0 20,0 10,15"
    ents = parse_sketch(text)
    assert [e["kind"] for e in ents] == ["rect", "circle", "poly"] and not ents[1]["add"]
    assert sketch_text(ents) == text
    env = {"L": 80.0, "l": 60.0}
    assert geometry(ents[0], env) == ("rect", 0.0, 0.0, 80.0, 30.0)
    assert geometry(ents[1], env) == ("circle", 10.0, 0.0, 4.0)
    assert geometry({"kind": "rect", "add": True, "args": "w=inconnu h=1"}, env) is None


def test_sketch_canvas_draw_and_move():
    pytest.importorskip("PySide6")
    if not os.environ.get("KONVERGO_GL_TESTS"):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from konvergo.gui.sketcher import SketchDialog

    QApplication.instance() or QApplication([])
    dlg = SketchDialog("rect cx=0 cy=0 w=40 h=20", {}, "XY")
    dlg.canvas._add("circle", "cx=5 cy=5 d=6")
    dlg.canvas.subtract = True
    dlg.canvas._add("rect", "cx=0 cy=0 w=10 h=4")
    dlg.canvas._translate(0, 5, -2.5)
    text = dlg.text()
    assert "rect cx=5 cy=-2.5 w=40 h=20" in text
    assert "- rect cx=0 cy=0 w=10 h=4" in text
    assert dlg.table.rowCount() == 3
