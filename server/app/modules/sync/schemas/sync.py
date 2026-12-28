"""学习数据同步入参（字段名与前端同步引擎保持 camelCase）。"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=500)
    expectedRevision: int = Field(ge=0)
    # 必填：可以是记录对象（dict）或 null（删除）
    record: Any = Field(...)


class SyncCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operationId: str = Field(min_length=1, max_length=100)
    changes: list[Change] = Field(min_length=1, max_length=200)


class SubjectTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=100)
    total: int = Field(ge=1, le=1000)
    target: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def validate_target(self):
        if self.target > self.total:
            raise ValueError("目标分不能超过满分")
        return self


class ExamPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    schoolKey: str = Field(default="", max_length=32)
    major: str = Field(default="", max_length=80)
    subjects: list[SubjectTarget] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def distinct_subjects(self):
        if len({row.id for row in self.subjects}) != len(self.subjects):
            raise ValueError("科目不能重复")
        return self


class LearningPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bulletEnabled: bool = True
    # 本人偏好，随账号同步；不进入公共励志投稿池。
    bulletText: str = Field(default="", max_length=80)
    focusMin: int = Field(default=25, ge=5, le=180)
    shortBreakMin: int = Field(default=5, ge=1, le=60)
    longBreakMin: int = Field(default=15, ge=1, le=180)
    longBreakEvery: int = Field(default=4, ge=1, le=8)
    majorTrack: Literal["general", "stem", "econ", "cs408", "edu_med"] = "general"
    planningBudgetMin: int = Field(default=0, ge=0, le=1440, strict=True)
    examPlan: ExamPlan = Field(default_factory=ExamPlan)
