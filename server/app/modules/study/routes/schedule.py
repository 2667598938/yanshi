import json
from datetime import timedelta

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.deps import get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.write_guard import account_write
from app.models import LearningOperation, LearningRecord
from app.modules.study.routes.study_records import _create_time_node, _exam_date
from app.modules.study.services import recurring, repetition, weekly
from app.modules.sync.services.sync import canonical_signature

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


def _preview_template(user, exam, template):
    day = exam.isoformat()
    try:
        dates = [
            (exam - timedelta(days=item["offset_days_before_exam"])).isoformat()
            for item in template["items"]
        ]
    except OverflowError:
        raise ApiError(422, 42201, "请先调整考试日期，再应用计划模板") from None
    return {
        "exam_date": day,
        "dates": dates,
        "snapshot": canonical_signature(
            {"owner": user.id, "exam_date": day, "template": template, "dates": dates}
        ),
    }


def _node_id(key, version, index):
    return f"tpl-{key}-{index}" if version == 1 else f"tpl-{key}-v{version}-{index}"


def _node_state(row, title, target):
    if row is None:
        return "new"
    if row.deleted:
        return "deleted"
    record = json.loads(row.body)
    if isinstance(record, dict) and record.get("type") == "timeNode":
        value = record.get("value")
        if (
            isinstance(value, dict)
            and value.get("node_name") == title
            and value.get("target_date") == target
        ):
            return "saved"
    return "different"


@router.get("/schedule-templates")
def list_templates(response: Response, user=Depends(get_current_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    # 另一设备无需原操作号即可核对当前节点。只查本人的本版编号，不回传历史正文。
    ids = [
        _node_id(t["key"], t["version"], i)
        for t in SCHEDULE_TEMPLATES
        for i in range(len(t["items"]))
    ]
    existing = {
        row.id: row
        for row in db.execute(
            select(LearningRecord.id, LearningRecord.deleted, LearningRecord.body).where(
                LearningRecord.user_id == user.id, LearningRecord.id.in_(ids)
            )
        )
    }
    result = []
    for template in SCHEDULE_TEMPLATES:
        try:
            preview = _preview_template(user, _exam_date(db, user), template)
        except ApiError as exc:
            if exc.code != 42201:
                raise
            preview = None
        if preview:
            # 已存状态独立于排期签名。同步或删除不会破坏原操作的幂等重试。
            preview["states"] = [
                _node_state(
                    existing.get(_node_id(template["key"], template["version"], i)),
                    item["title"],
                    preview["dates"][i],
                )
                for i, item in enumerate(template["items"])
            ]
        result.append({**template, "preview": preview})
    return ok(result)


class TemplateSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(default=1, ge=1)
    snapshot: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    operation_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{12,64}$")


@router.post("/schedule-templates/{key}/apply")
def apply_template(
    key: str,
    response: Response,
    body: TemplateSelection | None = None,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    template = next((t for t in SCHEDULE_TEMPLATES if t["key"] == key), None)
    if template is None:
        raise ApiError(404, 40401, "模板不存在")
    version = template["version"]
    created, skipped = [], 0
    with account_write(db, user.id):
        db.refresh(user)
        operation = body.operation_id if body else None
        if operation:
            if not body.snapshot:
                raise ApiError(400, 40004, "请先核对模板排期")
            operation = "template:" + operation
            signature = canonical_signature({"template": key, "choice": body.model_dump()})
            previous = db.get(LearningOperation, (user.id, operation))
            if previous:
                if previous.signature != signature:
                    raise ApiError(409, 40903, "同一操作编号不能用于不同模板或排期")
                summary = json.loads(previous.result)["template"]
                return ok({**summary, "replayed": True, "nodes": []})
        # 未携带版本的旧端仅能采纳原始 V1，不允许默默采纳新内容。
        if (body.version if body else 1) != version:
            raise ApiError(409, 40902, "模板已更新，请刷新后核对新版本")
        try:
            preview = _preview_template(user, _exam_date(db, user), template)
        except ApiError as exc:
            if not (body and body.snapshot and exc.code == 42201):
                raise
            raise ApiError(409, 40902, "请重新设置考试日期并核对排期") from None
        if body and body.snapshot and body.snapshot != preview["snapshot"]:
            raise ApiError(409, 40902, "排期已变化，请核对最新日期和模板后重新应用")
        for idx, item in enumerate(template["items"]):
            target = preview["dates"][idx]
            record_id = _node_id(key, version, idx)
            source = {
                "key": key,
                "version": version,
                "index": idx,
                "examDate": preview["exam_date"],
                "item": item,
            }
            if _create_time_node(db, user.id, record_id, item["title"], target, source=source):
                created.append({"id": record_id, "title": item["title"], "target_date": target})
            else:
                skipped += 1
        summary = {"template": key, "version": version, "created": len(created), "skipped": skipped}
        if operation:
            # 只回查原操作数量，不缓存日期、节点正文或删除前的内容。
            db.add(
                LearningOperation(
                    user_id=user.id,
                    operation_id=operation,
                    signature=signature,
                    refs_indexed=1,
                    result=json.dumps({"changed": [], "template": summary}),
                )
            )
        db.commit()
        return ok(
            {**summary, "exam_date": preview["exam_date"], "nodes": created, "replayed": False}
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
