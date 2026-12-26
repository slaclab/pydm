import importlib.util
import logging
import os

from pydm.data_plugins.plugin import PyDMPlugin

logger = logging.getLogger(__name__)


class LazyP4PPlugin(PyDMPlugin):
    """
    Provides P4PPlugin's connections, without importing p4p until the first pva channel is connected.

    Importing p4p and creating its context is slow, and many displays never use pvAccess.
    """

    # NOTE: protocol is intentionally "None" so that this is only used if it is chosen as the PVAPlugin below.
    protocol = None

    @staticmethod
    def _load_plugin_class():
        from pydm.data_plugins.epics_plugins.p4p_plugin_component import P4PPlugin

        if P4PPlugin.context is None:
            # The context shared by all connections is created along with the first instance of the plugin.
            P4PPlugin()
        return P4PPlugin

    @property
    def connection_class(self):
        return self._load_plugin_class().connection_class

    @property
    def context(self):
        return self._load_plugin_class().context


# This file gives us flexibility in allowing multiple options for pvAccess plugins in the future if needed.
PVA_LIB = os.getenv("PYDM_PVA_LIB", "").upper()
PVAPlugin = None
if PVA_LIB == "P4P" or not PVA_LIB:
    if importlib.util.find_spec("p4p") is not None:
        PVAPlugin = LazyP4PPlugin
    else:
        logger.info("No PVAccess Python library available. Ignoring pva plugin.")
elif PVA_LIB == "PVAPY":
    logger.error("PVAPY is not currently supported by PyDM")

if PVAPlugin:
    PVAPlugin.protocol = "pva"
