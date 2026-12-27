"""Finds out which protocol a data plugin is for, without having to import it."""

import ast
import importlib.util
import logging
from importlib.machinery import ModuleSpec, PathFinder
from importlib.metadata import EntryPoint
from typing import Optional

logger = logging.getLogger(__name__)


def _find_spec(module_name: str) -> Optional[ModuleSpec]:
    """Locate a module. Unlike importlib.util.find_spec(), this does not import the packages which contain it."""
    name, *submodules = module_name.split(".")
    spec = importlib.util.find_spec(name)
    for submodule in submodules:
        if spec is None or spec.submodule_search_locations is None:
            return None
        name = f"{name}.{submodule}"
        spec = PathFinder.find_spec(name, spec.submodule_search_locations)
    return spec


def get_declared_protocol(entry: EntryPoint) -> Optional[str]:
    """
    Get the protocol of the data plugin class that an entry point refers to, by looking at its source code.

    Parameters
    ----------
    entry : EntryPoint
        An entry point of a data plugin.

    Returns
    -------
    str or None
        None if the protocol can't be determined with certainty. This is the case if the class is not defined at the top
        level of the module, or if its ``protocol`` is anything other than a string literal. The only way to know the
        protocol is to load the entry point then.
    """
    try:
        spec = _find_spec(entry.module)
        tree = ast.parse(spec.loader.get_source(spec.name))
    except Exception:
        logger.debug("Unable to inspect the source code of %s", entry.value, exc_info=True)
        return None

    # Anything ambiguous is not worth the risk, so there must be exactly one class and one assignment to look at.
    classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == entry.attr]
    if len(classes) != 1 or classes[0] not in tree.body or classes[0].decorator_list:
        return None
    names = [node for node in ast.walk(classes[0]) if isinstance(node, ast.Name) and node.id == "protocol"]
    if len(names) != 1:
        return None
    for statement in classes[0].body:
        if isinstance(statement, ast.Assign) and names[0] in statement.targets:
            if isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str):
                return statement.value.value or None
    return None
