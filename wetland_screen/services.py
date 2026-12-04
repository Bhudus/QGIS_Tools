"""Clients for the public map services used by the screen.

ArcGIS REST feature queries (NWI wetlands, NHD flowlines, FEMA flood zones) and
USDA-NRCS Soil Data Access (hydric soils). All requests go through QGIS's
network stack, so the proxy and SSL settings in QGIS Options apply.
"""
import json
import os
import tempfile
from urllib.parse import urlencode

NWI_URL = ("https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/"
           "Wetlands/MapServer/0/query")
NHD_URL = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/6/query"
NFHL_URL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/tabular/post.rest"

NHD_FTYPES = {336: "Canal/ditch", 334: "Connector", 420: "Underground conduit",
              428: "Pipeline", 460: "Stream/river", 558: "Artificial path",
              566: "Coastline"}


class ServiceError(Exception):
    pass


def _enum(owner, name, scope):
    value = getattr(owner, name, None)
    if value is None:
        value = getattr(getattr(owner, scope), name)
    return value


def _request(url, body=None, feedback=None, content_type=None):
    from qgis.core import QgsBlockingNetworkRequest
    from qgis.PyQt.QtCore import QByteArray, QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest

    req = QNetworkRequest(QUrl(url))
    if content_type:
        req.setHeader(_enum(QNetworkRequest, "ContentTypeHeader", "KnownHeaders"),
                      content_type)
    br = QgsBlockingNetworkRequest()
    if body is None:
        err = br.get(req, True, feedback)
    else:
        err = br.post(req, QByteArray(body), True, feedback)
    data = bytes(br.reply().content().data())
    if err != _enum(QgsBlockingNetworkRequest, "NoError", "ErrorCode"):
        detail = data.decode("utf-8", "replace").strip()[:400] or br.errorMessage()
        raise ServiceError(detail or "no response")
    return data


def _features_from_bytes(data):
    """(QgsGeometry in EPSG:4326, {lower-case field: value}) from GeoJSON or Esri JSON."""
    from qgis.core import QgsVectorLayer
    fd, path = tempfile.mkstemp(suffix=".json", prefix="wetland_screen_")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    try:
        lyr = QgsVectorLayer(path, "q", "ogr")
        if not lyr.isValid():
            return []
        names = [f.name() for f in lyr.fields()]
        out = []
        for f in lyr.getFeatures():
            attrs = {}
            for n in names:
                v = f[n]
                key = n.lower().split(".")[-1]          # "Wetlands.ATTRIBUTE" -> attribute
                attrs[key] = None if v is None or str(v) == "NULL" else v
            out.append((f.geometry(), attrs))
        del lyr
        return out
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def arcgis_query(url, bbox, feedback=None, page=1000, max_pages=100):
    """All features of a layer intersecting a WGS 84 box (xmin, ymin, xmax, ymax)."""
    base = {"where": "1=1", "geometry": "{:.7f},{:.7f},{:.7f},{:.7f}".format(*bbox),
            "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "outFields": "*",
            "returnGeometry": "true", "outSR": "4326", "f": "geojson"}
    out = []
    offset = 0
    paged = True
    for _ in range(max_pages):
        if feedback is not None and feedback.isCanceled():
            raise ServiceError("Cancelled.")
        q = dict(base)
        if paged:
            q.update({"resultOffset": str(offset), "resultRecordCount": str(page)})
        data = _request(url + "?" + urlencode(q), feedback=feedback)
        text = data[:2000].decode("utf-8", "replace")
        if '"error"' in text.replace(" ", "")[:50]:
            try:
                err = json.loads(data.decode("utf-8", "replace")).get("error", {})
            except ValueError:
                err = {}
            if paged:                          # server without pagination: one request
                paged = False
                continue
            raise ServiceError(err.get("message") or text[:300])
        feats = _features_from_bytes(data)
        out.extend(feats)
        more = b'"exceededTransferLimit":true' in data.replace(b" ", b"")
        if not paged or not (more or len(feats) >= page) or not feats:
            break
        offset += len(feats)
    return out


def sda_hydric_mapunits(wkt, feedback=None):
    """Soil map units clipped to a WGS 84 polygon, with their hydric percentage."""
    sql = f"""
~DeclareGeometry(@aoi)~
select @aoi = geometry::STGeomFromText('{wkt}', 4326).MakeValid()
~DeclareIdGeomTable(@outTable)~
~GetClippedMapunits(@aoi,polygon,geo,@outTable)~
select t.id as mukey, mu.musym, mu.muname, ma.hydclprs, ma.drclassdcd,
  t.geom.STAsText() as wkt
from @outTable t
join mapunit mu on mu.mukey = t.id
left join muaggatt ma on ma.mukey = t.id
"""
    body = json.dumps({"query": sql, "format": "JSON+COLUMNNAME"}).encode("utf-8")
    data = _request(SDA_URL, body, feedback, "application/json")
    text = data.decode("utf-8", "replace")
    if not text.strip():
        return []
    try:
        js = json.loads(text)
    except ValueError:
        raise ServiceError("Soil Data Access returned: " + text[:300])
    table = js.get("Table") if isinstance(js, dict) else None
    if not table:
        return []
    header = table[0]
    return [dict(zip(header, row)) for row in table[1:]]


