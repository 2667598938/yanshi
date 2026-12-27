from datetime import timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.modules.study.routes.study_records import _create_time_node, _exam_date
from app.modules.study.services import recurring, repetition, weekly

router = APIRouter()


# ---------------------------------------------------------------- 排程模板

SCHEDULE_TEMPLATES = [
    {
        "version": 1,
        "key": "foundation",
        "name": "基础版",
        "description": "打地基：过大纲、过基础课、过第一轮专业课",
        "items": [
            {
                "title": "基础阶段启动：通读全部考试大纲，定科目与资料",
                "offset_days_before_exam": 365,
                "note": "先定方向再动手",
            },
            {
                "title": "数学基础课 + 核心公式过一遍",
                "offset_days_before_exam": 300,
                "note": "公式要能默写",
            },
            {
                "title": "英语核心词过半，长难句每天 10 句",
                "offset_days_before_exam": 270,
                "note": "单词不断档",
            },
            {
                "title": "专业课第一轮通读，画知识框架",
                "offset_days_before_exam": 240,
                "note": "先搭框架再填细节",
            },
            {
                "title": "基础阶段复盘：查漏补缺，调下一阶段计划",
                "offset_days_before_exam": 180,
                "note": "复盘后再进强化",
            },
        ],
    },
    {
        "version": 1,
        "key": "intensive",
        "name": "强化版",
        "description": "提能力：真题分类刷、错题归档、专业课二轮",
        "items": [
            {
                "title": "强化阶段启动：真题分类刷题",
                "offset_days_before_exam": 180,
                "note": "按题型刷，不按年份刷",
            },
            {
                "title": "数学强化题册过半，错题开始归档",
                "offset_days_before_exam": 150,
                "note": "错题本从这里开始",
            },
            {
                "title": "英语真题一刷完成，阅读方法定型",
                "offset_days_before_exam": 120,
                "note": "方法定型比题量重要",
            },
            {
                "title": "专业课第二轮：背诵 + 框架默写",
                "offset_days_before_exam": 90,
                "note": "能默写才算会",
            },
            {
                "title": "强化复盘：模考一次，定冲刺重点",
                "offset_days_before_exam": 60,
                "note": "用模考找短板",
            },
        ],
    },
    {
        "version": 1,
        "key": "sprint",
        "name": "冲刺版",
        "description": "收口：全真模考、二刷错题、调作息",
        "items": [
            {
                "title": "冲刺阶段启动：全真模考每周 1 套",
                "offset_days_before_exam": 60,
                "note": "按考场时间做",
            },
            {
                "title": "真题二刷：只刷错题与高频题型",
                "offset_days_before_exam": 45,
                "note": "不再开新题",
            },
            {
                "title": "专业课背诵收口，押题范围确认",
                "offset_days_before_exam": 30,
                "note": "收口不贪多",
            },
            {
                "title": "作息调到考场生物钟",
                "offset_days_before_exam": 14,
                "note": "按生物钟清单执行",
            },
            {
                "title": "最后模考 + 证件 / 文具 / 路线确认",
                "offset_days_before_exam": 7,
                "note": "提前踩点",
            },
            {
                "title": "只看错题本与框架，不开新题",
                "offset_days_before_exam": 3,
                "note": "稳住心态",
            },
            {
                "title": "考前一天：早睡，检查考试用品",
                "offset_days_before_exam": 1,
                "note": "早睡比多看一页重要",
            },
        ],
    },
]


@router.get("/schedule-templates")
def list_templates(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(SCHEDULE_TEMPLATES)


class TemplateSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(default=1, ge=1)


@router.post("/schedule-templates/{key}/apply")
def apply_template(
    key: str,
    body: TemplateSelection | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    template = next((t for t in SCHEDULE_TEMPLATES if t["key"] == key), None)
    if template is None:
        raise ApiError(404, 40401, "模板不存在")
    version = template["version"]
    # 未携带版本的旧端仅能采纳原始 V1，不允许默默采纳新内容。
    if (body.version if body else 1) != version:
        raise ApiError(409, 40902, "模板已更新，请刷新后核对新版本")
    created, skipped = [], 0
    with account_write(db, user.id):
        db.refresh(user)
        exam = _exam_date(db, user)
        for idx, item in enumerate(template["items"]):
            target = (exam - timedelta(days=item["offset_days_before_exam"])).isoformat()
            record_id = f"tpl-{key}-{idx}" if version == 1 else f"tpl-{key}-v{version}-{idx}"
            source = {
                "key": key,
                "version": version,
                "index": idx,
                "examDate": exam.isoformat(),
                "item": item,
            }
            if _create_time_node(db, user.id, record_id, item["title"], target, source=source):
                created.append({"id": record_id, "title": item["title"], "target_date": target})
            else:
                skipped += 1
        db.commit()
        return ok(
            {
                "template": key,
                "version": version,
                "exam_date": exam.isoformat(),
                "created": len(created),
                "skipped": skipped,
                "nodes": created,
            }
        )


class WeeklySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=1, max_length=80)
    snapshot: str = Field(pattern=r"^[0-9a-f]{64}$")
    indexes: list[int] = Field(min_length=1, max_length=21)


@router.get("/weekly-plan")
def preview_week(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(weekly.preview(db, user, repetition.now_ms()))


@router.post("/weekly-plan/confirm")
def confirm_week(body: WeeklySelection, user=Depends(get_current_user), db=Depends(get_db)):
    if min(body.indexes) < 0:
        raise ApiError(400, 40004, "任务序号必须从零开始")
    return ok(weekly.confirm(db, user, body))


@router.post("/task-series/preview")
def preview_series(body: recurring.Rule, user=Depends(get_current_user)):
    return ok({"zone": recurring.ZONE, "dates": recurring.occurrences(body)})


@router.post("/task-series")
def create_series(body: recurring.Confirmation, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(recurring.confirm(db, user.id, body))


@router.get("/task-series/{series_id}")
def series_receipt(series_id: str, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(recurring.lookup(db, user.id, series_id))


@router.post("/task-series/{series_id}/edit/preview")
def preview_edit(
    series_id: str, body: recurring.Edit, user=Depends(get_current_user), db=Depends(get_db)
):
    return ok(recurring.plan_edit(db, user.id, series_id, body)[0])


@router.post("/task-series/{series_id}/edit")
def edit_series(
    series_id: str, body: recurring.ApplyEdit, user=Depends(get_current_user), db=Depends(get_db)
):
    return ok(recurring.apply_edit(db, user.id, series_id, body))


@router.post("/task-series/{series_id}/roll/preview")
def preview_window(
    series_id: str, body: recurring.Window, user=Depends(get_current_user), db=Depends(get_db)
):
    return ok(recurring.plan_window(db, user.id, series_id, body.count))


@router.post("/task-series/{series_id}/roll")
def roll_window(
    series_id: str,
    body: recurring.ConfirmWindow,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    return ok(recurring.roll(db, user.id, series_id, body))
