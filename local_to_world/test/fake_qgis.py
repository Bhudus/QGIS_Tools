"""A minimal stand-in for the QGIS classes local_to_world/algorithm.py uses.

Only for running processAlgorithm end to end without QGIS. Projected CRSs are
flat grids; 'EPSG:4326' conversions use a local equirectangular approximation
around a fixed origin, and the projection scale factor is a constant.
"""
import math
import sys
import types

GRID_K = 0.99996            # fake projection scale factor (grid / ellipsoid)
LL_ORIGIN = (-90.0, 40.0)   # lon, lat at grid (1_000_000, 1_000_000) metres


class QVariant:
    Double, Int, String = "double", "int", "string"


class _Enum:
    pass


class QgsWkbTypes:
    Point, PointZ, LineString, LineStringZ = "Point", "PointZ", "LineString", "LineStringZ"
    PointGeometry, LineGeometry = "pt", "ln"

    @staticmethod
    def hasZ(t):
        return t.endswith("Z")

    @staticmethod
    def geometryType(t):
        return QgsWkbTypes.PointGeometry if t.startswith("Point") else QgsWkbTypes.LineGeometry


class QgsCoordinateReferenceSystem:
    def __init__(self, authid="", mpu=1.0, proj=None, geographic=False):
        self._authid = authid
        self._mpu = mpu
        self._proj = proj or ("+proj=tmerc +units=m" if mpu == 1.0 else
                              "+proj=tmerc +units=us-ft")
        self._geo = geographic or authid == "EPSG:4326"

    def isValid(self):
        return bool(self._authid)

    def isGeographic(self):
        return self._geo

    def toProj(self):
        return self._proj

    def authid(self):
        return self._authid

    def ellipsoidAcronym(self):
        return "GRS80"

    def mapUnits(self):
        return "m"


class QgsPointXY:
    def __init__(self, x, y=None):
        if y is None:
            x, y = x.x(), x.y()
        self._x, self._y = float(x), float(y)

    def x(self):
        return self._x

    def y(self):
        return self._y


class QgsPoint(QgsPointXY):
    def __init__(self, x, y, z=float("nan")):
        super().__init__(x, y)
        self._z = float("nan") if z is None else float(z)

    def z(self):
        return self._z


class QTransform:
    def __init__(self, m11, m12, m21, m22, dx, dy):
        self.m = (m11, m12, m21, m22, dx, dy)

    def map(self, x, y):
        m11, m12, m21, m22, dx, dy = self.m
        return m11 * x + m21 * y + dx, m12 * x + m22 * y + dy


def _to_m(crs, x, y):
    return x * crs._mpu, y * crs._mpu


def _ll_from_m(x, y):
    lat = LL_ORIGIN[1] + (y - 1_000_000) / 111_000.0
    lon = LL_ORIGIN[0] + (x - 1_000_000) / (111_000.0 * math.cos(math.radians(lat)))
    return lon, lat


def _m_from_ll(lon, lat):
    y = 1_000_000 + (lat - LL_ORIGIN[1]) * 111_000.0
    x = 1_000_000 + (lon - LL_ORIGIN[0]) * 111_000.0 * math.cos(math.radians(lat))
    return x, y


class QgsCoordinateTransform:
    def __init__(self, src, dst, ctx=None):
        self.src, self.dst = src, dst

    def _xy(self, x, y):
        if self.src.isGeographic():
            mx, my = _m_from_ll(x, y)
        else:
            mx, my = _to_m(self.src, x, y)
        if self.dst.isGeographic():
            return _ll_from_m(mx, my)
        return mx / self.dst._mpu, my / self.dst._mpu

    def transform(self, p):
        x, y = self._xy(p.x(), p.y())
        return QgsPointXY(x, y)


class QgsDistanceArea:
    def setSourceCrs(self, crs, ctx):
        self.crs = crs

    def setEllipsoid(self, e):
        pass

    def measureLine(self, a, b):
        d = math.hypot(b.x() - a.x(), b.y() - a.y()) * self.crs._mpu
        return d / GRID_K


