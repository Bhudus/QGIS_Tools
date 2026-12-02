"""Small client for USDA-NRCS Soil Data Access (SDA), the database behind Web Soil Survey."""
import json

SDA_URL = "https://sdmdataaccess.sc.egov.usda.gov/tabular/post.rest"


class SdaError(Exception):
    pass


def _enum(owner, name, scope):
    """Return an enum member that may be unscoped (Qt5) or scoped (Qt6)."""
    value = getattr(owner, name, None)
    if value is None:
        value = getattr(getattr(owner, scope), name)
    return value


def run_query(sql, feedback=None):
    """POST a query to SDA and return a list of dicts, one per row."""
    body = json.dumps({"query": sql, "format": "JSON+COLUMNNAME"}).encode("utf-8")
    content = _post_qgis(body, feedback)
    if not content.strip():
        return []
    try:
        data = json.loads(content)
    except ValueError:
        raise SdaError("Soil Data Access returned an unexpected response:\n" + content[:500])
    table = data.get("Table") if isinstance(data, dict) else None
    if not table:
        return []
    header = table[0]
    return [dict(zip(header, row)) for row in table[1:]]


def _post_qgis(body, feedback):
    """Use QGIS's network stack so proxy and SSL settings from QGIS Options apply."""
    from qgis.core import QgsBlockingNetworkRequest
    from qgis.PyQt.QtCore import QByteArray, QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest

    req = QNetworkRequest(QUrl(SDA_URL))
    req.setHeader(_enum(QNetworkRequest, "ContentTypeHeader", "KnownHeaders"), "application/json")
    blocking = QgsBlockingNetworkRequest()
    err = blocking.post(req, QByteArray(body), True, feedback)
    reply = blocking.reply()
    content = bytes(reply.content().data()).decode("utf-8", "replace")
    if err != _enum(QgsBlockingNetworkRequest, "NoError", "ErrorCode"):
        detail = content.strip()[:800] or blocking.errorMessage()
        raise SdaError("Soil Data Access request failed: " + detail)
    return content


def _keys(cokeys):
    return ",".join(str(int(k)) for k in cokeys)


def clipped_mapunits_sql(wkt):
    """Clip SSURGO map units to a WGS84 polygon; join the dominant component
    and the map unit's annual minimum water table and bedrock depths (cm)."""
    return f"""
~DeclareGeometry(@aoi)~
select @aoi = geometry::STGeomFromText('{wkt}', 4326).MakeValid()
~DeclareIdGeomTable(@outTable)~
~GetClippedMapunits(@aoi,polygon,geo,@outTable)~
select t.id as mukey, mu.musym, mu.muname,
  c.cokey, c.compname, c.comppct_r, c.drainagecl, c.hydgrp,
  ma.wtdepannmin, ma.brockdepmin,
  t.geom.STAsText() as wkt
from @outTable t
join mapunit mu on mu.mukey = t.id
left join muaggatt ma on ma.mukey = t.id
outer apply (select top 1 c2.* from component c2
             where c2.mukey = t.id order by c2.comppct_r desc, c2.cokey) c
"""


def horizons_sql(cokeys):
    """Horizon depths (cm), names, Ksat (um/s), particle size and representative texture."""
    return f"""
select h.cokey, h.chkey, h.hzname, h.hzdept_r, h.hzdepb_r, h.ksat_r, h.claytotal_r,
  (select top 1 tg.texdesc from chtexturegrp tg
   where tg.chkey = h.chkey and tg.rvindicator = 'Yes') as texdesc
from chorizon h
where h.cokey in ({_keys(cokeys)})
order by h.cokey, h.hzdept_r
"""


def structure_sql(cokeys):
    """Representative structure and moist rupture resistance (consistence) of each horizon."""
    return f"""
select h.chkey,
  (select top 1 sg.structgrpname from chstructgrp sg
   where sg.chkey = h.chkey and sg.rvindicator = 'Yes') as structure,
  (select top 1 cs.rupresblkmst from chconsistence cs
   where cs.chkey = h.chkey and cs.rvindicator = 'Yes') as consist
from chorizon h
where h.cokey in ({_keys(cokeys)})
"""


def water_table_sql(cokeys):
    """Seasonal high water table: shallowest 'Wet' soil moisture depth (cm) in any month."""
    return f"""
select cm.cokey, min(sm.soimoistdept_r) as shwt_cm
from comonth cm
join cosoilmoist sm on sm.comonthkey = cm.comonthkey
where cm.cokey in ({_keys(cokeys)}) and sm.soimoiststat = 'Wet' and sm.soimoistdept_r is not null
group by cm.cokey
"""


def restrictions_sql(cokeys):
    """Every restrictive layer with its depth (cm) and kind."""
    return f"""
select cokey, reskind, resdept_r
from corestrictions
where cokey in ({_keys(cokeys)}) and resdept_r is not null
order by cokey, resdept_r
"""


def parent_material_sql(cokeys):
    """Representative parent material group name."""
    return f"""
select cokey, pmgroupname
from copmgrp
where cokey in ({_keys(cokeys)}) and rvindicator = 'Yes'
"""


SEPTIC_RULE = "ENG - Septic Tank Absorption Fields"


def septic_interp_sql(cokeys):
    """NRCS Septic Tank Absorption Fields rating class and its main reasons."""
    return f"""
select cokey, ruledepth, rulename, interphrc, interphr
from cointerp
where cokey in ({_keys(cokeys)}) and mrulename = '{SEPTIC_RULE}'
  and (ruledepth = 0 or (ruledepth = 1 and interphr > 0))
order by cokey, ruledepth, interphr desc
"""
