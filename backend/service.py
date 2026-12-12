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
import media
import repository
from errors import ApiError

MUSCLES = ("胸", "背", "腿", "肩", "手臂", "核心", "有氧")
EQUIPMENTS = ("杠铃", "哑铃", "器械", "自重", "弹力带", "壶铃", "其他")
# 计量方式：重量×次数 / 每组时长 / 每组距离。有氧动作也要能记，
# 否则跑步机和划船机只能把分钟数塞进「次数」，统计口径全乱。
MEASURES = ("weight", "time", "distance")
# 照片姿势，和 wger 的正面/侧面/背面一套；「其他」留给自定义角度
PHOTO_POSES = ("正面", "侧面", "背面", "其他")

MAX_NAME_LEN = 60
MAX_NOTE_LEN = 500
MAX_EXERCISES_PER_DAY = 20
MAX_DAYS_PER_ROUTINE = 14
MAX_SETS = 30
MAX_REPS = 200
MAX_WEIGHT = 1000.0
MAX_DURATION_SEC = 7200
MAX_DISTANCE_M = 100_000.0
MAX_REST_SEC = 600
MAX_BODY_WEIGHT = 500.0
MAX_BODY_FAT = 70.0
MAX_GIRTH = 300.0
MAX_SESSION_NOTE = 500
MAX_RPE = 10
MAX_KCAL = 10_000
MAX_MACRO = 1000.0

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
            # 0 = 不排期；1~7 = 周一~周日。日历靠它标「计划该练」。
            weekday = _int(raw.get("weekday"), "星期", 0, 7, 0)
            items = raw.get("exercises") or []
            if not isinstance(items, list) or len(items) > MAX_EXERCISES_PER_DAY:
                raise ApiError(400, f"每个训练日最多 {MAX_EXERCISES_PER_DAY} 个动作")
            exercises: list[dict[str, Any]] = []
            for item in items:
                if not isinstance(item, dict):
                    raise ApiError(400, "动作安排必须是对象")
                measure = str(item.get("measure") or "weight").strip()
                if measure not in MEASURES:
                    raise ApiError(400, f"计量方式只能是 {list(MEASURES)}")
                exercises.append(
                    {
                        "exercise_id": _int(item.get("exercise_id"), "动作 id", 1, 10**9),
                        "measure": measure,
                        "sets": _int(item.get("sets"), "组数", 1, MAX_SETS, 3),
                        # 次数 / 时长 / 距离三选一，按 measure 只校验对应的那个：
                        # 时长和距离允许 0（先不设目标，训练时填实际值）。
                        "reps": _int(
                            item.get("reps"),
                            "次数",
                            0 if measure != "weight" else 1,
                            MAX_REPS,
                            10 if measure == "weight" else 0,
                        ),
                        "weight": _float(item.get("weight"), "重量", 0, MAX_WEIGHT, 0),
                        "duration_sec": _int(
                            item.get("duration_sec"), "每组时长", 0, MAX_DURATION_SEC, 0
                        ),
                        "distance_m": _float(
                            item.get("distance_m"), "每组距离", 0, MAX_DISTANCE_M, 0
                        ),
                        "rest_sec": _int(item.get("rest_sec"), "组间休息", 0, MAX_REST_SEC, 90),
                        "note": _text(item.get("note"), "动作备注", 200),
                    }
                )
            days.append({"name": name, "weekday": weekday, "exercises": exercises})
    return data, days


def _clean_set(payload: Any, *, partial: bool = False) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    data: dict[str, Any] = {}
    if not partial or "weight" in payload:
        data["weight"] = _float(payload.get("weight"), "重量", 0, MAX_WEIGHT, 0)
    if not partial or "reps" in payload:
        data["reps"] = _int(payload.get("reps"), "次数", 0, MAX_REPS, 0)
    if not partial or "duration_sec" in payload:
        data["duration_sec"] = _int(
            payload.get("duration_sec"), "时长（秒）", 0, MAX_DURATION_SEC, 0
        )
    if not partial or "distance_m" in payload:
        data["distance_m"] = _float(payload.get("distance_m"), "距离（米）", 0, MAX_DISTANCE_M, 0)
    if not partial or "done" in payload:
        data["done"] = 1 if payload.get("done") else 0
    return data


