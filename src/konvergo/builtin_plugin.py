"""Fonctions intégrées, enregistrées par la même API que les extensions."""

from konvergo import __version__
from konvergo.turning.post import BUILTIN_POSTPROCESSORS

PLUGIN = {"id": "konvergo-core", "name": "Konvergo (fonctions de base)", "version": __version__}


def register(ctx) -> None:
    for post in BUILTIN_POSTPROCESSORS:
        ctx.add_postprocessor(post)
