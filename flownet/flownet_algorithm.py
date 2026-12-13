# -*- coding: utf-8 -*-
"""
Processing algorithm: build a flow net from the head and stream-function
grids written by FreeSurface.bas (FreeSurface_Head.asc, FreeSurface_Psi.asc).

Equipotentials are contours of head; streamlines are contours of the stream
function.  Both are drawn with the vertical axis multiplied by an
exaggeration factor (default 10).  The outline of the saturated section
(impermeable layer, drain plane(s), water table) is a third output.
"""
import os

from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.PyQt.QtGui import QColor, QIcon
from qgis.core import (
    Qgis,
    QgsFeature,
    QgsFeatureSink,
    QgsFillSymbol,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsLineSymbol,
    QgsPalLayerSettings,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterCrs,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFile,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterDestination,
    QgsSingleSymbolRenderer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
)

from . import flownet_core as core


class FlowNetStyler(QgsProcessingLayerPostProcessorInterface):
    """Styles an output layer once QGIS has loaded it."""
    # Processing does not keep a reference to the post-processor, so keep
    # one here or Python garbage-collects it before it runs.
    _alive = []

    STYLES = {
        # kind: (line props, label colour or None)
        'equipotential': ({'line_color': '31,120,180', 'line_width': '0.35',
                           'line_style': 'dash'}, '31,120,180'),
        'streamline': ({'line_color': '215,48,39', 'line_width': '0.35',
                        'line_style': 'solid'}, None),
        'outline': ({'line_color': '0,0,0', 'line_width': '0.6',
                     'line_style': 'solid'}, None),
        'drain': (None, None),
    }

    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        FlowNetStyler._alive.append(self)

    def postProcessLayer(self, layer, context, feedback):
        if not isinstance(layer, QgsVectorLayer):
            return
        props, label_colour = self.STYLES[self.kind]
        if self.kind == 'drain':
            sym = QgsFillSymbol.createSimple({'color': '60,60,60', 'outline_color': '0,0,0',
                                             'outline_width': '0.3'})
            layer.setRenderer(QgsSingleSymbolRenderer(sym))
            layer.triggerRepaint()
            return
        layer.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple(props)))
        if label_colour:
            s = QgsPalLayerSettings()
            s.fieldName = 'format_number("value", 2)'
            s.isExpression = True
            try:
                s.placement = Qgis.LabelPlacement.Line          # QGIS >= 3.26
            except AttributeError:
                s.placement = QgsPalLayerSettings.Line          # older QGIS
            fmt = QgsTextFormat()
            fmt.setSize(8)
            fmt.setColor(QColor(*[int(c) for c in label_colour.split(',')]))
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.8)
            buf.setColor(QColor(255, 255, 255))
            fmt.setBuffer(buf)
            s.setFormat(fmt)
            layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
            layer.setLabelsEnabled(True)
        layer.triggerRepaint()


