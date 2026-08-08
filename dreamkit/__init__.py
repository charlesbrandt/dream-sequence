"""Shared tooling for the dreams workspace.

The workspace root (default ``~/dreams``) is a plain directory holding this
toolkit repo plus one git repo per collection.  Nothing here may contain
project content -- the toolkit is safe to share; collections are not.
"""

DEFAULT_ROOT = "~/dreams"

__all__ = ["DEFAULT_ROOT"]
