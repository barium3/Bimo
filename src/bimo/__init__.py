"""Bimo. Local Chinese handwriting trajectories."""
from .api import Bimo
from .layout import Layout
from .errors import BimoError, ResourceError, StyleError
from .resources import Resources
from .result import Result
from .style import StyleSpace, explore, vector
from .syntax import formula, units

__version__ = "0.1.0rc4+hub.1"
__all__ = ["Bimo", "Layout", "BimoError", "ResourceError", "StyleError", "Resources", "Result",
           "StyleSpace", "explore", "vector", "formula", "units"]
