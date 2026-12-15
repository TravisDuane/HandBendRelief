"""
commands/BendRelief/entry.py
Registers the Bend Relief button in Solid > Create panel.
v0.0.66
"""

import os
import adsk.core
import adsk.fusion
import traceback

from . import command as BendReliefCommand

_handlers  = []
_button_id = "HandBendRelief_Cmd"
_app = _ui = None


def start():
    global _app, _ui
    _app = adsk.core.Application.get()
    _ui  = _app.userInterface

    cmd_defs = _ui.commandDefinitions
    existing = cmd_defs.itemById(_button_id)
    if existing:
        existing.deleteMe()

    icon_dir = os.path.join(os.path.dirname(__file__), "resources")

    cmd_def = cmd_defs.addButtonDefinition(
        _button_id,
        "Hand Bend Relief",
        "Cut bend-relief slots centred on a sketch bend line so flat "
        "sheet metal can be cleanly hand-bent.\n\n"
        "Draw your bend line in a sketch on the flat face, select it, "
        "then set thickness and slot spacing.",
        icon_dir if os.path.isdir(icon_dir) else ""
    )

    on_created = BendReliefCommand.CommandCreatedHandler()
    cmd_def.commandCreated.add(on_created)
    _handlers.append(on_created)

    # Add to Solid > Create panel
    solid_ws = _ui.workspaces.itemById("FusionSolidEnvironment")
    if solid_ws:
        panel = solid_ws.toolbarPanels.itemById("SolidCreatePanel")
        if panel and not panel.controls.itemById(_button_id):
            panel.controls.addCommand(cmd_def)


def stop():
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui  = _app.userInterface
        solid_ws = _ui.workspaces.itemById("FusionSolidEnvironment")
        if solid_ws:
            panel = solid_ws.toolbarPanels.itemById("SolidCreatePanel")
            if panel:
                ctrl = panel.controls.itemById(_button_id)
                if ctrl:
                    ctrl.deleteMe()
        cmd_def = _ui.commandDefinitions.itemById(_button_id)
        if cmd_def:
            cmd_def.deleteMe()
    except Exception:
        pass