def _has_value(row: Any) -> bool:
    """这一组算不算记过（与 repository.VALID_SET 同一口径）。"""
    return (
        int(row["reps"] or 0) > 0
        or int(row["duration_sec"] or 0) > 0
        or float(row["distance_m"] or 0) > 0
    )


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
        image = str(row["image"] or "")
        repository.delete_exercise(conn, exercise_id)
    media.delete_image(cfg.media_dir, image)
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
                "image": item["image"] or "",
                "measure": item["measure"] or "weight",
                "sets": item["sets"],
                "reps": item["reps"],
                "weight": item["weight"],
                "duration_sec": item["duration_sec"],
                "distance_m": item["distance_m"],
                "rest_sec": item["rest_sec"],
                "note": item["note"],
            }
            for item in repository.list_day_exercises(conn, day["id"])
        ]
        days.append(
            {
                "id": day["id"],
                "name": day["name"],
                "weekday": day["weekday"],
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
                        {
                            "id": d["id"],
                            "name": d["name"],
                            "weekday": d["weekday"],
                            "sort": d["sort"],
                            # 该训练日自己的动作数，首页「今天该练」和列表共用这一个口径
                            "exercise_count": int(d["exercise_count"]),
                        }
                        for d in days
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
        day_id = repository.insert_day(
            conn, routine_id, day["name"], day_index, int(day.get("weekday", 0))
        )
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
                    "image": row["image"] or "",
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
                "duration_sec": row["duration_sec"],
                "distance_m": row["distance_m"],
                "done": bool(row["done"]),
            }
        )
    for group in groups:
        volume = sum(s["weight"] * s["reps"] for s in group["sets"] if s["reps"] > 0)
        group["volume"] = round(volume, 1)
        group["top_weight"] = max([s["weight"] for s in group["sets"]] or [0])
        group["done_count"] = sum(1 for s in group["sets"] if s["done"])
        # 记过的组数（重量/次数/时长/距离任一有值），「有效组」的展示口径
        group["recorded_count"] = sum(1 for s in group["sets"] if _has_value(s))
    return groups


# 按器械给的加重步长（kg）。杠铃最小片 1.25kg 两边就是 2.5；
# 哑铃一次加一片（通常 2kg 一档）；自重/弹力带没有可加的外重，不给建议。
WEIGHT_STEP = {
    "杠铃": 2.5,
    "器械": 2.5,
    "哑铃": 2.0,
    "壶铃": 2.0,
    "弹力带": 0.0,
    "自重": 0.0,
    "其他": 0.0,
}


def _progression_hints(conn: Any, row: Any) -> dict[int, dict[str, Any]]:
    """
    加重建议（wger 的 weight progression 简化版）。

    规则刻意保守：**上次同一个训练日、这个动作的目标组全部做满目标次数**，
    才建议加一个步长。少一组、少一次都不加——宁可原地，也别让重量涨得比人快。
    只对重量型动作算；时长/距离型没有「重量」这个概念。

    返回 {exercise_id: {from_weight, suggest_weight, reason, prev_day}}，
    前端在动作卡片上给一条「上次 45kg 全达标 → 建议 47.5」+ 一键应用。
    """
    day_id = int(row["day_id"] or 0)
    if not day_id:
        return {}
    template = {
        int(item["exercise_id"]): item for item in repository.list_day_exercises(conn, day_id)
    }
    if not template:
        return {}
    prev = repository.previous_day_session(conn, day_id, int(row["id"]), row["started_at"])
    if not prev:
        return {}

    by_exercise: dict[int, list[Any]] = {}
    for item in repository.list_sets(conn, int(prev["id"])):
        by_exercise.setdefault(int(item["exercise_id"]), []).append(item)

    hints: dict[int, dict[str, Any]] = {}
    for exercise_id, item in template.items():
        if (item["measure"] or "weight") != "weight":
            continue
        target_reps = int(item["reps"] or 0)
        target_sets = int(item["sets"] or 0)
        step = WEIGHT_STEP.get(item["equipment"], 0.0)
        if target_reps <= 0 or target_sets <= 0 or step <= 0:
            continue
        rows = [s for s in by_exercise.get(exercise_id, []) if _has_value(s)]
        if len(rows) < target_sets:
            continue
        if any(int(s["reps"]) < target_reps for s in rows):
            continue
        top = max(float(s["weight"]) for s in rows)
        if top <= 0:
            continue
        hints[exercise_id] = {
            "from_weight": round(top, 1),
            "suggest_weight": round(top + step, 1),
            "reason": f"上次 {len(rows)} 组都做到 {target_reps} 次",
            "prev_day": str(prev["started_at"])[:10],
        }
    return hints


