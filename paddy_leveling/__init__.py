# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import LevelingPlugin
    return LevelingPlugin(iface)
