# -*- coding: utf-8 -*-


def classFactory(iface):
    from .plugin import ValleyPlugin
    return ValleyPlugin(iface)
