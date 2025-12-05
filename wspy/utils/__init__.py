"""Utility subpackage for wspy.

This package intentionally exposes only its submodules at the package level to
keep Sphinx autodoc outputs de-duplicated. Public classes like
``CommandResult`` remain in their defining modules (for example,
``wspy.utils.proc``).
"""

# Explicitly export only submodules to avoid Sphinx double-registering symbols
# like CommandResult when documenting both the package and its submodules.
__all__ = [
    "context",
    "encrypt",
    "log",
    "proc",
    "profile",
]
