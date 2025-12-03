"""High-level database helpers for WhereScape RED integrations.

The :mod:`wspy.database` package exposes a curated public API used by callers
to communicate with the RED Meta Repository. Importing from the package root
keeps downstream code decoupled from module layout changes.

Examples
--------

Simple import convenience:

.. doctest::

    >>> from wspy.database import SyncMetaRepo
    >>> SyncMetaRepo.__name__
    'SyncMetaRepo'
"""

from .sync import SyncMetaRepo, Parameter, ProcResult

__all__ = [
    "SyncMetaRepo",
    "Parameter",
    "ProcResult",
]
