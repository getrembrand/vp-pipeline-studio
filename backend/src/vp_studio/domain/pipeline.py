"""The fixed sequence of pipeline stages and what is known about each one.

``evidence`` and ``real_estimate`` come from the project documents (Oct-Nov 2026).
They exist so the UI never presents a proposed or simulated step as a proven one.
"""

from pydantic import BaseModel

from vp_studio.domain.enums import Evidence, StageKey, System


class StageDefinition(BaseModel):
    key: StageKey
    title: str
    description: str
    system: System
    evidence: Evidence
    real_estimate: str
    simulated_seconds: float  # duration in the demo at simulation speed 1.0
    open_decision: str | None = None  # a choice Whisper's document leaves open
    inputs: tuple[str, ...] = ()  # what the stage is given
    outputs: tuple[str, ...] = ()  # what it hands to the next stages


PIPELINE: tuple[StageDefinition, ...] = (
    StageDefinition(
        key=StageKey.INGEST,
        title="Read shot from Resolve",
        description="Read the marked clip's timecode, frame range, resolution and source file.",
        system=System.RESOLVE,
        evidence=Evidence.FACT,
        real_estimate="Instant (Resolve scripting API)",
        simulated_seconds=0.0,
        inputs=("The marked clip on V1 in Resolve",),
        outputs=("Timecode and frame range", "Resolution and format", "Source file"),
    ),
    StageDefinition(
        key=StageKey.LOCATE_LAYERS,
        title="Locate layers",
        description="Find the raw plate, the matte, the Unreal take and the camera track.",
        system=System.PIPELINE,
        evidence=Evidence.PLAN,
        real_estimate="Seconds, once clip-to-take mapping exists",
        simulated_seconds=1.5,
        inputs=("The shot's source file",),
        outputs=("Plate (filmed foreground)", "Matte", "Unreal take", "Camera track"),
    ),
    StageDefinition(
        key=StageKey.RENDER_LUMEN,
        title="Render Lumen and G-buffers",
        description="Re-render the background in real time, with depth and normals per frame.",
        system=System.UNREAL,
        evidence=Evidence.REPORTED,
        real_estimate="About 0.1 s per frame at 1080p on one L4 GPU",
        simulated_seconds=3.0,
        inputs=("Unreal take", "Camera track"),
        outputs=("Lumen video", "Depth video", "Normals video"),
    ),
    StageDefinition(
        key=StageKey.KEYFRAME,
        title="Create keyframe",
        description="Produce one physically correct reference frame for the shot.",
        system=System.UNREAL,
        evidence=Evidence.REPORTED,
        real_estimate="About 6 s per frame (200 samples + denoiser)",
        simulated_seconds=2.5,
        inputs=("A path-traced still, or the Lumen frame for the image model",),
        outputs=("One keyframe", "The frame of the shot it shows"),
    ),
    StageDefinition(
        key=StageKey.PROPAGATE,
        title="Propagate look",
        description="The video model carries the keyframe's look across every frame.",
        system=System.MODEL,
        evidence=Evidence.PROPOSAL,
        real_estimate="About 6 min per 5 s shot at 720p on one H100",
        simulated_seconds=8.0,
        open_decision="Where the toolchain runs: on-prem, cloud or split.",
        inputs=(
            "Lumen video",
            "Depth and normals",
            "Path-traced keyframe",
            "Look asked for",
            "Delivery format",
        ),
        outputs=("New background video, every frame",),
    ),
    StageDefinition(
        key=StageKey.QC,
        title="Delivery checks",
        description=(
            "Frame count, timecode, frame rate, resolution, colourspace, codec and bit depth "
            "must match."
        ),
        system=System.PIPELINE,
        evidence=Evidence.PLAN,
        real_estimate="Seconds",
        simulated_seconds=0.0,
        inputs=("New background video", "Plate"),
        outputs=("Seven checks: pass or fail",),
    ),
    StageDefinition(
        key=StageKey.RELIGHT_FOREGROUND,
        title="Relight foreground (optional)",
        description=(
            "An AI model adjusts the light on the filmed foreground so it sits in the new "
            "background. Runs only when it is switched on for the shot; otherwise skipped."
        ),
        system=System.MODEL,
        evidence=Evidence.PROPOSAL,
        real_estimate="No figure yet",
        simulated_seconds=3.0,
        open_decision="Whisper calls this a separate, harder problem. Its place in v1 is open.",
        inputs=("Plate", "Matte", "New background video", "Look asked for"),
        outputs=("Relit foreground, or the plate as filmed if skipped",),
    ),
    StageDefinition(
        key=StageKey.RECOMPOSITE,
        title="Recomposite",
        description="Put the filmed foreground back over the new background using the matte.",
        system=System.PIPELINE,
        evidence=Evidence.PLAN,
        real_estimate="Not yet shown with real talent",
        simulated_seconds=2.5,
        open_decision="How the composite comes back: a key such as corridor key is one option.",
        inputs=("Foreground", "Matte", "New background video"),
        outputs=("The composite",),
    ),
    StageDefinition(
        key=StageKey.SCORE,
        title="Quality score",
        description="Compare the composite with a manual comp of the same shot.",
        system=System.PIPELINE,
        evidence=Evidence.PLAN,
        real_estimate="Seconds",
        simulated_seconds=0.6,
        open_decision="The metric and the gate criteria are not stated.",
        inputs=("The composite", "A manual comp, when there is one"),
        outputs=("Quality score",),
    ),
    StageDefinition(
        key=StageKey.DELIVER,
        title="Deliver to V2",
        description="Import the result and place it on V2, directly above the original.",
        system=System.RESOLVE,
        evidence=Evidence.PLAN,
        real_estimate="Seconds (Resolve scripting API)",
        simulated_seconds=1.0,
        inputs=("The composite",),
        outputs=("AI v01 on V2, above the original",),
    ),
)

STAGE_BY_KEY: dict[StageKey, StageDefinition] = {stage.key: stage for stage in PIPELINE}
