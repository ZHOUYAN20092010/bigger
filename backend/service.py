"""
业务层：输入校验、口径计算、视图组装。不依赖 aiohttp，方便单测。

【三条核心口径，改之前先想清楚】
1. 「一次训练算不算数」只看 sessions.finished_at：没结束的是进行中，
   只有结束的训练才进统计、连续天数、HA 传感器。
2. 「一组算不算数」看 reps > 0。done 只是界面上的勾选状态（训练中可能先填数字后勾），
   不拿它当统计口径，否则忘了勾就等于白练。
3. 「今天」一律用 date.today()（本地时区）。不要用 utcnow 或 toISOString，
   早上 8 点前会差一天。

【加业务功能时】
- 新的校验规则 → _clean_*()
- 新的派生值 → build_stats() / build_report()
- 新的业务动作 → 在这里加函数，routes 只负责调用
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any

import db
import repository
from errors import ApiError

MUSCLES = ("胸", "背", "腿", "肩", "手臂", "核心", "有氧")
EQUIPMENTS = ("杠铃", "哑铃", "器械", "自重", "弹力带", "壶铃", "其他")

MAX_NAME_LEN = 60
MAX_NOTE_LEN = 500
MAX_EXERCISES_PER_DAY = 20
MAX_DAYS_PER_ROUTINE = 14
MAX_SETS = 30
MAX_REPS = 200
MAX_WEIGHT = 1000.0
MAX_REST_SEC = 600
MAX_BODY_WEIGHT = 500.0
MAX_BODY_FAT = 70.0
MAX_GIRTH = 300.0
MAX_SESSION_NOTE = 500

# 预置动作。只在 meta.exercises_seed 没有标记时种一次；
# 用户删掉后不会再被补回来（和「保质期」的默认分类是同一套逻辑）。
PRESET_EXERCISES: tuple[tuple[str, str, str, str], ...] = (
    ("杠铃卧推", "胸", "杠铃", "肩胛后收下沉，杠铃落点在乳线附近"),
    ("上斜杠铃卧推", "胸", "杠铃", "上斜 30°，更多上胸参与"),
    ("哑铃卧推", "胸", "哑铃", "肘部约 45°，下放到胸侧"),
    ("上斜哑铃卧推", "胸", "哑铃", ""),
    ("双杠臂屈伸", "胸", "自重", "身体前倾偏胸，直立偏三头"),
    ("哑铃飞鸟", "胸", "哑铃", "肘微屈固定，画弧不要变成推举"),
    ("俯卧撑", "胸", "自重", ""),
    ("引体向上", "背", "自重", "先沉肩再拉，胸口找杠"),
    ("高位下拉", "背", "器械", ""),
    ("杠铃划船", "背", "杠铃", "躯干约 45°，拉向下腹"),
    ("哑铃单臂划船", "背", "哑铃", ""),
    ("坐姿绳索划船", "背", "器械", "肩胛后缩，别用腰借力"),
    ("硬拉", "背", "杠铃", "杠贴小腿，背部中立，髋膝同时伸"),
    ("直腿硬拉", "腿", "杠铃", "主要练腘绳肌与臀"),
    ("杠铃深蹲", "腿", "杠铃", "膝踝同向，蹲到髋低于膝"),
    ("前蹲", "腿", "杠铃", ""),
    ("腿举", "腿", "器械", "不要锁死膝关节"),
    ("保加利亚分腿蹲", "腿", "哑铃", ""),
    ("腿弯举", "腿", "器械", ""),
    ("腿屈伸", "腿", "器械", ""),
    ("站姿提踵", "腿", "器械", "顶峰停 1 秒"),
    ("臀桥", "腿", "杠铃", ""),
    ("杠铃肩推", "肩", "杠铃", "核心收紧，不要过度挺腰"),
    ("哑铃肩推", "肩", "哑铃", ""),
    ("哑铃侧平举", "肩", "哑铃", "小重量，肘略高于腕"),
    ("俯身飞鸟", "肩", "哑铃", "练后束，别耸肩"),
    ("面拉", "肩", "器械", "拉向眉心，外旋"),
    ("杠铃弯举", "手臂", "杠铃", ""),
    ("哑铃交替弯举", "手臂", "哑铃", ""),
    ("锤式弯举", "手臂", "哑铃", ""),
    ("绳索下压", "手臂", "器械", "肘固定，只动小臂"),
    ("窄距卧推", "手臂", "杠铃", ""),
    ("仰卧臂屈伸", "手臂", "杠铃", ""),
    ("平板支撑", "核心", "自重", "按秒计，时间填在次数里也可"),
    ("卷腹", "核心", "自重", ""),
    ("悬垂举腿", "核心", "自重", ""),
    ("俄罗斯转体", "核心", "自重", ""),
    ("跑步机", "有氧", "器械", "按分钟计，备注里写配速"),
    ("划船机", "有氧", "器械", ""),
)


# ---------------------------------------------------------------------------
# 时间口径
# ---------------------------------------------------------------------------


def today_str() -> str:
    """本地日期的 YYYY-MM-DD。全项目只在这里取「今天」。"""
    return date.today().isoformat()


def now_str() -> str:
    """带秒的本地时间戳，写 started_at / finished_at / created_at 用。"""
    return datetime.now().isoformat(timespec="seconds")


def week_start(day: date | None = None) -> str:
    """本周一（ISO 周）。周频率、周容量都按周一到周日算。"""
    target = day or date.today()
    return (target - timedelta(days=target.weekday())).isoformat()


def _parse_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ApiError(400, "日期必须是 YYYY-MM-DD") from exc


def _minutes_between(start: str, end: str) -> int:
    """两次 ISO 时间之间的分钟数；解析失败返回 0，不让脏数据把统计搞崩。"""
    try:
        return max(0, int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() // 60))
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------------------
# 输入校验：所有写入都必须经过这里，不信任客户端
# ---------------------------------------------------------------------------


def _text(value: Any, field: str, limit: int, required: bool = False) -> str:
    text = str(value or "").strip()
    if required and not text:
        raise ApiError(400, f"{field} 不能为空")
    if len(text) > limit:
        raise ApiError(400, f"{field} 最长 {limit} 字")
    return text


def _int(value: Any, field: str, low: int, high: int, default: int | None = None) -> int:
    if value in (None, "") and default is not None:
        return default
    try:
        number = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ApiError(400, f"{field} 必须是整数") from exc
    if number < low or number > high:
        raise ApiError(400, f"{field} 需在 {low} ~ {high} 之间")
    return number


def _float(value: Any, field: str, low: float, high: float, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, f"{field} 必须是数字") from exc
    if math.isnan(number) or math.isinf(number):
        raise ApiError(400, f"{field} 必须是有限数字")
    if number < low or number > high:
        raise ApiError(400, f"{field} 需在 {low:g} ~ {high:g} 之间")
    return round(number, 2)


def _clean_exercise(payload: Any, *, partial: bool = False) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    data: dict[str, Any] = {}
    if not partial or "name" in payload:
        data["name"] = _text(payload.get("name"), "动作名", MAX_NAME_LEN, required=True)
    if not partial or "muscle" in payload:
        muscle = str(payload.get("muscle") or "").strip()
        if muscle and muscle not in MUSCLES:
            raise ApiError(400, f"肌群只能是 {list(MUSCLES)}")
        data["muscle"] = muscle
    if not partial or "equipment" in payload:
        equipment = str(payload.get("equipment") or "").strip()
        if equipment and equipment not in EQUIPMENTS:
            raise ApiError(400, f"器械只能是 {list(EQUIPMENTS)}")
        data["equipment"] = equipment
    if not partial or "note" in payload:
        data["note"] = _text(payload.get("note"), "动作要点", MAX_NOTE_LEN)
    return data


def _clean_routine(payload: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """计划 + 训练日整份提交。days 不传 = 只改名称/备注。"""
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")

    data: dict[str, Any] = {}
    if "name" in payload or "note" in payload:
        if "name" in payload:
            data["name"] = _text(payload["name"], "计划名", MAX_NAME_LEN, required=True)
        if "note" in payload:
            data["note"] = _text(payload["note"], "计划说明", MAX_NOTE_LEN)

    days_payload = payload.get("days")
    days: list[dict[str, Any]] = []
    if days_payload is not None:
        if not isinstance(days_payload, list):
            raise ApiError(400, "days 必须是数组")
        if len(days_payload) > MAX_DAYS_PER_ROUTINE:
            raise ApiError(400, f"一个计划最多 {MAX_DAYS_PER_ROUTINE} 个训练日")
        for index, raw in enumerate(days_payload, start=1):
            if not isinstance(raw, dict):
                raise ApiError(400, "训练日必须是对象")
            name = _text(raw.get("name"), "训练日名称", 30) or f"第 {index} 天"
            items = raw.get("exercises") or []
            if not isinstance(items, list) or len(items) > MAX_EXERCISES_PER_DAY:
                raise ApiError(400, f"每个训练日最多 {MAX_EXERCISES_PER_DAY} 个动作")
            exercises: list[dict[str, Any]] = []
            for item in items:
                if not isinstance(item, dict):
                    raise ApiError(400, "动作安排必须是对象")
                exercises.append(
                    {
                        "exercise_id": _int(item.get("exercise_id"), "动作 id", 1, 10**9),
                        "sets": _int(item.get("sets"), "组数", 1, MAX_SETS, 3),
                        "reps": _int(item.get("reps"), "次数", 1, MAX_REPS, 10),
                        "weight": _float(item.get("weight"), "重量", 0, MAX_WEIGHT, 0),
                        "rest_sec": _int(item.get("rest_sec"), "组间休息", 0, MAX_REST_SEC, 90),
                        "note": _text(item.get("note"), "动作备注", 200),
                    }
                )
            days.append({"name": name, "exercises": exercises})
    return data, days


def _clean_set(payload: Any, *, partial: bool = False) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    data: dict[str, Any] = {}
    if not partial or "weight" in payload:
        data["weight"] = _float(payload.get("weight"), "重量", 0, MAX_WEIGHT, 0)
    if not partial or "reps" in payload:
        data["reps"] = _int(payload.get("reps"), "次数", 0, MAX_REPS, 0)
    if not partial or "done" in payload:
        data["done"] = 1 if payload.get("done") else 0
    return data


def _clean_body(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    day_text = str(payload.get("day") or "").strip() or today_str()
    day = _parse_date(day_text).isoformat()

    data = {
        "day": day,
        "weight": _float(payload.get("weight"), "体重", 0, MAX_BODY_WEIGHT, 0),
        "body_fat": _float(payload.get("body_fat"), "体脂率", 0, MAX_BODY_FAT, 0),
        "waist": _float(payload.get("waist"), "腰围", 0, MAX_GIRTH, 0),
        "chest": _float(payload.get("chest"), "胸围", 0, MAX_GIRTH, 0),
        "arm": _float(payload.get("arm"), "臂围", 0, MAX_GIRTH, 0),
        "thigh": _float(payload.get("thigh"), "腿围", 0, MAX_GIRTH, 0),
        "note": _text(payload.get("note"), "备注", MAX_NOTE_LEN),
    }
    if not any(data[k] > 0 for k in ("weight", "body_fat", "waist", "chest", "arm", "thigh")):
        raise ApiError(400, "至少填一项身体数据")
    return data


# ---------------------------------------------------------------------------
# 动作库
# ---------------------------------------------------------------------------


def list_exercises(cfg: Any, keyword: str = "", muscle: str = "") -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        rows = repository.list_exercises(conn, keyword.strip(), muscle.strip())
    return {"exercises": [dict(r) for r in rows], "muscles": list(MUSCLES), "equipments": list(EQUIPMENTS)}


def get_exercise(cfg: Any, exercise_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_exercise(conn, exercise_id)
    if not row:
        raise ApiError(404, "动作不存在")
    return dict(row)


def create_exercise(cfg: Any, payload: Any) -> dict[str, Any]:
    data = _clean_exercise(payload)
    with db.connect(cfg.db_path) as conn:
        if repository.find_exercise_by_name(conn, data["name"]):
            raise ApiError(409, "同名动作已经存在")
        data["created_at"] = now_str()
        new_id = repository.insert_exercise(conn, data)
        row = repository.get_exercise(conn, new_id)
    return dict(row)


def update_exercise(cfg: Any, exercise_id: int, payload: Any) -> dict[str, Any]:
    data = _clean_exercise(payload, partial=True)
    with db.connect(cfg.db_path) as conn:
        row = repository.get_exercise(conn, exercise_id)
        if not row:
            raise ApiError(404, "动作不存在")
        if "name" in data and data["name"] != row["name"]:
            if repository.find_exercise_by_name(conn, data["name"]):
                raise ApiError(409, "同名动作已经存在")
        repository.update_exercise(conn, exercise_id, data)
        updated = repository.get_exercise(conn, exercise_id)
    return dict(updated)


def delete_exercise(cfg: Any, exercise_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_exercise(conn, exercise_id)
        if not row:
            raise ApiError(404, "动作不存在")
        usage = repository.exercise_usage(conn, exercise_id)
        if usage["sets"]:
            raise ApiError(409, f"这个动作有 {usage['sets']} 组训练记录，不能删除")
        if usage["plans"]:
            raise ApiError(409, f"这个动作还用在 {usage['plans']} 个计划里，先从计划里移除")
        repository.delete_exercise(conn, exercise_id)
    return {"deleted": exercise_id, "name": row["name"]}


def seed_exercises(cfg: Any) -> int:
    """预置动作只种一次。返回新增条数（0 表示早就种过）。"""
    with db.connect(cfg.db_path) as conn:
        if repository.get_meta(conn, "exercises_seed") == "1":
            return 0
        stamp = now_str()
        added = 0
        for name, muscle, equipment, note in PRESET_EXERCISES:
            if repository.find_exercise_by_name(conn, name):
                continue
            repository.insert_exercise(
                conn,
                {
                    "name": name,
                    "muscle": muscle,
                    "equipment": equipment,
                    "note": note,
                    "is_preset": 1,
                    "created_at": stamp,
                },
            )
            added += 1
        repository.set_meta(conn, "exercises_seed", "1")
    return added


# ---------------------------------------------------------------------------
# 训练计划
# ---------------------------------------------------------------------------


def _routine_detail(conn: Any, routine_id: int) -> dict[str, Any]:
    """计划详情：days → exercises（带动作名/肌群/器械），前端编辑页直接渲染。"""
    row = repository.get_routine(conn, routine_id)
    if not row:
        raise ApiError(404, "计划不存在")
    days = []
    for day in repository.list_days(conn, routine_id):
        exercises = [
            {
                "id": item["id"],
                "exercise_id": item["exercise_id"],
                "name": item["exercise_name"],
                "muscle": item["muscle"],
                "equipment": item["equipment"],
                "sets": item["sets"],
                "reps": item["reps"],
                "weight": item["weight"],
                "rest_sec": item["rest_sec"],
                "note": item["note"],
            }
            for item in repository.list_day_exercises(conn, day["id"])
        ]
        days.append(
            {
                "id": day["id"],
                "name": day["name"],
                "sort": day["sort"],
                "exercises": exercises,
                "exercise_count": len(exercises),
            }
        )
    detail = dict(row)
    detail["days"] = days
    detail["day_count"] = len(days)
    return detail


def list_routines(cfg: Any) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        rows = repository.list_routines(conn)
        result = []
        for row in rows:
            days = repository.list_days(conn, row["id"])
            result.append(
                {
                    **dict(row),
                    "days": [
                        {"id": d["id"], "name": d["name"], "sort": d["sort"]} for d in days
                    ],
                }
            )
    return {"routines": result}


def get_routine(cfg: Any, routine_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        return _routine_detail(conn, routine_id)


def _write_days(conn: Any, routine_id: int, days: list[dict[str, Any]]) -> None:
    """整份替换训练日。编辑页就是「保存整份结构」，比逐条 diff 简单可靠。"""
    repository.delete_days_of_routine(conn, routine_id)
    for day_index, day in enumerate(days):
        day_id = repository.insert_day(conn, routine_id, day["name"], day_index)
        for item_index, item in enumerate(day["exercises"]):
            if not repository.get_exercise(conn, item["exercise_id"]):
                raise ApiError(400, f"动作 {item['exercise_id']} 不存在")
            repository.insert_routine_exercise(
                conn, day_id, {**item, "sort": item_index}
            )


def create_routine(cfg: Any, payload: Any) -> dict[str, Any]:
    data, days = _clean_routine(payload)
    if "name" not in data:
        raise ApiError(400, "计划名不能为空")
    stamp = now_str()
    with db.connect(cfg.db_path) as conn:
        if repository.find_routine_by_name(conn, data["name"]):
            raise ApiError(409, "同名计划已经存在")
        data.update({"created_at": stamp, "updated_at": stamp, "sort": 0})
        routine_id = repository.insert_routine(conn, data)
        _write_days(conn, routine_id, days)
        return _routine_detail(conn, routine_id)


def update_routine(cfg: Any, routine_id: int, payload: Any) -> dict[str, Any]:
    data, days = _clean_routine(payload)
    with db.connect(cfg.db_path) as conn:
        row = repository.get_routine(conn, routine_id)
        if not row:
            raise ApiError(404, "计划不存在")
        if "name" in data and data["name"] != row["name"]:
            if repository.find_routine_by_name(conn, data["name"]):
                raise ApiError(409, "同名计划已经存在")
        if data:
            data["updated_at"] = now_str()
            repository.update_routine(conn, routine_id, data)
        if "days" in payload:
            _write_days(conn, routine_id, days)
            repository.update_routine(conn, routine_id, {"updated_at": now_str()})
        return _routine_detail(conn, routine_id)


def delete_routine(cfg: Any, routine_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_routine(conn, routine_id)
        if not row:
            raise ApiError(404, "计划不存在")
        repository.delete_routine(conn, routine_id)
    return {"deleted": routine_id, "name": row["name"], "history_kept": True}


# ---------------------------------------------------------------------------
# 训练会话
# ---------------------------------------------------------------------------


def _group_sets(rows: list[Any]) -> list[dict[str, Any]]:
    """把扁平的组记录按动作归拢，保持动作第一次出现的顺序。"""
    groups: list[dict[str, Any]] = []
    index: dict[int, int] = {}
    for row in rows:
        exercise_id = int(row["exercise_id"])
        if exercise_id not in index:
            index[exercise_id] = len(groups)
            groups.append(
                {
                    "exercise_id": exercise_id,
                    "name": row["exercise_name"],
                    "muscle": row["muscle"],
                    "equipment": row["equipment"],
                    "rest_sec": row["rest_sec"],
                    "sets": [],
                }
            )
        groups[index[exercise_id]]["sets"].append(
            {
                "id": row["id"],
                "set_index": row["set_index"],
                "weight": row["weight"],
                "reps": row["reps"],
                "done": bool(row["done"]),
            }
        )
    for group in groups:
        volume = sum(s["weight"] * s["reps"] for s in group["sets"] if s["reps"] > 0)
        group["volume"] = round(volume, 1)
        group["top_weight"] = max([s["weight"] for s in group["sets"]] or [0])
        group["done_count"] = sum(1 for s in group["sets"] if s["done"])
    return groups


def session_detail(conn: Any, session_id: int) -> dict[str, Any]:
    row = repository.get_session_with_agg(conn, session_id)
    if not row:
        raise ApiError(404, "训练记录不存在")
    sets = repository.list_sets(conn, session_id)
    detail = dict(row)
    detail["finished"] = bool(row["finished_at"])
    detail["duration_min"] = (
        _minutes_between(row["started_at"], row["finished_at"]) if row["finished_at"] else 0
    )
    detail["exercises"] = _group_sets(sets)
    detail["set_count"] = sum(1 for s in sets if s["reps"] > 0)
    detail["volume"] = round(
        sum(s["weight"] * s["reps"] for s in sets if s["reps"] > 0), 1
    )
    return detail


def get_session(cfg: Any, session_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        return session_detail(conn, session_id)


def get_active(cfg: Any) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_active_session(conn)
        if not row:
            return {"session": None}
        return {"session": session_detail(conn, int(row["id"]))}


def start_session(cfg: Any, payload: Any) -> dict[str, Any]:
    """
    开始训练。payload 三选一：
    - {day_id}：按计划里的某个训练日开练，自动铺好每组；
    - {name}  ：空白训练，自己加动作；
    - {}      ：同上，名字叫「自由训练」。

    已有进行中的训练时直接返回那一条（resumed=True），不报错也不新建——
    手机上误点两次「开始」的概率远高于真的想同时开两个训练。
    """
    if not isinstance(payload, dict):
        payload = {}
    day_id = _int(payload.get("day_id"), "day_id", 0, 10**9, 0)
    name = _text(payload.get("name"), "训练名称", MAX_NAME_LEN)

    with db.connect(cfg.db_path) as conn:
        active = repository.get_active_session(conn)
        if active:
            return {"session": session_detail(conn, int(active["id"])), "resumed": True}

        routine_id = 0
        template: list[dict[str, Any]] = []
        if day_id:
            day = repository.get_day(conn, day_id)
            if not day:
                raise ApiError(404, "训练日不存在")
            routine = repository.get_routine(conn, int(day["routine_id"]))
            routine_id = int(day["routine_id"])
            if not name:
                name = f"{routine['name']} · {day['name']}" if routine else day["name"]
            template = [
                {
                    "exercise_id": item["exercise_id"],
                    "sets": item["sets"],
                    "reps": item["reps"],
                    "weight": item["weight"],
                    "rest_sec": item["rest_sec"],
                }
                for item in repository.list_day_exercises(conn, day_id)
            ]
        name = name or "自由训练"

        session_id = repository.insert_session(
            conn,
            {
                "routine_id": routine_id,
                "day_id": day_id,
                "name": name,
                "started_at": now_str(),
            },
        )
        stamp = now_str()
        for item in template:
            for set_index in range(1, int(item["sets"]) + 1):
                repository.insert_set(
                    conn,
                    session_id,
                    {
                        "exercise_id": item["exercise_id"],
                        "set_index": set_index,
                        "weight": item["weight"],
                        "reps": int(item.get("reps", 0) or 0),
                        "done": 0,
                        "rest_sec": int(item.get("rest_sec", 90)),
                        "created_at": stamp,
                    },
                )
        return {"session": session_detail(conn, session_id), "resumed": False}


def add_session_exercise(cfg: Any, session_id: int, payload: Any) -> dict[str, Any]:
    """
    训练中临时加动作。默认铺 3 组，重量取「这个动作上次练的重量」做预填，
    省得每次从 0 开始输。
    """
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    exercise_id = _int(payload.get("exercise_id"), "动作 id", 1, 10**9)
    sets = _int(payload.get("sets"), "组数", 1, MAX_SETS, 3)
    rest_sec = _int(payload.get("rest_sec"), "组间休息", 0, MAX_REST_SEC, 90)

    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        if session["finished_at"]:
            raise ApiError(409, "这次训练已经结束了")
        if not repository.get_exercise(conn, exercise_id):
            raise ApiError(400, "动作不存在")
        last = repository.last_performance(conn, exercise_id)
        weight = float(last["weight"]) if last else 0.0
        reps = int(last["reps"]) if last else 0
        stamp = now_str()
        start = repository.next_set_index(conn, session_id, exercise_id)
        for offset in range(sets):
            repository.insert_set(
                conn,
                session_id,
                {
                    "exercise_id": exercise_id,
                    "set_index": start + offset,
                    "weight": weight,
                    "reps": reps,
                    "done": 0,
                    "rest_sec": rest_sec,
                    "created_at": stamp,
                },
            )
        return session_detail(conn, session_id)


def add_set(cfg: Any, session_id: int, payload: Any) -> dict[str, Any]:
    """给某个动作追加一组，数字默认沿用同动作上一组。"""
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    exercise_id = _int(payload.get("exercise_id"), "动作 id", 1, 10**9)
    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        if session["finished_at"]:
            raise ApiError(409, "这次训练已经结束了")
        rows = repository.list_sets(conn, session_id)
        same = [r for r in rows if int(r["exercise_id"]) == exercise_id]
        if not same:
            raise ApiError(400, "这个动作不在本次训练里")
        last = same[-1]
        set_id = repository.insert_set(
            conn,
            session_id,
            {
                "exercise_id": exercise_id,
                "set_index": repository.next_set_index(conn, session_id, exercise_id),
                "weight": last["weight"],
                "reps": last["reps"],
                "done": 0,
                "rest_sec": last["rest_sec"],
                "created_at": now_str(),
            },
        )
        row = repository.get_set(conn, set_id)
    return {"set": dict(row)}


def update_set(cfg: Any, session_id: int, set_id: int, payload: Any) -> dict[str, Any]:
    data = _clean_set(payload, partial=True)
    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        row = repository.get_set(conn, set_id)
        if not row or int(row["session_id"]) != session_id:
            raise ApiError(404, "这一组不存在")
        if session["finished_at"]:
            raise ApiError(409, "这次训练已经结束了")
        repository.update_set(conn, set_id, data)
        updated = repository.get_set(conn, set_id)
    return {"set": dict(updated)}


def delete_set(cfg: Any, session_id: int, set_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        if session["finished_at"]:
            raise ApiError(409, "这次训练已经结束了")
        row = repository.get_set(conn, set_id)
        if not row or int(row["session_id"]) != session_id:
            raise ApiError(404, "这一组不存在")
        repository.delete_set(conn, set_id)
    return {"deleted": set_id}


def finish_session(cfg: Any, session_id: int, payload: Any) -> dict[str, Any]:
    if payload is not None and not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    note = _text((payload or {}).get("note"), "训练备注", MAX_SESSION_NOTE)
    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        if session["finished_at"]:
            return session_detail(conn, session_id)
        sets = repository.list_sets(conn, session_id)
        if not any(int(s["reps"]) > 0 for s in sets):
            raise ApiError(400, "还没有记录任何一组，先填次数再结束")
        repository.update_session(
            conn, session_id, {"finished_at": now_str(), "note": note}
        )
        return session_detail(conn, session_id)


def delete_session(cfg: Any, session_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_session(conn, session_id)
        if not row:
            raise ApiError(404, "训练记录不存在")
        repository.delete_session(conn, session_id)
    return {"deleted": session_id, "name": row["name"]}


def list_sessions(cfg: Any, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        rows = repository.list_sessions(conn, limit, offset)
        items = []
        for row in rows:
            item = dict(row)
            item["finished"] = bool(row["finished_at"])
            item["duration_min"] = (
                _minutes_between(row["started_at"], row["finished_at"])
                if row["finished_at"]
                else 0
            )
            item["volume"] = round(float(row["volume"] or 0), 1)
            items.append(item)
    return {"sessions": items}


# ---------------------------------------------------------------------------
# 身体数据
# ---------------------------------------------------------------------------


def list_body(cfg: Any, days: int = 0) -> dict[str, Any]:
    since = ""
    if days > 0:
        since = (date.today() - timedelta(days=days)).isoformat()
    with db.connect(cfg.db_path) as conn:
        rows = [dict(r) for r in repository.list_body(conn, since)]
    change = None
    if len(rows) >= 2 and rows[-1]["weight"] and rows[-2]["weight"]:
        change = round(rows[-1]["weight"] - rows[-2]["weight"], 2)
    return {"metrics": rows, "change": change}


def upsert_body(cfg: Any, payload: Any) -> dict[str, Any]:
    data = _clean_body(payload)
    with db.connect(cfg.db_path) as conn:
        body_id = repository.upsert_body(conn, data, now_str())
        row = repository.get_body_by_day(conn, data["day"])
    return {"id": body_id, "metric": dict(row) if row else data}


def delete_body(cfg: Any, body_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        repository.delete_body(conn, body_id)
    return {"deleted": body_id}


# ---------------------------------------------------------------------------
# 统计 / HA 传感器口径
# ---------------------------------------------------------------------------


def _streak(days: list[str]) -> int:
    """
    连续训练天数。今天没练但昨天练了，仍然算「还没断」——
    早上打开 App 时不该看到连续天数归零。
    """
    if not days:
        return 0
    known = set(days)
    cursor = date.today()
    if cursor.isoformat() not in known:
        cursor -= timedelta(days=1)
        if cursor.isoformat() not in known:
            return 0
    count = 0
    while cursor.isoformat() in known:
        count += 1
        cursor -= timedelta(days=1)
    return count


def build_stats(cfg: Any) -> dict[str, Any]:
    """首屏卡片 + HA 传感器共用同一份口径。"""
    today = today_str()
    monday = week_start()
    next_monday = (date.fromisoformat(monday) + timedelta(days=7)).isoformat()

    with db.connect(cfg.db_path) as conn:
        week_sessions = repository.sessions_between(conn, monday, next_monday)
        week_volume = sum(float(s["volume"] or 0) for s in week_sessions)
        body_rows = [dict(r) for r in repository.list_body(conn)]
        days = repository.finished_days(conn)
        totals = repository.lifetime_totals(conn)
        active = repository.get_active_session(conn)
        last_session = repository.get_session_with_agg(conn, int(active["id"])) if active else None
        if last_session is None:
            recent = repository.list_sessions(conn, 1, 0)
            last_session = recent[0] if recent else None

    weights = [r for r in body_rows if r["weight"] > 0]
    latest_weight = weights[-1] if weights else None
    weight_change = None
    if len(weights) >= 2:
        weight_change = round(weights[-1]["weight"] - weights[-2]["weight"], 2)

    last_training_day = days[-1] if days else ""
    since_last = None
    if last_training_day:
        since_last = (date.today() - date.fromisoformat(last_training_day)).days

    return {
        "week_workouts": len(week_sessions),
        "week_goal": cfg.week_goal,
        "week_volume": round(week_volume, 1),
        "streak": _streak(days),
        "total_sessions": int(totals["sessions"]),
        "total_volume": round(totals["volume"], 1),
        "total_sets": int(totals["sets"]),
        "weight": latest_weight["weight"] if latest_weight else None,
        "weight_day": latest_weight["day"] if latest_weight else "",
        "weight_change": weight_change,
        "last_training_day": last_training_day,
        "days_since_training": since_last,
        "active_session_id": int(active["id"]) if active else 0,
        "active_session_name": last_session["name"] if (active and last_session) else "",
        "today": today,
    }


def build_report(cfg: Any, days: int) -> dict[str, Any]:
    """
    统计页的图表数据。和 /api/stats 分开：那个是首屏和传感器在用的稳定小对象，
    这里的字段会随图表改，混在一起每次改图都得担心传感器。
    """
    days = max(1, min(days, 730))
    end_day = date.today() + timedelta(days=1)
    start_day = end_day - timedelta(days=days)
    start, end = start_day.isoformat(), end_day.isoformat()

    with db.connect(cfg.db_path) as conn:
        sessions = repository.sessions_between(conn, start, end)
        volume_map = repository.volume_by_day(conn, start, end)
        muscles = [dict(r) for r in repository.muscle_sets(conn, start, end)]
        prs = [dict(r) for r in repository.prs(conn)]
        totals = repository.lifetime_totals(conn)

    # 补齐没有训练的日子，柱状图才不会把两个日期挤在一起
    series = []
    cursor = start_day
    while cursor < end_day:
        key = cursor.isoformat()
        series.append({"day": key, "volume": round(volume_map.get(key, 0), 1)})
        cursor += timedelta(days=1)

    durations = [
        _minutes_between(s["started_at"], s["finished_at"])
        for s in sessions
        if s["finished_at"]
    ]
    total_volume = sum(float(s["volume"] or 0) for s in sessions)
    total_sets = sum(int(s["set_count"] or 0) for s in sessions)

    top_prs = []
    for row in prs[:12]:
        if row["max_weight"] <= 0 and row["max_reps"] <= 0:
            continue
        top_prs.append(
            {
                "exercise_id": row["exercise_id"],
                "name": row["name"],
                "muscle": row["muscle"],
                "max_weight": round(float(row["max_weight"] or 0), 1),
                "best_1rm": round(float(row["best_1rm"] or 0), 1),
                "max_reps": int(row["max_reps"] or 0),
                "last_day": row["last_day"],
            }
        )

    return {
        "days": days,
        "start": start[:10],
        "end": (end_day - timedelta(days=1)).isoformat(),
        "session_count": len(sessions),
        "total_volume": round(total_volume, 1),
        "total_sets": total_sets,
        "avg_duration_min": round(sum(durations) / len(durations)) if durations else 0,
        "series": series,
        "muscles": muscles,
        "prs": top_prs,
        "lifetime_sessions": int(totals["sessions"]),
        "lifetime_volume": round(totals["volume"], 1),
    }


# ---------------------------------------------------------------------------
# 导入导出
# ---------------------------------------------------------------------------


def export_all(cfg: Any) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        data = repository.export_rows(conn)
    return {
        "app": "bigger",
        "version": 1,
        "exported_at": now_str(),
        **data,
    }


def import_all(cfg: Any, payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "备份文件必须是 JSON 对象")
    # 至少要有一个能认出来的表，否则多半是选错了文件
    known = {
        "exercises",
        "routines",
        "routine_days",
        "routine_exercises",
        "sessions",
        "session_sets",
        "body_metrics",
        "meta",
    }
    if not (known & set(payload.keys())):
        raise ApiError(400, "这不是我的奋斗的备份文件")
    for table in ("exercises", "routines", "sessions", "body_metrics"):
        if table in payload and not isinstance(payload[table], list):
            raise ApiError(400, f"{table} 必须是数组")

    with db.connect(cfg.db_path) as conn:
        inserted = repository.replace_all(conn, payload)
        # 导入后重新数一遍，比相信客户端字段可靠
        counts = {
            "exercises": conn.execute("SELECT COUNT(*) AS n FROM exercises").fetchone()["n"],
            "routines": conn.execute("SELECT COUNT(*) AS n FROM routines").fetchone()["n"],
            "sessions": conn.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"],
            "body_metrics": conn.execute("SELECT COUNT(*) AS n FROM body_metrics").fetchone()["n"],
        }
    return {"imported": counts, "tables": inserted}
