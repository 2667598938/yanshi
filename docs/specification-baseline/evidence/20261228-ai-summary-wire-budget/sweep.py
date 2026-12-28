import json
from datetime import timedelta
from types import SimpleNamespace

from app.services import ai_context as a

day = (a.utcnow() + timedelta(hours=8)).date().isoformat()
records = [
    dict(
        id=str(i),
        type="task",
        title="中文📖" * 20,
        done=i % 2,
        dueDate=day,
        acceptCriteria="\\" * 40,
    )
    for i in range(24)
]
records += [
    dict(type="session", conflict_flag=True),
    dict(type="timeNode", node_name="测" * 40, target_date=day),
    dict(type="mistake", content="图" * 80),
]


class DB:
    def get_bind(self):
        return SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))

    def scalars(self, q):
        return SimpleNamespace(all=lambda: [SimpleNamespace(body=json.dumps(x)) for x in records])

    def scalar(self, q):
        return None


a.display_record = lambda db, u, x: x
a.active_devices = lambda *args: []
a.primary = lambda *args: None
a.subject_catalog = lambda *args: [dict(id=str(i), name="中文🎓" * 12) for i in range(50)]
count = 0
for budget in [*range(600, 1401), 1600, 1800, 2500, 4000, 6000, 12000]:
    message = a.summary_message(DB(), 1, budget, "review")
    obj = json.loads(message.split("：", 1)[1])
    assert len(message.encode()) <= budget, (budget, len(message.encode()))
    assert obj["session_issues"]["excluded"] == 1
    assert obj["subjects"][0]["id"] == "other"
    assert "subjects" in obj["omitted"]
    count += 1
print(count, "passed")