class FlowNetAlgorithm(QgsProcessingAlgorithm):
    HEAD = 'HEAD'
    PSI = 'PSI'
    EXAG = 'EXAGGERATION'
    NDROPS = 'N_DROPS'
    KSQUARE = 'K_SQUARE'
    NCHAN = 'N_CHANNELS'
    MIRROR = 'MIRROR'
    CRS = 'CRS'
    OUT_EQUI = 'EQUIPOTENTIALS'
    OUT_STREAM = 'STREAMLINES'
    OUT_OUTLINE = 'OUTLINE'
    OUT_DRAIN = 'DRAIN'
    OUT_RASTER = 'HEAD_RASTER'

    # ------------------------------------------------------------------
    def tr(self, text):
        return QCoreApplication.translate('FlowNet', text)

    def createInstance(self):
        return FlowNetAlgorithm()

    def name(self):
        return 'flownet'

    def displayName(self):
        return self.tr('Flow net from head and stream function grids')

    def group(self):
        return self.tr('Groundwater')

    def groupId(self):
        return 'groundwater'

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), 'icon.svg'))

    def shortHelpString(self):
        return self.tr(
            '<p>Builds a flow net from the two ESRI ASCII grids written by the '
            'Tile Flow Net Excel workbook: <b>FreeSurface_Head.asc</b> and '
            '<b>FreeSurface_Psi.asc</b> (drainage), or <b>Subirrigation_Head.asc</b> '
            'and <b>Subirrigation_Psi.asc</b> (subirrigation): head in ft and stream '
            'function in ft&sup2;/day. Use the two files from the same run. For '
            'subirrigation the stream function is negative (flow away from the '
            'drain); the streamlines are spaced by its size.</p>'
            '<p><b>Equipotentials</b> are contours of head, splitting the head '
            'range into equal drops. <b>Streamlines</b> are contours of the '
            'stream function, either in equal flow channels or, if K is given, '
            'spaced so that &Delta;&Psi; = K &middot; &Delta;H, which makes the '
            'cells curvilinear squares at true scale (the last channel is then '
            'usually a partial one).</p>'
            '<p><b>Vertical exaggeration</b> multiplies every elevation (default '
            '10). The section is only a few feet deep and tens of feet wide, so '
            'without it the net is a thin strip. With exaggeration the squares '
            'and right angles of the net are stretched vertically by the same '
            'factor; set it to 1 to check them.</p>'
            '<p><b>Mirror</b> reflects the half-section about the midpoint to '
            'show the full spacing from drain to drain.</p>'
            '<p>Coordinates are local: x in ft from the midpoint, y = height '
            'above the impermeable layer in ft &times; exaggeration. The CRS is '
            'only a label; pick one with feet as its unit if you want scale bars '
            'and measurements in feet.</p>'
            '<p>The stream-function grid is blank inside the drain, so the '
            'streamlines end at the drain\'s edge; the <b>Drain</b> output draws '
            'those nodes as a polygon.</p>'
            '<p>The optional raster output is an exaggerated GeoTIFF of head, '
            'for colour shading under the net.</p>')

    # ------------------------------------------------------------------
    def initAlgorithm(self, config=None):
        asc = 'ESRI ASCII grid (*.asc);;All files (*.*)'
        self.addParameter(QgsProcessingParameterFile(
            self.HEAD, self.tr('Head grid (FreeSurface_Head.asc or Subirrigation_Head.asc)'),
            behavior=QgsProcessingParameterFile.File, fileFilter=asc))
        self.addParameter(QgsProcessingParameterFile(
            self.PSI, self.tr('Stream function grid (FreeSurface_Psi.asc or Subirrigation_Psi.asc)'),
            behavior=QgsProcessingParameterFile.File, fileFilter=asc))
        self.addParameter(QgsProcessingParameterNumber(
            self.EXAG, self.tr('Vertical exaggeration factor'),
            type=QgsProcessingParameterNumber.Double, defaultValue=10.0,
            minValue=0.01))
        self.addParameter(QgsProcessingParameterNumber(
            self.NDROPS, self.tr('Number of equal head drops (equipotential intervals)'),
            type=QgsProcessingParameterNumber.Integer, defaultValue=10,
            minValue=2, maxValue=500))
        self.addParameter(QgsProcessingParameterNumber(
            self.KSQUARE,
            self.tr('K for a square flow net, in/hr as in the workbook '
                    '(0 = use the number of flow channels below)'),
            type=QgsProcessingParameterNumber.Double, defaultValue=0.0,
            minValue=0.0))
        self.addParameter(QgsProcessingParameterNumber(
            self.NCHAN, self.tr('Number of equal flow channels (used when K = 0)'),
            type=QgsProcessingParameterNumber.Integer, defaultValue=10,
            minValue=2, maxValue=500))
        self.addParameter(QgsProcessingParameterBoolean(
            self.MIRROR, self.tr('Mirror about the midpoint (show drain to drain)'),
            defaultValue=True))
        self.addParameter(QgsProcessingParameterCrs(
            self.CRS, self.tr('CRS to label the output with (coordinates are local ft)'),
            defaultValue='ProjectCrs'))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUT_EQUI, self.tr('Equipotentials'), QgsProcessing.TypeVectorLine))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUT_STREAM, self.tr('Streamlines'), QgsProcessing.TypeVectorLine))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUT_OUTLINE, self.tr('Section outline (water table, base, drain plane)'),
            QgsProcessing.TypeVectorLine))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUT_DRAIN, self.tr('Drain'), QgsProcessing.TypeVectorPolygon))
        self.addParameter(QgsProcessingParameterRasterDestination(
            self.OUT_RASTER, self.tr('Head raster, exaggerated (optional)'),
            optional=True, createByDefault=False))

    # ------------------------------------------------------------------
    def _fields(self):
        f = QgsFields()
        f.append(QgsField('id', QVariant.Int))
        f.append(QgsField('kind', QVariant.String))
        f.append(QgsField('value', QVariant.Double))
        return f

    def _style_on_load(self, context, dest_id, kind):
        if dest_id and context.willLoadLayerOnCompletion(dest_id):
            context.layerToLoadOnCompletionDetails(dest_id).setPostProcessor(FlowNetStyler(kind))

    def _write_contours(self, sink, lines, kind, feedback):
        n = 0
        for value, wkb in lines:
            if feedback.isCanceled():
                break
            g = QgsGeometry()
            g.fromWkb(wkb)
            if g.isEmpty():
                continue
            parts = g.asGeometryCollection() if g.isMultipart() else [g]
            for part in parts:
                feat = QgsFeature()
                feat.setGeometry(part)
                n += 1
                feat.setAttributes([n, kind, float(value)])
                sink.addFeature(feat, QgsFeatureSink.FastInsert)
        return n

    # ------------------------------------------------------------------
    def processAlgorithm(self, parameters, context, feedback):
        head_path = self.parameterAsFile(parameters, self.HEAD, context)
        psi_path = self.parameterAsFile(parameters, self.PSI, context)
        E = self.parameterAsDouble(parameters, self.EXAG, context)
        n_drops = self.parameterAsInt(parameters, self.NDROPS, context)
        k_inhr = self.parameterAsDouble(parameters, self.KSQUARE, context)
        n_chan = self.parameterAsInt(parameters, self.NCHAN, context)
        mirror = self.parameterAsBool(parameters, self.MIRROR, context)
        crs = self.parameterAsCrs(parameters, self.CRS, context)

        try:
            head = core.read_asc(head_path)
            psi = core.read_asc(psi_path)
            core.check_same_grid(head, psi)
            hlev, dh, hmin, hmax = core.head_levels(head, n_drops)
            k_ftday = 2.0 * k_inhr          # 1 in/hr = 24 in/day = 2 ft/day
            plev, dpsi, pmax = core.psi_levels(psi, n_chan, dh, k_ftday)
        except core.GridError as e:
            raise QgsProcessingException(str(e))

        feedback.pushInfo('Grid: %d x %d nodes, dx = %g ft, dz = %g ft'
                          % (head['ncols'], head['nrows'], head['dx'], head['dy']))
        feedback.pushInfo('Head %.4f to %.4f ft: %d drops of %.4f ft'
                          % (hmin, hmax, n_drops, dh))
        if k_ftday > 0:
            feedback.pushInfo('Square net, K = %g in/hr = %g ft/day: |dPsi| = K dH = %.5f ft2/day, '
                              '%.2f flow channels (|Psi| max %.5f ft2/day)'
                              % (k_inhr, k_ftday, abs(dpsi), abs(pmax / dpsi), abs(pmax)))
            if not plev:
                feedback.reportError('With this K and number of head drops, dPsi is larger '
                                     'than the whole stream-function range, so there are no '
                                     'streamlines. Use more head drops, or K = 0.')
        else:
            feedback.pushInfo('%d equal flow channels of %.5f ft2/day (|Psi| max %.5f ft2/day)'
                              % (n_chan, abs(dpsi), abs(pmax)))
        if pmax > 0:
            feedback.pushInfo('Psi max = %.5f ft2/day per ft of drain: close to q * S, the total '
                              'recharge to the half-section, all of which reaches the drain.' % pmax)
        else:
            feedback.pushInfo('Psi min = %.5f ft2/day per ft of drain (subirrigation: flow away from '
                              'the drain): close to minus the ET supplied to the half-section.' % pmax)
        feedback.pushInfo('Vertical exaggeration: %g' % E)

        # equipotentials
        fields = self._fields()
        sink_e, id_e = self.parameterAsSink(parameters, self.OUT_EQUI, context,
                                            fields, QgsWkbTypes.LineString, crs)
        if sink_e is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUT_EQUI))
        feedback.setProgressText(self.tr('Contouring head'))
        n_e = self._write_contours(sink_e, core.contour_lines(head, hlev, E, mirror),
                                   'equipotential', feedback)
        feedback.setProgress(40)

        # streamlines
        sink_s, id_s = self.parameterAsSink(parameters, self.OUT_STREAM, context,
                                            fields, QgsWkbTypes.LineString, crs)
        if sink_s is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUT_STREAM))
        feedback.setProgressText(self.tr('Contouring stream function'))
        n_s = self._write_contours(sink_s, core.contour_lines(psi, plev, E, mirror),
                                   'streamline', feedback)
        feedback.setProgress(80)

        # outline
        sink_o, id_o = self.parameterAsSink(parameters, self.OUT_OUTLINE, context,
                                            fields, QgsWkbTypes.LineString, crs)
        if sink_o is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUT_OUTLINE))
        try:
            pts, _wt = core.outline_coords(head, E, mirror)
        except core.GridError as e:
            raise QgsProcessingException(str(e))
        feat = QgsFeature()
        feat.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in pts]))
        feat.setAttributes([1, 'outline', None])
        sink_o.addFeature(feat, QgsFeatureSink.FastInsert)

        # drain: the nodes that are wet in the head grid but blank in the
        # stream function (convex hull of each side when mirrored)
        sink_d, id_d = self.parameterAsSink(parameters, self.OUT_DRAIN, context,
                                            fields, QgsWkbTypes.Polygon, crs)
        if sink_d is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUT_DRAIN))
        dpts = core.drain_points(head, psi, E, mirror)
        if not dpts:
            feedback.reportError('No drain nodes found (the stream-function grid has no hole '
                                 'where the head grid has values). The files may come from an '
                                 'older version of the macro; streamlines may not end at a drain.')
        else:
            x_mid = head['x0']
            for side in ((lambda p: p[0] >= x_mid), (lambda p: p[0] < x_mid)):
                pts = [QgsPointXY(px, py) for px, py in dpts if side((px, py))]
                if len(pts) >= 3:
                    hull = QgsGeometry.fromMultiPointXY(pts).convexHull()
                elif pts:
                    hull = QgsGeometry.fromMultiPointXY(pts).buffer(head['dx'] / 2, 8)
                else:
                    continue
                f = QgsFeature()
                f.setGeometry(hull)
                f.setAttributes([1, 'drain', None])
                sink_d.addFeature(f, QgsFeatureSink.FastInsert)

        # optional exaggerated head raster
        results = {self.OUT_EQUI: id_e, self.OUT_STREAM: id_s, self.OUT_OUTLINE: id_o,
                   self.OUT_DRAIN: id_d}
        raster_path = self.parameterAsOutputLayer(parameters, self.OUT_RASTER, context)
        if raster_path:
            core.write_geotiff(raster_path, head, E, mirror,
                               crs.toWkt() if crs.isValid() else '')
            results[self.OUT_RASTER] = raster_path
        feedback.setProgress(100)
        feedback.pushInfo('%d equipotential lines, %d streamlines' % (n_e, n_s))

        self._style_on_load(context, id_e, 'equipotential')
        self._style_on_load(context, id_s, 'streamline')
        self._style_on_load(context, id_o, 'outline')
        self._style_on_load(context, id_d, 'drain')
        return results
