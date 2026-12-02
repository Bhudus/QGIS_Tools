def classFactory(iface):
    from .plugin import SsurgoSepticSoilPlugin
    return SsurgoSepticSoilPlugin(iface)
