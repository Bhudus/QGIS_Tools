# -*- coding: utf-8 -*-
def classFactory(iface):
    from .flownet_plugin import FlowNetPlugin
    return FlowNetPlugin(iface)
