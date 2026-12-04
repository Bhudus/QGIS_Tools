"""Pure-Python core of the Wetland Screen plugin (no QGIS imports)."""
from .screen import (  # noqa: F401
    hydric_class, nwi_describe, nwi_is_deepwater, nwi_is_farmed, report_html, screen_field)
