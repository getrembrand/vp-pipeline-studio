"""How Whisper names the layers of a stage take.

Each take is recorded as four clips, one folder per layer::

    <day>/CAM A/COMP/BEKASI_AI_CAM1-COMP-A001_0004.mov    the composite made on stage
    <day>/CAM A/MATTE/BEKASI_AI_CAM1-MATTE-A001_0004.mov  the stage matte
    <day>/CAM A/BG/BEKASI_AI_CAM1-BG-A001_0004.mov        the background shown on stage
    <day>/CAM A/RAW/A001_12011318_C063.mov                the camera original

Comp, matte and background share a name and differ in one word, in the folder and in the
file name. The camera original has the camera's own name, so it cannot be found by name:
it is the clip in the RAW folder that was rolling at the same timecode.

The rule for the three named layers is the one in Whisper's own Resolve scripts
(``add_mattes_from_comp_bin.py``) and matches the stage test delivered on 4 Dec 2026.
"""

import re
from pathlib import PurePath

COMP = "COMP"
MATTE = "MATTE"
BACKGROUND = "BG"
RAW = "RAW"
_NAMED = (COMP, MATTE, BACKGROUND)


def layer_of(path: str) -> str | None:
    """Which named layer a file is, by the word in its name. None if it has none."""
    name = PurePath(path.replace("\\", "/")).name
    for layer in _NAMED:
        if re.search(rf"-{layer}-", name, flags=re.IGNORECASE):
            return layer
    return None


def sibling(path: str, layer: str) -> str | None:
    """The same take's file for another named layer. None if ``path`` is not a named layer."""
    current = layer_of(path)
    if current is None or layer not in _NAMED:
        return None
    parts = PurePath(path.replace("\\", "/")).parts
    renamed = [layer if part.upper() == current else part for part in parts[:-1]]
    name = re.sub(rf"-{current}-", f"-{layer}-", parts[-1], count=1, flags=re.IGNORECASE)
    return str(PurePath(*renamed, name))


def raw_folder(path: str) -> str | None:
    """The folder holding the camera originals of the same camera and day."""
    current = layer_of(path)
    if current is None:
        return None
    parts = PurePath(path.replace("\\", "/")).parts[:-1]
    if not any(part.upper() == current for part in parts):
        return None
    return str(PurePath(*(RAW if part.upper() == current else part for part in parts)))
