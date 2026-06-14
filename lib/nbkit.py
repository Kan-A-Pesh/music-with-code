"""
nbkit.py — Mini-builder de notebooks Jupyter pour la librairie.

Permet d'écrire un notebook de façon déclarative depuis un script Python, puis
de l'exécuter (audio embarqué inline) et de l'écrire sur disque.

Usage typique (dans notebooks/xx_sujet.py) :

    from nbkit import Notebook
    nb = Notebook("Titre")
    nb.md("## Intro\n\ntexte...")
    nb.code('''
    import sys; sys.path.insert(0, "../lib")
    import numpy as np, synth
    sig = synth.tone(440, 1.0)
    synth.save_and_play("../audio/examples/demo.wav", sig)
    ''')
    nb.build("01_sujet.ipynb")   # exécute + écrit le .ipynb

Le notebook est exécuté via nbconvert ExecutePreprocessor, donc tout widget
Audio renvoyé par la dernière ligne d'une cellule est capturé dans la sortie.
"""

from __future__ import annotations

import os
import textwrap

import nbformat
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell


class Notebook:
    def __init__(self, title: str | None = None):
        self.cells = []
        if title:
            self.md(f"# {title}")

    def md(self, text: str):
        """Ajoute une cellule Markdown (dédentée automatiquement)."""
        self.cells.append(new_markdown_cell(textwrap.dedent(text).strip("\n")))
        return self

    def code(self, src: str):
        """Ajoute une cellule de code (dédentée automatiquement)."""
        self.cells.append(new_code_cell(textwrap.dedent(src).strip("\n")))
        return self

    def to_nb(self):
        nb = new_notebook()
        nb.cells = self.cells
        nb.metadata = {
            "kernelspec": {"display_name": "Python 3", "language": "python",
                           "name": "python3"},
            "language_info": {"name": "python"},
        }
        return nb

    def build(self, path: str, execute: bool = True, timeout: int = 300):
        """Exécute (optionnel) puis écrit le notebook sur `path`."""
        nb = self.to_nb()
        if execute:
            from nbconvert.preprocessors import ExecutePreprocessor
            ep = ExecutePreprocessor(timeout=timeout, kernel_name="python3")
            workdir = os.path.dirname(os.path.abspath(path))
            ep.preprocess(nb, {"metadata": {"path": workdir}})
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w") as f:
            nbformat.write(nb, f)
        return path
