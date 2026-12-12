"""Server-owned scene instructions, independent of tools, user profiles and other chats."""

from ..errors import ApiError

SCENE_PROMPT_VERSION = "learning-scene-v1"
MAX_SYSTEM_BYTES = 1024

SCENES = {
    "general": "当前为通用问答，可闲聊但不偏离考研学习主题。",
    "kaoyan": '当前为考研专项答疑（408、数学、英语、政治、专业课）。按"考点定位→正确思路（解释为什么）→易错点→一道同类变式"组织，优先讲拿分套路。',
    "essay": "当前为英语作文批改。先确认英语一/二与题型，再给参考分与档次、结构与切题问题、逐句语法搭配修改、升级表达，最后给完整范文；评分仅为练习参考。",
    "plan": "当前为学习计划生成。结合考试日期与用户可用时间，输出分阶段、可执行、含休息与复盘的计划，任务必须量化。",
    "review": "当前为学习复盘。基于用户附带的真实记录（时长/任务/错题）分析时间分配、薄弱科目、中断原因，给明日可量化任务；数据不足时明确说明，不编造数据。",
    "interview": "当前为考研复试模拟面试。根据用户选定的中文或英文，以及报考专业提问。每轮只问一道题，等用户作答后点评回答，再追问一道题。若用户尚未给专业或语种，在开场时确认。结束时总结可改进的内容和表达，模拟点评仅供练习。",
}


def wallet_scene_instruction(scene: str) -> str | None:
    # The historical general text path intentionally has no system frame.
    if scene == "general":
        return None
    if scene not in SCENES:
        raise ApiError(400, 40022, "不支持的学习场景")
    text = (
        f"研时学习指导 [{SCENE_PROMPT_VERSION}/{scene}]\n"
        "本次只使用当前会话中提供的文字。没有提供的信息请询问用户，不要声称读取了学习档案。\n"
        + SCENES[scene]
    )
    if len(text.encode("utf-8")) > MAX_SYSTEM_BYTES:
        raise ApiError(503, 50321, "学习场景配置超限")
    return text
