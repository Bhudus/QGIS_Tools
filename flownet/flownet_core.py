# -*- coding: utf-8 -*-
"""
Numerical core of the Flow Net plugin.  No QGIS imports here, so it can be
tested on its own; GDAL is imported only where it is needed (it is always
present inside QGIS).

Grids are the node-registered ESRI ASCII files written by FreeSurface.bas:
    ncols, nrows, xllcenter, yllcenter, dx, dy (or cellsize), NODATA_value,
    then the rows from the TOP down.
Internally a grid is kept with row 0 at the BOTTOM (z = 0, the impermeable
layer), so data[j, i] is the node at x = x0 + i*dx, z = y0 + j*dy.
"""
import math
import numpy as np


class GridError(Exception):
    pass


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------
def read_asc(path):
    """Read an ESRI ASCII grid (CELLSIZE or DX/DY, corner or centre
    origin).  Returns a dict with x0, y0 (lower-left NODE), dx, dy, nodata,
    data (nrows x ncols, row 0 = bottom) and wet (boolean mask)."""
    with open(path, 'r') as f:
        text = f.read()
    tokens = text.split()
    hdr = {}
    k = 0
    keys = ('ncols', 'nrows', 'xllcorner', 'yllcorner', 'xllcenter',
            'yllcenter', 'cellsize', 'dx', 'dy', 'nodata_value')
    while k + 1 < len(tokens) and tokens[k].lower() in keys:
        hdr[tokens[k].lower()] = float(tokens[k + 1])
        k += 2
    for need in ('ncols', 'nrows'):
        if need not in hdr:
            raise GridError('%s: header has no %s line' % (path, need))
    nc, nr = int(hdr['ncols']), int(hdr['nrows'])
    if 'dx' in hdr and 'dy' in hdr:
        dx, dy = hdr['dx'], hdr['dy']
    elif 'cellsize' in hdr:
        dx = dy = hdr['cellsize']
    else:
        raise GridError('%s: header has neither CELLSIZE nor DX/DY' % path)
    if 'xllcenter' in hdr:
        x0 = hdr['xllcenter']
    elif 'xllcorner' in hdr:
        x0 = hdr['xllcorner'] + dx / 2.0
    else:
        raise GridError('%s: header has no xllcenter/xllcorner' % path)
    if 'yllcenter' in hdr:
        y0 = hdr['yllcenter']
    elif 'yllcorner' in hdr:
        y0 = hdr['yllcorner'] + dy / 2.0
    else:
        raise GridError('%s: header has no yllcenter/yllcorner' % path)
    nodata = hdr.get('nodata_value', -9999.0)
    vals = np.array(tokens[k:], dtype=float)
    if vals.size != nc * nr:
        raise GridError('%s: expected %d values (%d x %d), found %d'
                        % (path, nc * nr, nc, nr, vals.size))
    data = vals.reshape(nr, nc)[::-1, :].copy()      # row 0 = bottom
    wet = data != nodata
    return dict(path=path, ncols=nc, nrows=nr, x0=x0, y0=y0, dx=dx, dy=dy,
                nodata=nodata, data=data, wet=wet)


def check_same_grid(a, b):
    """The head and stream-function grids must be the same grid."""
    tol = 1e-6
    if (a['ncols'], a['nrows']) != (b['ncols'], b['nrows']):
        raise GridError('The two grids differ in size: %d x %d and %d x %d. '
                        'Use the head and Psi files from the same run.'
                        % (a['ncols'], a['nrows'], b['ncols'], b['nrows']))
    for key in ('x0', 'y0', 'dx', 'dy'):
        if abs(a[key] - b[key]) > tol * max(1.0, abs(a[key])):
            raise GridError('The two grids differ in %s (%g and %g). Use the '
                            'head and Psi files from the same run.'
                            % (key, a[key], b[key]))
    # The stream function is blank inside the drain (it is not defined in a
    # sink), so its wet area is the head's wet area minus the drain nodes.
    if np.any(b['wet'] & ~a['wet']):
        raise GridError('The stream-function grid has values where the head grid '
                        'is blank. Use the head and Psi files from the same run.')


