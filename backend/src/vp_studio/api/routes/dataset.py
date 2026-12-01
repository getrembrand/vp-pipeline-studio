"""Building the training set: Lumen/Pathtrace pairs, light tuning and the human gate."""

from fastapi import APIRouter

from vp_studio.api.deps import DatasetServiceDep
from vp_studio.api.schemas import ReviewRequest, TunePairRequest
from vp_studio.domain.dataset import TrainingPair
from vp_studio.services.dataset_service import DatasetOverview

router = APIRouter(prefix="/dataset", tags=["dataset"])


@router.get("", response_model=DatasetOverview)
async def dataset_overview(service: DatasetServiceDep) -> DatasetOverview:
    return service.overview()


@router.patch("/pairs/{pair_id}", response_model=TrainingPair)
async def tune_pair(
    pair_id: str, body: TunePairRequest, service: DatasetServiceDep
) -> TrainingPair:
    return service.tune(pair_id, body.ratio_stops, body.materials_checked)


@router.post("/pairs/{pair_id}/apply-pattern", response_model=TrainingPair)
async def apply_pattern(pair_id: str, service: DatasetServiceDep) -> TrainingPair:
    return service.apply_pattern(pair_id)


@router.post("/pairs/{pair_id}/submit", response_model=TrainingPair)
async def submit_pair(pair_id: str, service: DatasetServiceDep) -> TrainingPair:
    return service.submit_for_gate(pair_id)


@router.post("/pairs/{pair_id}/review", response_model=TrainingPair)
async def review_pair(
    pair_id: str, body: ReviewRequest, service: DatasetServiceDep
) -> TrainingPair:
    return service.review(pair_id, body.decision, body.reviewer, body.note)
