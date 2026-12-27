"""兼容既有 URL、鉴权与注册顺序。"""

from fastapi import APIRouter

from app.modules.schools.routes import admission
from app.modules.study.routes import (
    bio_clock,
    card_review,
    checkins,
    exams,
    focus_review,
    highlights,
    overview,
    passages,
    quick_tasks,
    review,
    rewards,
    schedule,
)

router = APIRouter(prefix="/api/v1/v3", tags=["v3"])

router.include_router(review.router)
router.include_router(rewards.router)
router.include_router(focus_review.router)
router.include_router(checkins.router)
router.include_router(highlights.router)
router.include_router(quick_tasks.router)
router.include_router(bio_clock.router)
router.include_router(admission.router)
router.include_router(schedule.router)
router.include_router(overview.router)

router.include_router(exams.router)
router.include_router(passages.router)
router.include_router(card_review.router)