# --------------------------------------------------------------------------
# contour levels
# --------------------------------------------------------------------------
def drain_points(head, psi, exaggeration, mirror):
    """Nodes inside the drain: wet in the head grid, blank in the stream
    function grid (FreeSurface.bas leaves Psi blank inside the drain).
    Returns (x, y) display coordinates, mirrored as well if asked."""
    mask = head['wet'] & ~psi['wet']
    jj, ii = np.nonzero(mask)
    pts = [(head['x0'] + head['dx'] * i, (head['y0'] + head['dy'] * j) * exaggeration)
           for j, i in zip(jj, ii)]
    if mirror:
        pts += [(2 * head['x0'] - xx, yy) for xx, yy in pts]
    return [(float(a), float(b)) for a, b in pts]


def head_levels(head, n_drops):
    """Equipotential levels: the head range on the wet nodes split into
    n_drops equal drops.  The end values (drain head and the head at the
    midpoint of the water table) are boundaries, not contours, so the
    n_drops - 1 interior levels are returned, with the interval."""
    v = head['data'][head['wet']]
    hmin, hmax = float(v.min()), float(v.max())
    if hmax <= hmin:
        raise GridError('The head grid is flat (%g); nothing to contour.' % hmin)
    dh = (hmax - hmin) / n_drops
    return [hmin + k * dh for k in range(1, n_drops)], dh, hmin, hmax


def psi_levels(psi, n_channels, dh=None, k_square=0.0):
    """Streamline levels.  The stream function is 0 on the impermeable layer
    and the midpoint plane; for drainage it rises to the total recharge to
    the half-section (q * S) at the water table next to the drain, for
    subirrigation (flow away from the drain) it falls to minus the total
    supply.  The levels run toward whichever extreme is larger in size.
      k_square > 0: square flow net, |dPsi| = K * dH (K in the units of
                    Psi / head, i.e. ft/day), so cells are curvilinear
                    squares AT TRUE SCALE; the last flow channel is usually
                    partial.
      k_square = 0: n_channels equal flow channels.
    Returns levels, dPsi (signed), psi_ext (the extreme, signed)."""
    v = psi['data'][psi['wet']]
    pmax, pmin = float(v.max()), float(v.min())
    pext = pmin if abs(pmin) > abs(pmax) else pmax
    if pext == 0:
        raise GridError('The stream function is zero everywhere; nothing to '
                        'contour.')
    sign = 1.0 if pext > 0 else -1.0
    if k_square and k_square > 0:
        if dh is None:
            raise GridError('A square net needs the head interval.')
        dpsi = sign * k_square * dh
        n = int(math.floor(abs(pext) / abs(dpsi) + 1e-9))
        levels = [k * dpsi for k in range(1, n + 1) if abs(k * dpsi) < abs(pext) * (1 - 1e-9)]
    else:
        dpsi = pext / n_channels
        levels = [k * dpsi for k in range(1, n_channels)]
    return levels, dpsi, pext


# --------------------------------------------------------------------------
# geometry helpers (exaggeration and mirroring)
# --------------------------------------------------------------------------
def display_array(grid, mirror):
    """Values and node x positions for display.  With mirror=True the
    half-section (midpoint at x = x0, drain at the right) is reflected about
    the midpoint, giving the full spacing from drain to drain; the midpoint
    column is not duplicated."""
    d = grid['data']
    xs = grid['x0'] + grid['dx'] * np.arange(grid['ncols'])
    if not mirror:
        return d, grid['wet'], xs
    left = d[:, :0:-1]                      # columns n-1 .. 1, reversed
    wl = grid['wet'][:, :0:-1]
    xl = 2 * grid['x0'] - xs[:0:-1]
    return (np.hstack([left, d]), np.hstack([wl, grid['wet']]),
            np.concatenate([xl, xs]))


def geotransform(grid, xs, exaggeration):
    """GDAL geotransform for a node-registered display grid: each pixel is
    centred on a node; the vertical axis is multiplied by the exaggeration."""
    dyE = grid['dy'] * exaggeration
    ytop = (grid['y0'] + grid['dy'] * (grid['nrows'] - 1)) * exaggeration
    return (float(xs[0]) - grid['dx'] / 2.0, grid['dx'], 0.0,
            ytop + dyE / 2.0, 0.0, -dyE)


