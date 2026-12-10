"""Whisper's naming of the layers of a stage take."""

from vp_studio.domain import whisper_naming as naming

COMP = "/nas/e2e/CAM A/COMP/BEKASI_AI_CAM1-COMP-A001_0004.mov"


def test_layer_is_read_from_the_file_name() -> None:
    assert naming.layer_of(COMP) == "COMP"
    assert naming.layer_of("/x/BG/RF-bg-A001_0001.mov") == "BG"
    assert naming.layer_of("/nas/e2e/CAM A/RAW/A001_12011318_C063.mov") is None


def test_matte_and_background_share_the_comp_name() -> None:
    matte = "/nas/e2e/CAM A/MATTE/BEKASI_AI_CAM1-MATTE-A001_0004.mov"
    assert naming.sibling(COMP, "MATTE") == matte
    assert naming.sibling(COMP, "BG") == "/nas/e2e/CAM A/BG/BEKASI_AI_CAM1-BG-A001_0004.mov"
    assert naming.sibling(naming.sibling(COMP, "BG") or "", "COMP") == COMP


def test_windows_paths_are_understood() -> None:
    path = r"D:\\e2e\\CAM B\\COMP\\BEKASI_AI_CAM2-COMP-A001_0001.mov".replace("\\\\", "\\")
    assert naming.sibling(path, "MATTE") == "D:/e2e/CAM B/MATTE/BEKASI_AI_CAM2-MATTE-A001_0001.mov"


def test_a_file_that_is_not_a_named_layer_has_no_siblings() -> None:
    plate = "/shots/B_B001_0014.mov"
    assert naming.sibling(plate, "MATTE") is None
    assert naming.raw_folder(plate) is None


def test_camera_originals_sit_in_the_raw_folder_beside() -> None:
    assert naming.raw_folder(COMP) == "/nas/e2e/CAM A/RAW"
