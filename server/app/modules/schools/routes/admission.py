from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models.v3 import (
    AdmissionChoice,
    AdmissionProfile,
)
from app.modules.study.routes.study_records import _owned
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


# ---------------------------------------------------------------- 复试调剂


class AdmissionProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    initial_total: int | None = Field(default=None, ge=0, le=1000)
    initial_full: int = Field(default=500, ge=1, le=1000)
    retest_total: int | None = Field(default=None, ge=0, le=1000)
    retest_full: int = Field(default=100, ge=1, le=1000)
    initial_weight: float = Field(default=0.6, ge=0, le=1)
    target_total: int | None = Field(default=None, ge=0, le=1000)

    @model_validator(mode="after")
    def check_totals(self):
        for score, full in (
            (self.initial_total, self.initial_full),
            (self.retest_total, self.retest_full),
            (self.target_total, self.initial_full),
        ):
            if score is not None and score > full:
                raise ValueError("成绩或目标分不能超过相应满分")
        return self


def _profile_payload(row):
    if row is None:
        return {
            "initial_total": None,
            "initial_full": 500,
            "retest_total": None,
            "retest_full": 100,
            "initial_weight": 0.6,
            "target_total": None,
        }
    return {
        "initial_total": row.initial_total,
        "initial_full": row.initial_full,
        "retest_total": row.retest_total,
        "retest_full": row.retest_full,
        "initial_weight": row.initial_weight,
        "target_total": row.target_total,
        "updated_at": iso(row.updated_at),
    }


@router.get("/admission/profile")
def get_admission_profile(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(_profile_payload(db.get(AdmissionProfile, user.id)))


@router.put("/admission/profile")
def put_admission_profile(
    body: AdmissionProfileInput, user=Depends(get_current_user), db=Depends(get_db)
):
    with account_write(db, user.id):
        row = db.get(AdmissionProfile, user.id)
        if row is None:
            row = AdmissionProfile(user_id=user.id)
            db.add(row)
        row.initial_total = body.initial_total
        row.initial_full = body.initial_full
        row.retest_total = body.retest_total
        row.retest_full = body.retest_full
        row.initial_weight = body.initial_weight
        row.target_total = body.target_total
        row.updated_at = utcnow()
        db.commit()
        return ok(_profile_payload(row))


class AdmissionCalcInput(BaseModel):
    """纯计算，不写库：缺省的满分与权重取本人档案里的值，再取默认值。"""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    initial_score: float = Field(ge=0, le=1000)
    retest_score: float = Field(ge=0, le=1000)
    initial_full: int | None = Field(default=None, ge=1, le=1000)
    retest_full: int | None = Field(default=None, ge=1, le=1000)
    initial_weight: float | None = Field(default=None, ge=0, le=1)


@router.post("/admission/calc")
def calc_admission(body: AdmissionCalcInput, user=Depends(get_current_user), db=Depends(get_db)):
    profile = db.get(AdmissionProfile, user.id)
    initial_full = body.initial_full or (profile.initial_full if profile else 500)
    retest_full = body.retest_full or (profile.retest_full if profile else 100)
    weight = (
        body.initial_weight
        if body.initial_weight is not None
        else (profile.initial_weight if profile else 0.6)
    )
    if body.initial_score > initial_full or body.retest_score > retest_full:
        raise ApiError(400, 40001, "分数不能超过满分")
    # 各科先折算成百分制再加权；综合总分再按初试满分折回，便于与目标总分比较。
    weighted_percent = (
        body.initial_score / initial_full * 100 * weight
        + body.retest_score / retest_full * 100 * (1 - weight)
    )
    return ok(
        {
            "initial_score": body.initial_score,
            "retest_score": body.retest_score,
            "initial_full": initial_full,
            "retest_full": retest_full,
            "initial_weight": weight,
            "weighted_percent": round(weighted_percent, 2),
            "total": round(weighted_percent / 100 * initial_full, 2),
        }
    )


class AdmissionChoiceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    school: str = Field(min_length=1, max_length=100)
    major: str = Field(min_length=1, max_length=200)


def _choice_payload(row):
    return {
        "id": row.id,
        "school": row.school,
        "major": row.major,
        "locked": row.locked_at is not None,
        "locked_at": iso(row.locked_at),
        "created_at": iso(row.created_at),
    }


@router.get("/admission/choices")
def list_choices(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(AdmissionChoice)
        .where(AdmissionChoice.user_id == user.id)
        .order_by(AdmissionChoice.id)
        .limit(100)
    ).all()
    return ok([_choice_payload(r) for r in rows])


@router.post("/admission/choices")
def create_choice(body: AdmissionChoiceInput, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        dup = db.scalar(
            select(AdmissionChoice.id).where(
                AdmissionChoice.user_id == user.id,
                AdmissionChoice.school == body.school,
                AdmissionChoice.major == body.major,
            )
        )
        if dup is not None:
            raise ApiError(409, 40902, "该志愿已存在")
        row = AdmissionChoice(user_id=user.id, school=body.school, major=body.major)
        db.add(row)
        db.commit()
        db.refresh(row)
        return ok(_choice_payload(row))


@router.post("/admission/choices/{choice_id}/lock")
def lock_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, AdmissionChoice, choice_id, user.id)
        if row.locked_at is None:
            row.locked_at = utcnow()
            db.commit()
        return ok(_choice_payload(row))


@router.post("/admission/choices/{choice_id}/unlock")
def unlock_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        row = _owned(db, AdmissionChoice, choice_id, user.id)
        if row.locked_at is not None:
            row.locked_at = None
            db.commit()
        return ok(_choice_payload(row))


@router.delete("/admission/choices/{choice_id}")
def delete_choice(choice_id: int, user=Depends(get_current_user), db=Depends(get_db)):
    with account_write(db, user.id):
        db.delete(_owned(db, AdmissionChoice, choice_id, user.id))
        db.commit()
        return ok()
