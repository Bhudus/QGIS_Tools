# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import CanalPlugin
    return CanalPlugin(iface)
