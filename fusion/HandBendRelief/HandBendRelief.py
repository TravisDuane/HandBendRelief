"""
Hand Bend Relief Add-in  v0.0.66
=====================================
Cuts bend-relief slots centred on a sketch line so that flat sheet
metal can be hand-bent along that line without tearing or distortion.

"""

import adsk.core
import adsk.fusion
import traceback
import os
import sys

_dir = os.path.dirname(os.path.realpath(__file__))
if _dir not in sys.path:
    sys.path.insert(0, _dir)

# Fusion keeps imported modules cached between Stop/Run, so an updated
# command.py would not load until Fusion restarts. Drop our cached modules
# so every Run picks up the files currently on disk.
# Only modules loaded from a HandBendRelief folder are touched.
for _m, _mod in list(sys.modules.items()):
    try:
        _f = getattr(_mod, "__file__", "") or ""
        if "HandBendRelief" in _f and _m != __name__:
            del sys.modules[_m]
    except Exception:
        pass

try:
    # Relative import: Fusion loads add-ins as packages, so this always gets
    # THIS folder's code, even if another add-in (or an older copy of this
    # one) already loaded a module called "commands".
    from .commands.BendRelief import entry as BendReliefCmd
except ImportError:
    from commands.BendRelief import entry as BendReliefCmd

_commands = []
_app = None
_ui  = None


def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui  = _app.userInterface
        BendReliefCmd.start()
        _commands.append(BendReliefCmd)
    except Exception:
        if _ui:
            _ui.messageBox(f"HandBendRelief failed to start:\n{traceback.format_exc()}")


def stop(context):
    try:
        for cmd in _commands:
            cmd.stop()
        _commands.clear()
    except Exception:
        if _ui:
            _ui.messageBox(f"HandBendRelief failed to stop:\n{traceback.format_exc()}")