class QgsGeometry:
    def __init__(self, g=None):
        if isinstance(g, QgsGeometry):
            self.v = [tuple(t) for t in g.v]
            self.kind = g.kind
        elif isinstance(g, QgsPoint):
            self.v = [(g.x(), g.y(), g.z())]
            self.kind = "Point"
        else:
            self.v, self.kind = [], "Point"

    @staticmethod
    def fromPointXY(p):
        g = QgsGeometry()
        g.v = [(p.x(), p.y(), float("nan"))]
        return g

    @staticmethod
    def fromPolyline(pts):
        g = QgsGeometry()
        g.v = [(p.x(), p.y(), p.z()) for p in pts]
        g.kind = "Line"
        return g

    def isEmpty(self):
        return not self.v

    def vertexAt(self, i):
        x, y, z = self.v[i]
        return QgsPoint(x, y, z)

    def vertices(self):
        return [QgsPoint(*t) for t in self.v]

    def transform(self, t, zTranslate=0.0, zScale=1.0):  # noqa: N803
        out = []
        for x, y, z in self.v:
            if isinstance(t, QTransform):
                x, y = t.map(x, y)
                z = (z + zTranslate) * zScale
            else:
                x, y = t._xy(x, y)
            out.append((x, y, z))
        self.v = out
        return 0


class QgsField:
    def __init__(self, name, typ=None):
        self._name = name

    def name(self):
        return self._name


class QgsFields(list):
    def names(self):
        return [f.name() for f in self]

    def indexOf(self, n):
        return self.names().index(n)


class QgsFeature:
    def __init__(self, fields=None, fid=0):
        if isinstance(fields, QgsFeature):
            o = fields
            self._fields, self._attrs, self._geom, self._id = (o._fields, list(o._attrs),
                                                              o._geom, o._id)
            return
        self._fields = fields if fields is not None else QgsFields()
        self._attrs = [None] * len(self._fields)
        self._geom = None
        self._id = fid

    def setGeometry(self, g):
        self._geom = g

    def geometry(self):
        return self._geom

    def setAttributes(self, a):
        self._attrs = list(a)

    def attributes(self):
        return self._attrs

    def id(self):
        return self._id

    def __getitem__(self, name):
        return self._attrs[self._fields.indexOf(name)]


class FakeSource:
    def __init__(self, crs, wkb, fields, feats):
        self._crs, self._wkb, self._fields, self._feats = crs, wkb, fields, feats

    def sourceCrs(self):
        return self._crs

    def wkbType(self):
        return self._wkb

    def fields(self):
        return self._fields

    def featureCount(self):
        return len(self._feats)

    def getFeatures(self):
        return [QgsFeature(f) for f in self._feats]


class FakeSink:
    def __init__(self, fields, wkb, crs):
        self.fields, self.wkb, self.crs, self.features = fields, wkb, crs, []

    def addFeature(self, f, flag=None):
        self.features.append(f)
        return True


class QgsFeatureSink:
    FastInsert = 1


class FakeRasterProvider:
    def __init__(self, fn):
        self.fn = fn

    def sample(self, p, band):
        v = self.fn(p.x(), p.y())
        return (v, v is not None)


class FakeRaster:
    def __init__(self, crs, fn):
        self._crs, self._p = crs, FakeRasterProvider(fn)

    def isValid(self):
        return True

    def crs(self):
        return self._crs

    def dataProvider(self):
        return self._p


class QgsProcessingException(Exception):
    pass


class Feedback:
    def __init__(self):
        self.info, self.errors = [], []

    def pushInfo(self, s):
        self.info.append(s)

    def reportError(self, s, fatal=False):
        self.errors.append(s)

    def isCanceled(self):
        return False

    def setProgress(self, p):
        pass


class Context:
    def transformContext(self):
        return None

    def willLoadLayerOnCompletion(self, d):
        return False


