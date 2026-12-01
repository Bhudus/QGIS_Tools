# -*- coding: utf-8 -*-
"""Small shims so the plugin runs on QGIS 3.16 through QGIS 4 (Qt5 or Qt6)."""

from qgis.core import (Qgis, QgsProcessing, QgsProcessingParameterField,
                       QgsProcessingParameterNumber, QgsUnitTypes, QgsWkbTypes)

QGIS_INT = Qgis.QGIS_VERSION_INT


def _pick(new_path, old):
    obj = Qgis
    try:
        for part in new_path.split("."):
            obj = getattr(obj, part)
        return obj
    except AttributeError:
        return old() if callable(old) else old


def _old(owner, name):
    return lambda: getattr(owner, name)


SOURCE_POLYGON = _pick("ProcessingSourceType.VectorPolygon", _old(QgsProcessing, "TypeVectorPolygon"))
SOURCE_ANY_GEOM = _pick("ProcessingSourceType.VectorAnyGeometry", _old(QgsProcessing, "TypeVectorAnyGeometry"))
FIELD_NUMERIC = _pick("ProcessingFieldParameterDataType.Numeric", _old(QgsProcessingParameterField, "Numeric"))
FIELD_ANY = _pick("ProcessingFieldParameterDataType.Any", _old(QgsProcessingParameterField, "Any"))
NUM_DOUBLE = _pick("ProcessingNumberParameterType.Double", _old(QgsProcessingParameterNumber, "Double"))
NUM_INTEGER = _pick("ProcessingNumberParameterType.Integer", _old(QgsProcessingParameterNumber, "Integer"))
WKB_POLYGON = _pick("WkbType.Polygon", _old(QgsWkbTypes, "Polygon"))
WKB_MULTIPOLYGON = _pick("WkbType.MultiPolygon", _old(QgsWkbTypes, "MultiPolygon"))
GEOM_POLYGON = _pick("GeometryType.Polygon", _old(QgsWkbTypes, "PolygonGeometry"))
UNIT_FEET = _pick("DistanceUnit.Feet", _old(QgsUnitTypes, "DistanceFeet"))

if QGIS_INT >= 33800:
    from qgis.PyQt.QtCore import QMetaType
    T_STRING = QMetaType.Type.QString
    T_DOUBLE = QMetaType.Type.Double
    T_INT = QMetaType.Type.Int
else:
    from qgis.PyQt.QtCore import QVariant
    T_STRING = QVariant.String
    T_DOUBLE = QVariant.Double
    T_INT = QVariant.Int


def map_units_per_foot(crs):
    """Conversion factor from feet to the CRS's map units."""
    return QgsUnitTypes.fromUnitToUnitFactor(UNIT_FEET, crs.mapUnits())
