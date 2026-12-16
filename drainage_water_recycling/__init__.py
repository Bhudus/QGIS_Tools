def classFactory(iface):  # noqa: N802 (QGIS entry point)
    from .plugin import DrainageWaterRecyclingPlugin
    return DrainageWaterRecyclingPlugin(iface)