ROSETTA_URL = "https://www.handbook60.org/api/v1/rosetta/{}"

# restrictive layers that are a change in texture, not a barrier to water
_NOT_BARRIERS = ("Abrupt textural change", "Strongly contrasting textural stratification")


def _sda_rows(sql, feedback=None):
    body = json.dumps({"query": sql, "format": "JSON+COLUMNNAME"}).encode("utf-8")
    data = _request(SDA_URL, body, feedback, "application/json")
    text = data.decode("utf-8", "replace")
    if not text.strip():
        return []
    try:
        js = json.loads(text)
    except ValueError:
        raise ServiceError("Soil Data Access returned: " + text[:300])
    table = js.get("Table") if isinstance(js, dict) else None
    if not table:
        return []
    header = table[0]
    return [dict(zip(header, row)) for row in table[1:]]


def sda_profiles(mukeys, min_pct=10, feedback=None):
    """Components of 10 percent or more of the map units, with their horizons and
    the depth of their shallowest restrictive layer that limits water movement.

    Returns {mukey: [{cokey, compname, comppct, taxsuborder, horizons:
    [(top, bottom, sand, silt, clay, bd), ...], restrict_cm}, ...]}.
    """
    keys = sorted({int(k) for k in mukeys if k not in (None, "")})
    if not keys:
        return {}
    comps = _sda_rows(
        "select mukey, cokey, compname, comppct_r, taxsuborder from component "
        "where mukey in ({}) and comppct_r >= {} order by mukey, comppct_r desc".format(
            ",".join(map(str, keys)), int(min_pct)), feedback)
    cokeys = sorted({int(c["cokey"]) for c in comps})
    out = {}
    if not cokeys:
        return out
    ck = ",".join(map(str, cokeys))
    hz = _sda_rows(
        "select cokey, hzdept_r, hzdepb_r, sandtotal_r, silttotal_r, claytotal_r, "
        "dbthirdbar_r from chorizon where cokey in ({}) order by cokey, hzdept_r".format(ck),
        feedback)
    nb = ",".join("'" + k + "'" for k in _NOT_BARRIERS)
    rs = _sda_rows(
        "select cokey, min(resdept_r) as resdept_r from corestrictions where cokey in ({}) "
        "and resdept_r is not null and (reskind is null or reskind not in ({})) "
        "group by cokey".format(ck, nb), feedback)
    restrict = {str(r["cokey"]): _num(r["resdept_r"]) for r in rs}
    horizons = {}
    for h in hz:
        horizons.setdefault(str(h["cokey"]), []).append(tuple(_num(h[k]) for k in (
            "hzdept_r", "hzdepb_r", "sandtotal_r", "silttotal_r", "claytotal_r", "dbthirdbar_r")))
    for c in comps:
        key = str(c["cokey"])
        out.setdefault(str(c["mukey"]), []).append({
            "cokey": key, "compname": c.get("compname") or "", "comppct": _num(c.get("comppct_r")),
            "taxsuborder": c.get("taxsuborder"), "horizons": horizons.get(key, []),
            "restrict_cm": restrict.get(key)})
    return out


def _num(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def rosetta(rows, version=1, feedback=None):
    """Rosetta van Genuchten parameters for [(sand, silt, clay, bd), ...] (one request).

    Returns the van_genuchten_params rows (theta_r, theta_s, log10 alpha, log10 n,
    log10 Ks cm/day, ...). Raises ServiceError if the service fails.
    """
    if not rows:
        return []
    body = json.dumps({"soildata": [[round(s, 2), round(si, 2), round(c, 2), round(bd, 3)]
                                    for s, si, c, bd in rows]}).encode("utf-8")
    data = _request(ROSETTA_URL.format(version), body, feedback, "application/json")
    try:
        js = json.loads(data.decode("utf-8", "replace"))
    except ValueError:
        raise ServiceError("Rosetta returned an unexpected response")
    vg = js.get("van_genuchten_params") if isinstance(js, dict) else None
    if not isinstance(vg, list) or len(vg) != len(rows):
        raise ServiceError("Rosetta returned an unexpected response")
    return vg
