"""US 16-city crime adapters."""

from .base import AdapterConfig, BaseAdapter, UNIFIED_EVENTS_DTYPES
from .arcgis_fs import ArcGISFSAdapter
from .carto_sql import CartoSQLAdapter
from .ckan import CKANAdapter
from .socrata import SocrataAdapter

__all__ = [
    "AdapterConfig",
    "BaseAdapter",
    "UNIFIED_EVENTS_DTYPES",
    "ArcGISFSAdapter",
    "CartoSQLAdapter",
    "CKANAdapter",
    "SocrataAdapter",
]