class QgsProcessingAlgorithm:
    """parameterAs* read straight from the parameters dict."""

    def __init__(self):
        self.sinks = {}
        self._params = {}

    def addParameter(self, p, createOutput=True):
        self._params[p.name()] = p

    def _get(self, parameters, name):
        v = parameters.get(name)
        if v is None and name in self._params:
            v = self._params[name].default
        return v

    def parameterAsEnum(self, parameters, name, context):
        return int(self._get(parameters, name) or 0)

    def parameterAsBool(self, parameters, name, context):
        return bool(self._get(parameters, name))

    def parameterAsDouble(self, parameters, name, context):
        v = self._get(parameters, name)
        return float(v) if v is not None else 0.0

    def parameterAsString(self, parameters, name, context):
        v = self._get(parameters, name)
        return "" if v is None else str(v)

    parameterAsFile = parameterAsString
    parameterAsFileOutput = parameterAsString

    def parameterAsCrs(self, parameters, name, context):
        return self._get(parameters, name)

    def parameterAsSource(self, parameters, name, context):
        return self._get(parameters, name)

    parameterAsRasterLayer = parameterAsSource

    def parameterAsPoint(self, parameters, name, context, crs):
        x, y, pcrs = parameters[name]
        return QgsCoordinateTransform(pcrs, crs).transform(QgsPointXY(x, y))

    def parameterAsSink(self, parameters, name, context, fields, wkb, crs):
        if name not in parameters:
            return None, None
        s = FakeSink(fields, wkb, crs)
        self.sinks[name] = s
        return s, name

    def invalidSinkError(self, parameters, name):
        return "invalid sink " + name


class _Param:
    Double = "double"
    Numeric = "numeric"
    File = "file"

    def __init__(self, name, desc="", *a, **k):
        self._name = name
        self.default = k.get("defaultValue")

    def name(self):
        return self._name

    def flags(self):
        return 0

    def setFlags(self, f):
        pass


class QgsProcessingParameterDefinition(_Param):
    FlagAdvanced = 1


def install():
    core = types.ModuleType("qgis.core")
    for name, obj in list(globals().items()):
        if name.startswith("Qgs") and name != "QgsProcessingParameterDefinition":
            setattr(core, name, obj)
    core.QgsProcessingParameterDefinition = QgsProcessingParameterDefinition
    for n in ("QgsProcessingParameterBoolean", "QgsProcessingParameterCrs", "QgsProcessingParameterEnum",
              "QgsProcessingParameterFeatureSink", "QgsProcessingParameterFeatureSource",
              "QgsProcessingParameterField", "QgsProcessingParameterFile",
              "QgsProcessingParameterFileDestination", "QgsProcessingParameterNumber",
              "QgsProcessingParameterPoint", "QgsProcessingParameterRasterLayer",
              "QgsProcessingParameterString"):
        setattr(core, n, type(n, (_Param,), {}))
    for n in ("QgsCategorizedSymbolRenderer", "QgsMarkerSymbol", "QgsRendererCategory",
              "QgsVectorLayer", "QgsUnitTypes", "QgsProcessingProvider"):
        setattr(core, n, type(n, (), {}))
    core.QgsProcessingLayerPostProcessorInterface = object
    core.QgsProcessing = type("QgsProcessing", (), {"TypeVectorAnyGeometry": 0,
                                                     "TypeVectorPoint": 1})
    qgis = types.ModuleType("qgis")
    pyqt = types.ModuleType("qgis.PyQt")
    qtcore = types.ModuleType("qgis.PyQt.QtCore")
    qtcore.QVariant = QVariant
    qtcore.QCoreApplication = type("QCoreApplication", (), {
        "translate": staticmethod(lambda c, s: s)})
    qtgui = types.ModuleType("qgis.PyQt.QtGui")
    qtgui.QIcon = lambda *a: None
    qtgui.QTransform = QTransform
    sys.modules.update({"qgis": qgis, "qgis.core": core, "qgis.PyQt": pyqt,
                        "qgis.PyQt.QtCore": qtcore, "qgis.PyQt.QtGui": qtgui})
