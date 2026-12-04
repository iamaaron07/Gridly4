"""Gridly4 backend application package.

The repository root is added to ``sys.path`` so the sibling packages
``ai_engine`` and ``integrations`` (kept outside the backend for modularity)
can be imported without installing them.
"""
import pathlib
import sys

_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
