# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import SeepageSuitabilityPlugin
    return SeepageSuitabilityPlugin(iface)