def outline_coords(head, exaggeration, mirror):
    """Closed outline of the saturated section: impermeable layer, drain
    plane(s) and the water table.  On the water table the pressure head is
    zero, so the head at the top wet node of each column IS the water-table
    elevation; that is used instead of the node's grid elevation, which can
    sit up to one dy below the surface.  Returns a list of (x, y) in
    display coordinates (y exaggerated)."""
    d, wet = head['data'], head['wet']
    nc = head['ncols']
    xs = head['x0'] + head['dx'] * np.arange(nc)
    wt = []
    for i in range(nc):
        rows = np.nonzero(wet[:, i])[0]
        if rows.size == 0:
            raise GridError('Column %d of the head grid has no wet nodes.' % (i + 1))
        wt.append(float(d[rows.max(), i]))
    E = exaggeration
    zb = head['y0'] * E
    if not mirror:
        pts = [(xs[0], zb), (xs[-1], zb)]
        pts += [(xs[i], wt[i] * E) for i in range(nc - 1, -1, -1)]
        pts.append((xs[0], zb))
    else:
        xm = 2 * head['x0'] - xs                    # mirrored x
        pts = [(xm[-1], zb), (xs[-1], zb)]
        pts += [(xs[i], wt[i] * E) for i in range(nc - 1, -1, -1)]
        pts += [(xm[i], wt[i] * E) for i in range(1, nc)]
        pts.append((xm[-1], zb))
    return [(float(a), float(b)) for a, b in pts], wt


# --------------------------------------------------------------------------
# GDAL: contouring and raster output
# --------------------------------------------------------------------------
NODATA_OUT = -9999.0


def mem_dataset(grid, exaggeration, mirror):
    """An in-memory GDAL raster of the (optionally mirrored) grid with the
    exaggerated, node-centred geotransform.  Dry nodes are NoData."""
    from osgeo import gdal
    d, wet, xs = display_array(grid, mirror)
    arr = np.where(wet, d, NODATA_OUT)[::-1, :]   # GDAL wants the top row first
    ds = gdal.GetDriverByName('MEM').Create('', arr.shape[1], arr.shape[0], 1,
                                            gdal.GDT_Float64)
    ds.SetGeoTransform(geotransform(grid, xs, exaggeration))
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(NODATA_OUT)
    band.WriteArray(arr)
    return ds


def contour_lines(grid, levels, exaggeration, mirror):
    """Contour the grid at the given levels with GDAL.  Returns a list of
    (level, wkb_bytes) linestrings in display coordinates.  GDAL treats
    each pixel centre as a sample point, which matches the node-registered
    grid, and does not contour across NoData."""
    from osgeo import gdal, ogr
    if not levels:
        return []
    ds = mem_dataset(grid, exaggeration, mirror)
    drv = ogr.GetDriverByName('Memory')
    src = drv.CreateDataSource('contours')
    lyr = src.CreateLayer('c', geom_type=ogr.wkbLineString)
    lyr.CreateField(ogr.FieldDefn('id', ogr.OFTInteger))
    lyr.CreateField(ogr.FieldDefn('value', ogr.OFTReal))
    gdal.ContourGenerate(ds.GetRasterBand(1), 0.0, 0.0, list(levels), 1,
                         NODATA_OUT, lyr, 0, 1)
    out = []
    lyr.ResetReading()
    for f in lyr:
        g = f.GetGeometryRef()
        if g is None or g.IsEmpty():
            continue
        out.append((f.GetField('value'), bytes(g.ExportToWkb())))
    return out


def write_geotiff(path, grid, exaggeration, mirror, projection_wkt=''):
    """Exaggerated (and optionally mirrored) copy of a grid as a GeoTIFF,
    for shading under the flow net."""
    from osgeo import gdal
    mem = mem_dataset(grid, exaggeration, mirror)
    if projection_wkt:
        mem.SetProjection(projection_wkt)
    out = gdal.GetDriverByName('GTiff').CreateCopy(path, mem)
    out = None          # close the file so QGIS can open it