def session_detail(conn: Any, session_id: int) -> dict[str, Any]:
    row = repository.get_session_with_agg(conn, session_id)
    if not row:
        raise ApiError(404, "训练记录不存在")
    sets = repository.list_sets(conn, session_id)
    detail = dict(row)
    detail["finished"] = bool(row["finished_at"])
    detail["rpe"] = int(row["rpe"] or 0)
    detail["duration_min"] = (
        _minutes_between(row["started_at"], row["finished_at"]) if row["finished_at"] else 0
    )
    detail["exercises"] = _group_sets(sets)
    detail["set_count"] = sum(1 for s in sets if _has_value(s))
    detail["volume"] = round(
        sum(s["weight"] * s["reps"] for s in sets if s["reps"] > 0), 1
    )
    # 加重建议只在「正在练」时给：练完了再建议加重量没有意义，
    # 还多几条查询。返回 undefined 而不是 null，前端 v-if 更省事。
    if not detail["finished"]:
        hints = _progression_hints(conn, row)
        for group in detail["exercises"]:
            group["progression"] = hints.get(int(group["exercise_id"]))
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
                    "measure": item["measure"] or "weight",
                    "sets": item["sets"],
                    "reps": item["reps"],
                    "weight": item["weight"],
                    "duration_sec": item["duration_sec"],
                    "distance_m": item["distance_m"],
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
            weight_measure = item.get("measure", "weight") == "weight"
            for set_index in range(1, int(item["sets"]) + 1):
                repository.insert_set(
                    conn,
                    session_id,
                    {
                        "exercise_id": item["exercise_id"],
                        "set_index": set_index,
                        # 三种计量互斥：重量型不写时长/距离，反之次数留 0。
                        # 不这么做的话有氧动作会带着模板里的默认次数被算进容量。
                        "weight": float(item["weight"]) if weight_measure else 0,
                        "reps": int(item.get("reps", 0) or 0) if weight_measure else 0,
                        "duration_sec": 0 if weight_measure else int(item["duration_sec"] or 0),
                        "distance_m": 0 if weight_measure else float(item["distance_m"] or 0),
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
        exercise = repository.get_exercise(conn, exercise_id)
        if not exercise:
            raise ApiError(400, "动作不存在")
        last = repository.last_performance(conn, exercise_id)
        weight = float(last["weight"]) if last else 0.0
        reps = int(last["reps"]) if last else 0
        duration = int(last["duration_sec"]) if last else 0
        distance = float(last["distance_m"]) if last else 0
        if last is None and (exercise["muscle"] or "") == "有氧":
            # 有氧第一次练、没有历史可抄：按 10 分钟铺一组，
            # 比铺 3 组空白让人自己算秒数强。
            duration = 600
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
                    "duration_sec": duration,
                    "distance_m": distance,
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
                "duration_sec": last["duration_sec"],
                "distance_m": last["distance_m"],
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
    body = payload or {}
    note = _text(body.get("note"), "训练备注", MAX_SESSION_NOTE)
    rpe = _int(body.get("rpe"), "RPE", 0, MAX_RPE, 0)
    with db.connect(cfg.db_path) as conn:
        session = repository.get_session(conn, session_id)
        if not session:
            raise ApiError(404, "训练记录不存在")
        if session["finished_at"]:
            return session_detail(conn, session_id)
        sets = repository.list_sets(conn, session_id)
        # 「记了一组」的判定要和统计口径一致：次数、时长、距离任一有值即可，
        # 不然做完一组平板支撑（只有秒数）会被拦下来说「还没记录」。
        if not any(_has_value(s) for s in sets):
            raise ApiError(400, "还没有记录任何一组，先填次数或时长再结束")
        repository.update_session(
            conn, session_id, {"finished_at": now_str(), "note": note, "rpe": rpe}
        )
        return session_detail(conn, session_id)


def update_session_meta(cfg: Any, session_id: int, payload: Any) -> dict[str, Any]:
    """
    事后补备注 / 改 RPE（wger 的「记下这次感觉如何」可以回头补）。

    只碰 note 和 rpe 两个字段：组记录是训练时的事实，不该事后改。
    """
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    data: dict[str, Any] = {}
    if "note" in payload:
        data["note"] = _text(payload.get("note"), "训练备注", MAX_SESSION_NOTE)
    if "rpe" in payload:
        data["rpe"] = _int(payload.get("rpe"), "RPE", 0, MAX_RPE, 0)
    if not data:
        raise ApiError(400, "没有可修改的字段")
    with db.connect(cfg.db_path) as conn:
        if not repository.get_session(conn, session_id):
            raise ApiError(404, "训练记录不存在")
        repository.update_session(conn, session_id, data)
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
# 日历 / 周排期
# ---------------------------------------------------------------------------


def build_calendar(cfg: Any, start: str = "", end: str = "") -> dict[str, Any]:
    """
    一段日期区间内的训练、排期和照片数量。

    start/end 都是 YYYY-MM-DD、左闭右开。不传就返回「本月」——
    前端按需传整月或整周（首页的周视图就是传周一到下周一）。

    区间上限 62 天：日历一次只画一个月，再大前端也画不下，还白拉数据。
    """
    if start:
        start_day = _parse_date(start)
    else:
        today = date.today()
        start_day = today.replace(day=1)
    if end:
        end_day = _parse_date(end)
    else:
        end_day = (start_day.replace(day=28) + timedelta(days=4)).replace(day=1)

    if end_day <= start_day:
        raise ApiError(400, "结束日期必须晚于开始日期")
    if (end_day - start_day).days > 62:
        raise ApiError(400, "一次最多查 62 天")

    start_s, end_s = start_day.isoformat(), end_day.isoformat()

    with db.connect(cfg.db_path) as conn:
        sessions = repository.sessions_in_range(conn, start_s, end_s)
        scheduled = [dict(r) for r in repository.scheduled_days(conn)]
        photos = [dict(r) for r in repository.list_photos(conn, start_s)]

    plans_by_weekday: dict[int, list[dict[str, Any]]] = {}
    for item in scheduled:
        plans_by_weekday.setdefault(int(item["weekday"]), []).append(
            {
                "day_id": item["day_id"],
                "day_name": item["day_name"],
                "routine_id": item["routine_id"],
                "routine_name": item["routine_name"],
                "exercise_count": item["exercise_count"],
            }
        )

    sessions_by_day: dict[str, list[dict[str, Any]]] = {}
    for row in sessions:
        key = str(row["started_at"])[:10]
        sessions_by_day.setdefault(key, []).append(
            {
                "id": row["id"],
                "name": row["name"],
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
                "finished": bool(row["finished_at"]),
                "volume": round(float(row["volume"] or 0), 1),
                "set_count": int(row["set_count"] or 0),
                "duration_min": (
                    _minutes_between(row["started_at"], row["finished_at"])
                    if row["finished_at"]
                    else 0
                ),
                "rpe": int(row["rpe"] or 0),
            }
        )

    photos_by_day: dict[str, int] = {}
    for item in photos:
        if item["day"] < end_s:
            photos_by_day[item["day"]] = photos_by_day.get(item["day"], 0) + 1

    days: list[dict[str, Any]] = []
    cursor = start_day
    while cursor < end_day:
        key = cursor.isoformat()
        weekday = cursor.isoweekday()  # 1 = 周一 … 7 = 周日
        days.append(
            {
                "day": key,
                "weekday": weekday,
                "sessions": sessions_by_day.get(key, []),
                "planned": plans_by_weekday.get(weekday, []),
                "photos": photos_by_day.get(key, 0),
            }
        )
        cursor += timedelta(days=1)

    done = [row for row in sessions if row["finished_at"]]
    rated = [int(row["rpe"]) for row in done if int(row["rpe"] or 0) > 0]
    training_days = {str(row["started_at"])[:10] for row in done}

    today_key = today_str()
    today_entry = next((d for d in days if d["day"] == today_key), None)

    return {
        "start": start_s,
        "end": end_s,
        "today": today_key,
        "weekday": date.today().isoweekday(),
        "days": days,
        "today_plan": today_entry["planned"] if today_entry else [],
        "today_sessions": today_entry["sessions"] if today_entry else [],
        "totals": {
            "sessions": len(done),
            "training_days": len(training_days),
            "volume": round(sum(float(r["volume"] or 0) for r in done), 1),
            "sets": sum(int(r["set_count"] or 0) for r in done),
            "planned_days": sum(1 for d in days if d["planned"]),
            "avg_rpe": round(sum(rated) / len(rated), 1) if rated else 0,
        },
    }


# ---------------------------------------------------------------------------
# 进度照片
# ---------------------------------------------------------------------------


def list_photos(cfg: Any, days: int = 0) -> dict[str, Any]:
    since = ""
    if days > 0:
        since = (date.today() - timedelta(days=days)).isoformat()
    with db.connect(cfg.db_path) as conn:
        rows = [dict(r) for r in repository.list_photos(conn, since)]
    return {"photos": rows}


def add_photo(cfg: Any, data: bytes, day: str, pose: str, note: str) -> dict[str, Any]:
    day_value = _parse_date(str(day or "").strip() or today_str()).isoformat()
    pose_value = str(pose or "").strip() or "正面"
    if pose_value not in PHOTO_POSES:
        raise ApiError(400, f"姿势只能是 {list(PHOTO_POSES)}")
    note_value = _text(note, "备注", MAX_NOTE_LEN)
    name = media.save_image(cfg.media_dir, data, "photo")
    with db.connect(cfg.db_path) as conn:
        photo_id = repository.insert_photo(
            conn,
            {
                "day": day_value,
                "pose": pose_value,
                "file": name,
                "note": note_value,
                "created_at": now_str(),
            },
        )
        row = repository.get_photo(conn, photo_id)
        return dict(row) if row else {}


def delete_photo(cfg: Any, photo_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_photo(conn, photo_id)
        if not row:
            raise ApiError(404, "照片不存在")
        repository.delete_photo(conn, photo_id)
    media.delete_image(cfg.media_dir, str(row["file"]))
    return {"deleted": photo_id}


# ---------------------------------------------------------------------------
# 动作示意图
# ---------------------------------------------------------------------------


def set_exercise_image(cfg: Any, exercise_id: int, data: bytes) -> dict[str, Any]:
    """换图：先写新文件、再改库、最后删旧文件。中途失败最多留一个孤儿文件。"""
    with db.connect(cfg.db_path) as conn:
        row = repository.get_exercise(conn, exercise_id)
        if not row:
            raise ApiError(404, "动作不存在")
        old = str(row["image"] or "")
        name = media.save_image(cfg.media_dir, data, f"ex{exercise_id}")
        repository.update_exercise(conn, exercise_id, {"image": name})
        updated = repository.get_exercise(conn, exercise_id)
    media.delete_image(cfg.media_dir, old)
    return dict(updated) if updated else {}


def clear_exercise_image(cfg: Any, exercise_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_exercise(conn, exercise_id)
        if not row:
            raise ApiError(404, "动作不存在")
        old = str(row["image"] or "")
        repository.update_exercise(conn, exercise_id, {"image": ""})
        updated = repository.get_exercise(conn, exercise_id)
    media.delete_image(cfg.media_dir, old)
    return dict(updated) if updated else {}


# ---------------------------------------------------------------------------
# 饮食记录
# ---------------------------------------------------------------------------


def _totals_of(entries: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "kcal": int(sum(int(e["kcal"] or 0) for e in entries)),
        "protein": round(sum(float(e["protein"] or 0) for e in entries), 1),
        "carb": round(sum(float(e["carb"] or 0) for e in entries), 1),
        "fat": round(sum(float(e["fat"] or 0) for e in entries), 1),
    }


def _goals(cfg: Any) -> dict[str, int]:
    return {"kcal": cfg.kcal_goal, "protein": cfg.protein_goal}


def _clean_nutrition(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    entry = {
        "day": _parse_date(str(payload.get("day") or "").strip() or today_str()).isoformat(),
        "name": _text(payload.get("name"), "食物名", MAX_NAME_LEN),
        "kcal": _int(payload.get("kcal"), "热量", 0, MAX_KCAL, 0),
        "protein": _float(payload.get("protein"), "蛋白质", 0, MAX_MACRO, 0),
        "carb": _float(payload.get("carb"), "碳水", 0, MAX_MACRO, 0),
        "fat": _float(payload.get("fat"), "脂肪", 0, MAX_MACRO, 0),
    }
    if not any(entry[k] > 0 for k in ("kcal", "protein", "carb", "fat")):
        raise ApiError(400, "热量和三大营养素至少填一项")
    return entry


def nutrition_day(cfg: Any, day: str = "") -> dict[str, Any]:
    day_value = _parse_date(str(day or "").strip() or today_str()).isoformat()
    with db.connect(cfg.db_path) as conn:
        entries = [dict(r) for r in repository.list_nutrition_entries(conn, day_value)]
        presets = [dict(r) for r in repository.list_food_presets(conn)]
    return {
        "day": day_value,
        "entries": entries,
        "totals": _totals_of(entries),
        "goals": _goals(cfg),
        "presets": presets,
    }


def nutrition_report(cfg: Any, days: int = 30) -> dict[str, Any]:
    days = max(1, min(days, 365))
    today = date.today()
    start_day = today - timedelta(days=days - 1)
    start, end = start_day.isoformat(), (today + timedelta(days=1)).isoformat()
    with db.connect(cfg.db_path) as conn:
        by_day = repository.nutrition_by_day(conn, start, end)

    series = []
    logged = 0
    cursor = start_day
    while cursor <= today:
        key = cursor.isoformat()
        point = by_day.get(key) or {"kcal": 0, "protein": 0.0, "carb": 0.0, "fat": 0.0}
        if point["kcal"] or point["protein"] or point["carb"] or point["fat"]:
            logged += 1
        series.append({"day": key, **point})
        cursor += timedelta(days=1)

    # 平均只按「记过的天」算：把没记的 0 也算进去，平均热量会假性偏低
    def avg(key: str) -> float:
        if not logged:
            return 0.0
        return round(sum(float(p[key]) for p in series) / logged, 1)

    return {
        "days": days,
        "start": start,
        "end": today.isoformat(),
        "logged_days": logged,
        "series": series,
        "avg": {
            "kcal": round(avg("kcal")),
            "protein": avg("protein"),
            "carb": avg("carb"),
            "fat": avg("fat"),
        },
        "goals": _goals(cfg),
    }


def add_nutrition_entry(cfg: Any, payload: Any) -> dict[str, Any]:
    data = _clean_nutrition(payload)
    data["created_at"] = now_str()
    with db.connect(cfg.db_path) as conn:
        repository.insert_nutrition_entry(conn, data)
    return nutrition_day(cfg, data["day"])


def delete_nutrition_entry(cfg: Any, entry_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        row = repository.get_nutrition_entry(conn, entry_id)
        if not row:
            raise ApiError(404, "这条饮食记录不存在")
        repository.delete_nutrition_entry(conn, entry_id)
        day = str(row["day"])
    return nutrition_day(cfg, day)


def create_food_preset(cfg: Any, payload: Any) -> dict[str, Any]:
    """常用食物：同名覆盖（改数字就再存一次），省得先删后建。"""
    if not isinstance(payload, dict):
        raise ApiError(400, "请求体必须是 JSON 对象")
    name = _text(payload.get("name"), "食物名", MAX_NAME_LEN, required=True)
    data = {
        "name": name,
        "kcal": _int(payload.get("kcal"), "热量", 0, MAX_KCAL, 0),
        "protein": _float(payload.get("protein"), "蛋白质", 0, MAX_MACRO, 0),
        "carb": _float(payload.get("carb"), "碳水", 0, MAX_MACRO, 0),
        "fat": _float(payload.get("fat"), "脂肪", 0, MAX_MACRO, 0),
    }
    with db.connect(cfg.db_path) as conn:
        existing = repository.find_food_preset_by_name(conn, name)
        if existing:
            repository.update_food_preset(conn, int(existing["id"]), data)
            preset_id = int(existing["id"])
        else:
            data["created_at"] = now_str()
            preset_id = repository.insert_food_preset(conn, data)
    return {"id": preset_id, "presets": [dict(r) for r in list_food_presets_rows(cfg)]}


def list_food_presets_rows(cfg: Any) -> list[Any]:
    with db.connect(cfg.db_path) as conn:
        return repository.list_food_presets(conn)


def delete_food_preset(cfg: Any, preset_id: int) -> dict[str, Any]:
    with db.connect(cfg.db_path) as conn:
        repository.delete_food_preset(conn, preset_id)
    return {"deleted": preset_id, "presets": [dict(r) for r in list_food_presets_rows(cfg)]}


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

    rated = [int(s["rpe"]) for s in sessions if s["finished_at"] and int(s["rpe"] or 0) > 0]

    return {
        "days": days,
        "start": start[:10],
        "end": (end_day - timedelta(days=1)).isoformat(),
        "session_count": len(sessions),
        "total_volume": round(total_volume, 1),
        "total_sets": total_sets,
        "avg_duration_min": round(sum(durations) / len(durations)) if durations else 0,
        # 平均主观强度只统计「评过的」训练：没评的算 0 会把曲线拉平
        "avg_rpe": round(sum(rated) / len(rated), 1) if rated else 0,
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
        "progress_photos",
        "nutrition_entries",
        "food_presets",
        "meta",
    }
    if not (known & set(payload.keys())):
        raise ApiError(400, "这不是我的奋斗的备份文件")
    for table in (
        "exercises",
        "routines",
        "sessions",
        "body_metrics",
        "progress_photos",
        "nutrition_entries",
        "food_presets",
    ):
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
