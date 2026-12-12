"""
仓储层：只负责 SQL，不抛业务错误、不做校验、不组装视图。

约定：
- 每个函数第一个参数是连接，返回 sqlite3.Row / list[Row] / int，由 service 决定怎么用；
- 多步写入由 service 持有事务（db.connect 的 with 块内），这里不自己 commit；
- 列清单集中在这里（EXERCISE_COLUMNS / BODY_COLUMNS），service 的校验只认这几个字段。
"""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable

# service._clean_* 的可写字段白名单。加字段时这里和 db.SCHEMA 一起改。
EXERCISE_COLUMNS = ("name", "muscle", "equipment", "note", "image")
BODY_COLUMNS = ("day", "weight", "body_fat", "waist", "chest", "arm", "thigh", "note")
ROUTINE_COLUMNS = ("name", "note", "sort")

# 「这一组算不算练了」。三种计量方式任填其一就算，全空才是没记。
# done 只是界面勾选状态，不进统计口径（训练中常先填数字后勾）。
# 所有聚合 SQL 都用这个常量插值，改口径只改这一行。
VALID_SET = "(st.reps > 0 OR st.duration_sec > 0 OR st.distance_m > 0)"


# ---------------------------------------------------------------------------
# 动作库
# ---------------------------------------------------------------------------


def list_exercises(conn: sqlite3.Connection, keyword: str = "", muscle: str = "") -> list[sqlite3.Row]:
    sql = "SELECT * FROM exercises WHERE 1=1"
    args: list[Any] = []
    if keyword:
        sql += " AND (name LIKE ? OR note LIKE ?)"
        like = f"%{keyword}%"
        args += [like, like]
    if muscle:
        sql += " AND muscle = ?"
        args.append(muscle)
    sql += " ORDER BY CASE muscle WHEN '胸' THEN 1 WHEN '背' THEN 2 WHEN '腿' THEN 3 " \
           "WHEN '肩' THEN 4 WHEN '手臂' THEN 5 WHEN '核心' THEN 6 WHEN '有氧' THEN 7 ELSE 8 END, name"
    return list(conn.execute(sql, args))


def get_exercise(conn: sqlite3.Connection, exercise_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM exercises WHERE id = ?", (exercise_id,)).fetchone()


def find_exercise_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM exercises WHERE name = ?", (name,)).fetchone()


def insert_exercise(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO exercises (name, muscle, equipment, note, image, is_preset, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            data["name"],
            data.get("muscle", ""),
            data.get("equipment", ""),
            data.get("note", ""),
            data.get("image", ""),
            int(data.get("is_preset", 0)),
            data.get("created_at", ""),
        ),
    )
    return int(cur.lastrowid)


def update_exercise(conn: sqlite3.Connection, exercise_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{col} = ?" for col in data)
    conn.execute(f"UPDATE exercises SET {sets} WHERE id = ?", (*data.values(), exercise_id))


def delete_exercise(conn: sqlite3.Connection, exercise_id: int) -> None:
    conn.execute("DELETE FROM exercises WHERE id = ?", (exercise_id,))


def exercise_usage(conn: sqlite3.Connection, exercise_id: int) -> dict[str, int]:
    """动作被引用的次数：计划里出现几次、历史记录里有几组。"""
    plans = conn.execute(
        "SELECT COUNT(*) AS n FROM routine_exercises WHERE exercise_id = ?", (exercise_id,)
    ).fetchone()["n"]
    sets = conn.execute(
        "SELECT COUNT(*) AS n FROM session_sets WHERE exercise_id = ?", (exercise_id,)
    ).fetchone()["n"]
    return {"plans": int(plans), "sets": int(sets)}


# ---------------------------------------------------------------------------
# 训练计划
# ---------------------------------------------------------------------------


def list_routines(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """计划列表，附带训练日数和动作总数，列表页直接用。"""
    return list(
        conn.execute(
            """
            SELECT r.*,
                   (SELECT COUNT(*) FROM routine_days d WHERE d.routine_id = r.id) AS day_count,
                   (SELECT COUNT(*) FROM routine_exercises re
                      JOIN routine_days d2 ON d2.id = re.day_id
                     WHERE d2.routine_id = r.id) AS exercise_count
              FROM routines r
             ORDER BY r.sort, r.id
            """
        )
    )


def get_routine(conn: sqlite3.Connection, routine_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM routines WHERE id = ?", (routine_id,)).fetchone()


def find_routine_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM routines WHERE name = ?", (name,)).fetchone()


def insert_routine(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO routines (name, note, sort, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (
            data["name"],
            data.get("note", ""),
            int(data.get("sort", 0)),
            data.get("created_at", ""),
            data.get("updated_at", ""),
        ),
    )
    return int(cur.lastrowid)


def update_routine(conn: sqlite3.Connection, routine_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{col} = ?" for col in data)
    conn.execute(f"UPDATE routines SET {sets} WHERE id = ?", (*data.values(), routine_id))


def delete_routine(conn: sqlite3.Connection, routine_id: int) -> None:
    conn.execute(
        "DELETE FROM routine_exercises WHERE day_id IN "
        "(SELECT id FROM routine_days WHERE routine_id = ?)",
        (routine_id,),
    )
    conn.execute("DELETE FROM routine_days WHERE routine_id = ?", (routine_id,))
    conn.execute("DELETE FROM routines WHERE id = ?", (routine_id,))


def list_days(conn: sqlite3.Connection, routine_id: int) -> list[sqlite3.Row]:
    """训练日列表，顺带数出各自的动作数。

    列表页要显示「推日 · 3 个动作」，这个数必须是**该训练日**的，
    不能拿计划总动作数顶替——不然「腿日 4 个动作」这种明显错的文案就出来了。
    """
    return list(
        conn.execute(
            """
            SELECT d.*,
                   (SELECT COUNT(*) FROM routine_exercises re WHERE re.day_id = d.id)
                       AS exercise_count
              FROM routine_days d
             WHERE d.routine_id = ?
             ORDER BY d.sort, d.id
            """,
            (routine_id,),
        )
    )


def get_day(conn: sqlite3.Connection, day_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM routine_days WHERE id = ?", (day_id,)).fetchone()


def insert_day(conn: sqlite3.Connection, routine_id: int, name: str, sort: int, weekday: int = 0) -> int:
    cur = conn.execute(
        "INSERT INTO routine_days (routine_id, name, weekday, sort) VALUES (?, ?, ?, ?)",
        (routine_id, name, weekday, sort),
    )
    return int(cur.lastrowid)


def delete_days_of_routine(conn: sqlite3.Connection, routine_id: int) -> None:
    conn.execute(
        "DELETE FROM routine_exercises WHERE day_id IN "
        "(SELECT id FROM routine_days WHERE routine_id = ?)",
        (routine_id,),
    )
    conn.execute("DELETE FROM routine_days WHERE routine_id = ?", (routine_id,))


def list_day_exercises(conn: sqlite3.Connection, day_id: int) -> list[sqlite3.Row]:
    """训练日里的动作安排，连表带出动作名/肌群/器械/示意图，前端不用二次查。"""
    return list(
        conn.execute(
            """
            SELECT re.*, e.name AS exercise_name, e.muscle, e.equipment, e.image
              FROM routine_exercises re
              JOIN exercises e ON e.id = re.exercise_id
             WHERE re.day_id = ?
             ORDER BY re.sort, re.id
            """,
            (day_id,),
        )
    )


def insert_routine_exercise(conn: sqlite3.Connection, day_id: int, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO routine_exercises "
        "(day_id, exercise_id, measure, sets, reps, weight, duration_sec, distance_m, "
        " rest_sec, note, sort) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            day_id,
            int(data["exercise_id"]),
            data.get("measure", "weight"),
            int(data.get("sets", 3)),
            int(data.get("reps", 10)),
            float(data.get("weight", 0)),
            int(data.get("duration_sec", 0)),
            float(data.get("distance_m", 0)),
            int(data.get("rest_sec", 90)),
            data.get("note", ""),
            int(data.get("sort", 0)),
        ),
    )
    return int(cur.lastrowid)


def days_scheduled_on(conn: sqlite3.Connection, weekday: int) -> list[sqlite3.Row]:
    """
    排在某一天（1=周一 … 7=周日）的所有训练日，带计划名。

    日历里「今天该练什么」和首页的今日推荐都走这条。
    weekday=0 表示不排期，永远不返回。
    """
    if weekday <= 0:
        return []
    return list(
        conn.execute(
            """
            SELECT d.*, r.name AS routine_name
              FROM routine_days d
              JOIN routines r ON r.id = d.routine_id
             WHERE d.weekday = ?
             ORDER BY r.sort, r.id, d.sort, d.id
            """,
            (weekday,),
        )
    )


# ---------------------------------------------------------------------------
# 训练会话
# ---------------------------------------------------------------------------


_SESSION_AGG = f"""
    SELECT s.*,
           (SELECT COUNT(*) FROM session_sets st
             WHERE st.session_id = s.id AND {VALID_SET}) AS set_count,
           (SELECT COALESCE(SUM(st.weight * st.reps), 0) FROM session_sets st
             WHERE st.session_id = s.id AND {VALID_SET}) AS volume,
           (SELECT COUNT(DISTINCT st.exercise_id) FROM session_sets st
             WHERE st.session_id = s.id AND {VALID_SET}) AS exercise_count
      FROM sessions s
"""


def list_sessions(conn: sqlite3.Connection, limit: int = 50, offset: int = 0) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            _SESSION_AGG + " ORDER BY s.started_at DESC, s.id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        )
    )


def get_session(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()


def get_session_with_agg(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row | None:
    return conn.execute(_SESSION_AGG + " WHERE s.id = ?", (session_id,)).fetchone()


def get_active_session(conn: sqlite3.Connection) -> sqlite3.Row | None:
    return conn.execute(
        _SESSION_AGG + " WHERE s.finished_at = '' ORDER BY s.started_at DESC LIMIT 1"
    ).fetchone()


def insert_session(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO sessions (routine_id, day_id, name, started_at, finished_at, rpe, note) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            int(data.get("routine_id", 0)),
            int(data.get("day_id", 0)),
            data["name"],
            data.get("started_at", ""),
            data.get("finished_at", ""),
            int(data.get("rpe", 0)),
            data.get("note", ""),
        ),
    )
    return int(cur.lastrowid)


def update_session(conn: sqlite3.Connection, session_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{col} = ?" for col in data)
    conn.execute(f"UPDATE sessions SET {sets} WHERE id = ?", (*data.values(), session_id))


def delete_session(conn: sqlite3.Connection, session_id: int) -> None:
    conn.execute("DELETE FROM session_sets WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def list_sets(conn: sqlite3.Connection, session_id: int) -> list[sqlite3.Row]:
    """一组一组的记录，连表带出动作名/肌群/示意图；service 按动作分组。"""
    return list(
        conn.execute(
            """
            SELECT st.*, e.name AS exercise_name, e.muscle, e.equipment, e.image
              FROM session_sets st
              JOIN exercises e ON e.id = st.exercise_id
             WHERE st.session_id = ?
             ORDER BY st.exercise_id,
                      (SELECT MIN(id) FROM session_sets x
                        WHERE x.session_id = st.session_id AND x.exercise_id = st.exercise_id),
                      st.set_index, st.id
            """,
            (session_id,),
        )
    )


def insert_set(conn: sqlite3.Connection, session_id: int, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO session_sets "
        "(session_id, exercise_id, set_index, weight, reps, duration_sec, distance_m, "
        " done, rest_sec, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            session_id,
            int(data["exercise_id"]),
            int(data.get("set_index", 1)),
            float(data.get("weight", 0)),
            int(data.get("reps", 0)),
            int(data.get("duration_sec", 0)),
            float(data.get("distance_m", 0)),
            int(data.get("done", 0)),
            int(data.get("rest_sec", 90)),
            data.get("created_at", ""),
        ),
    )
    return int(cur.lastrowid)


def get_set(conn: sqlite3.Connection, set_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM session_sets WHERE id = ?", (set_id,)).fetchone()


def update_set(conn: sqlite3.Connection, set_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{col} = ?" for col in data)
    conn.execute(f"UPDATE session_sets SET {sets} WHERE id = ?", (*data.values(), set_id))


def delete_set(conn: sqlite3.Connection, set_id: int) -> None:
    conn.execute("DELETE FROM session_sets WHERE id = ?", (set_id,))


def next_set_index(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(set_index), 0) AS n FROM session_sets "
        "WHERE session_id = ? AND exercise_id = ?",
        (session_id, exercise_id),
    ).fetchone()
    return int(row["n"]) + 1


def last_performance(conn: sqlite3.Connection, exercise_id: int) -> sqlite3.Row | None:
    """这个动作最近一次「记过数」的组，用来在训练中预填重量/次数。"""
    return conn.execute(
        f"""
        SELECT st.* FROM session_sets st
          JOIN sessions s ON s.id = st.session_id
         WHERE st.exercise_id = ? AND {VALID_SET}
         ORDER BY st.id DESC LIMIT 1
        """,
        (exercise_id,),
    ).fetchone()


def previous_day_session(
    conn: sqlite3.Connection, day_id: int, session_id: int, started_at: str
) -> sqlite3.Row | None:
    """
    同一个训练日、在这次之前最近一次**已完成**的训练。

    加重建议拿它当基准：只有「上次这个日子练过」才知道该不该往上加。
    按 started_at 比而不是 id 比，补录/导入的乱序数据也能对上。
    """
    if not day_id:
        return None
    # 同一秒内连开两次训练时 started_at 会相等，靠 id 兜底定先后；
    # 只比时间的话第二次开练查不到「上一次」，加重建议就永远不出现。
    return conn.execute(
        "SELECT * FROM sessions WHERE day_id = ? AND finished_at != '' "
        "AND (started_at < ? OR (started_at = ? AND id < ?)) "
        "ORDER BY started_at DESC, id DESC LIMIT 1",
        (day_id, started_at, started_at, session_id),
    ).fetchone()


def session_exercise_ids(conn: sqlite3.Connection, session_id: int) -> list[int]:
    rows = conn.execute(
        "SELECT DISTINCT exercise_id FROM session_sets WHERE session_id = ? ORDER BY exercise_id",
        (session_id,),
    )
    return [int(r["exercise_id"]) for r in rows]


# ---------------------------------------------------------------------------
# 身体数据
# ---------------------------------------------------------------------------


def list_body(conn: sqlite3.Connection, since_day: str = "") -> list[sqlite3.Row]:
    if since_day:
        return list(
            conn.execute(
                "SELECT * FROM body_metrics WHERE day >= ? ORDER BY day", (since_day,)
            )
        )
    return list(conn.execute("SELECT * FROM body_metrics ORDER BY day"))


def get_body_by_day(conn: sqlite3.Connection, day: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM body_metrics WHERE day = ?", (day,)).fetchone()


def upsert_body(conn: sqlite3.Connection, data: dict[str, Any], created_at: str) -> int:
    """
    同一天再写一次是覆盖（UNIQUE(day)）。

    只更新本次真正传了值的字段？不——表单是整份提交的，
    空输入就是要清空那项，所以整行覆盖才是符合直觉的行为。
    """
    conn.execute(
        """
        INSERT INTO body_metrics
            (day, weight, body_fat, waist, chest, arm, thigh, note, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(day) DO UPDATE SET
            weight = excluded.weight,
            body_fat = excluded.body_fat,
            waist = excluded.waist,
            chest = excluded.chest,
            arm = excluded.arm,
            thigh = excluded.thigh,
            note = excluded.note,
            updated_at = excluded.updated_at
        """,
        (
            data["day"],
            float(data.get("weight", 0)),
            float(data.get("body_fat", 0)),
            float(data.get("waist", 0)),
            float(data.get("chest", 0)),
            float(data.get("arm", 0)),
            float(data.get("thigh", 0)),
            data.get("note", ""),
            created_at,
            created_at,
        ),
    )
    row = get_body_by_day(conn, data["day"])
    return int(row["id"]) if row else 0


def delete_body(conn: sqlite3.Connection, body_id: int) -> None:
    conn.execute("DELETE FROM body_metrics WHERE id = ?", (body_id,))


# ---------------------------------------------------------------------------
# 统计原始数据
# ---------------------------------------------------------------------------


def finished_days(conn: sqlite3.Connection) -> list[str]:
    """有完成训练的日期（升序）。连续天数、周频率都从这里算。"""
    rows = conn.execute(
        "SELECT DISTINCT substr(started_at, 1, 10) AS day FROM sessions "
        "WHERE finished_at != '' AND started_at != '' ORDER BY day"
    )
    return [r["day"] for r in rows]


def sessions_between(conn: sqlite3.Connection, start: str, end: str) -> list[sqlite3.Row]:
    """
    [start, end) 之间完成的训练。

    用 started_at 的日期切片做区间，和 finished_days 口径一致；
    跨零点的训练算开始那天，符合「今晚练完算今天」的直觉。
    """
    return list(
        conn.execute(
            _SESSION_AGG
            + " WHERE s.finished_at != '' AND substr(s.started_at, 1, 10) >= ? "
              "AND substr(s.started_at, 1, 10) < ? ORDER BY s.started_at",
            (start, end),
        )
    )


def volume_by_day(conn: sqlite3.Connection, start: str, end: str) -> dict[str, float]:
    rows = conn.execute(
        f"""
        SELECT substr(s.started_at, 1, 10) AS day, SUM(st.weight * st.reps) AS volume
          FROM session_sets st
          JOIN sessions s ON s.id = st.session_id
         WHERE s.finished_at != '' AND {VALID_SET}
           AND substr(s.started_at, 1, 10) >= ? AND substr(s.started_at, 1, 10) < ?
         GROUP BY day ORDER BY day
        """,
        (start, end),
    )
    return {r["day"]: float(r["volume"] or 0) for r in rows}


def muscle_sets(conn: sqlite3.Connection, start: str, end: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            f"""
            SELECT CASE WHEN e.muscle = '' THEN '未分类' ELSE e.muscle END AS muscle,
                   COUNT(*) AS sets,
                   COALESCE(SUM(st.weight * st.reps), 0) AS volume
              FROM session_sets st
              JOIN sessions s ON s.id = st.session_id
              JOIN exercises e ON e.id = st.exercise_id
             WHERE s.finished_at != '' AND {VALID_SET}
               AND substr(s.started_at, 1, 10) >= ? AND substr(s.started_at, 1, 10) < ?
             GROUP BY muscle ORDER BY sets DESC
            """,
            (start, end),
        )
    )


def prs(conn: sqlite3.Connection, since: str = "") -> list[sqlite3.Row]:
    """
    每个动作的个人纪录。

    max_weight：单组最大重量（只算有次数的组）；
    best_1rm  ：按 Epley 公式估算的最大单次（weight * (1 + reps/30)），
               自重动作 weight=0 时恒为 0，前端据此隐藏。
    """
    sql = f"""
        SELECT e.id AS exercise_id, e.name, e.muscle, e.equipment,
               MAX(st.weight) AS max_weight,
               MAX(CASE WHEN st.weight > 0 THEN st.weight * (1 + st.reps / 30.0) ELSE 0 END) AS best_1rm,
               MAX(st.reps) AS max_reps,
               MAX(substr(s.started_at, 1, 10)) AS last_day
          FROM session_sets st
          JOIN sessions s ON s.id = st.session_id
          JOIN exercises e ON e.id = st.exercise_id
         WHERE s.finished_at != '' AND {VALID_SET}
    """
    args: list[Any] = []
    if since:
        sql += " AND substr(s.started_at, 1, 10) >= ?"
        args.append(since)
    sql += " GROUP BY e.id ORDER BY best_1rm DESC, max_weight DESC"
    return list(conn.execute(sql, args))


def lifetime_totals(conn: sqlite3.Connection) -> dict[str, float]:
    row = conn.execute(
        f"""
        SELECT COUNT(DISTINCT s.id) AS sessions,
               COALESCE(SUM(st.weight * st.reps), 0) AS volume,
               COUNT(st.id) AS sets
          FROM sessions s
          LEFT JOIN session_sets st ON st.session_id = s.id AND {VALID_SET}
         WHERE s.finished_at != ''
        """
    ).fetchone()
    # COUNT(*) 在这里是错的：LEFT JOIN 之后一行对应「一组」，练 4 组就会被算成 4 次训练。
    # 训练次数必须 COUNT(DISTINCT s.id)；组数用 COUNT(st.id)，没有组的训练自然是 NULL 不计。
    return {
        "sessions": float(row["sessions"] or 0),
        "volume": float(row["volume"] or 0),
        "sets": float(row["sets"] or 0),
    }


# ---------------------------------------------------------------------------
# 日历 / 排期
# ---------------------------------------------------------------------------


def sessions_in_range(conn: sqlite3.Connection, start: str, end: str) -> list[sqlite3.Row]:
    """
    [start, end) 之间的训练（含进行中，日历上要能看到「今天在练」）。

    和统计口径不同：统计只要 finished_at != ''，日历还要标进行中的那一条。
    """
    return list(
        conn.execute(
            _SESSION_AGG
            + " WHERE substr(s.started_at, 1, 10) >= ? AND substr(s.started_at, 1, 10) < ?"
              " ORDER BY s.started_at, s.id",
            (start, end),
        )
    )


def scheduled_days(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """所有绑了星期几的训练日（带计划名），日历和今日推荐共用。"""
    return list(
        conn.execute(
            """
            SELECT d.id AS day_id, d.name AS day_name, d.weekday, r.id AS routine_id,
                   r.name AS routine_name,
                   (SELECT COUNT(*) FROM routine_exercises re WHERE re.day_id = d.id)
                     AS exercise_count
              FROM routine_days d
              JOIN routines r ON r.id = d.routine_id
             WHERE d.weekday BETWEEN 1 AND 7
             ORDER BY r.sort, r.id, d.sort, d.id
            """
        )
    )


# ---------------------------------------------------------------------------
# 进度照片
# ---------------------------------------------------------------------------


def list_photos(conn: sqlite3.Connection, since_day: str = "") -> list[sqlite3.Row]:
    sql = "SELECT * FROM progress_photos"
    args: list[Any] = []
    if since_day:
        sql += " WHERE day >= ?"
        args.append(since_day)
    sql += " ORDER BY day DESC, id DESC"
    return list(conn.execute(sql, args))


def get_photo(conn: sqlite3.Connection, photo_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM progress_photos WHERE id = ?", (photo_id,)).fetchone()


def insert_photo(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO progress_photos (day, pose, file, note, created_at) VALUES (?, ?, ?, ?, ?)",
        (
            data["day"],
            data.get("pose", "正面"),
            data["file"],
            data.get("note", ""),
            data.get("created_at", ""),
        ),
    )
    return int(cur.lastrowid)


def delete_photo(conn: sqlite3.Connection, photo_id: int) -> None:
    conn.execute("DELETE FROM progress_photos WHERE id = ?", (photo_id,))


# ---------------------------------------------------------------------------
# 饮食记录
# ---------------------------------------------------------------------------


def list_nutrition_entries(conn: sqlite3.Connection, day: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM nutrition_entries WHERE day = ? ORDER BY id", (day,)
        )
    )


def get_nutrition_entry(conn: sqlite3.Connection, entry_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM nutrition_entries WHERE id = ?", (entry_id,)).fetchone()


def insert_nutrition_entry(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO nutrition_entries (day, name, kcal, protein, carb, fat, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            data["day"],
            data.get("name", ""),
            int(data.get("kcal", 0)),
            float(data.get("protein", 0)),
            float(data.get("carb", 0)),
            float(data.get("fat", 0)),
            data.get("created_at", ""),
        ),
    )
    return int(cur.lastrowid)


def delete_nutrition_entry(conn: sqlite3.Connection, entry_id: int) -> None:
    conn.execute("DELETE FROM nutrition_entries WHERE id = ?", (entry_id,))


def nutrition_by_day(conn: sqlite3.Connection, start: str, end: str) -> dict[str, dict[str, float]]:
    """[start, end) 每天的热量与三大营养素合计。日历式的补零由 service 做。"""
    rows = conn.execute(
        """
        SELECT day, SUM(kcal) AS kcal, SUM(protein) AS protein,
               SUM(carb) AS carb, SUM(fat) AS fat
          FROM nutrition_entries
         WHERE day >= ? AND day < ?
         GROUP BY day ORDER BY day
        """,
        (start, end),
    )
    return {
        r["day"]: {
            "kcal": int(r["kcal"] or 0),
            "protein": round(float(r["protein"] or 0), 1),
            "carb": round(float(r["carb"] or 0), 1),
            "fat": round(float(r["fat"] or 0), 1),
        }
        for r in rows
    }


def list_food_presets(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM food_presets ORDER BY sort, id"))


def find_food_preset_by_name(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM food_presets WHERE name = ?", (name,)).fetchone()


def insert_food_preset(conn: sqlite3.Connection, data: dict[str, Any]) -> int:
    sort_row = conn.execute("SELECT COALESCE(MAX(sort), 0) AS n FROM food_presets").fetchone()
    cur = conn.execute(
        "INSERT INTO food_presets (name, kcal, protein, carb, fat, sort, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            data["name"],
            int(data.get("kcal", 0)),
            float(data.get("protein", 0)),
            float(data.get("carb", 0)),
            float(data.get("fat", 0)),
            int(sort_row["n"]) + 1,
            data.get("created_at", ""),
        ),
    )
    return int(cur.lastrowid)


def update_food_preset(conn: sqlite3.Connection, preset_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{col} = ?" for col in data)
    conn.execute(f"UPDATE food_presets SET {sets} WHERE id = ?", (*data.values(), preset_id))


def delete_food_preset(conn: sqlite3.Connection, preset_id: int) -> None:
    conn.execute("DELETE FROM food_presets WHERE id = ?", (preset_id,))


# ---------------------------------------------------------------------------
# 杂项 / 导入导出
# ---------------------------------------------------------------------------


def get_meta(conn: sqlite3.Connection, key: str) -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row else ""


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def export_rows(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    def dump(table: str, order: str = "id") -> list[dict[str, Any]]:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY {order}")]

    return {
        "exercises": dump("exercises"),
        "routines": dump("routines"),
        "routine_days": dump("routine_days"),
        "routine_exercises": dump("routine_exercises"),
        "sessions": dump("sessions"),
        "session_sets": dump("session_sets"),
        "body_metrics": dump("body_metrics"),
        "progress_photos": dump("progress_photos"),
        "nutrition_entries": dump("nutrition_entries"),
        "food_presets": dump("food_presets"),
        "meta": dump("meta", "key"),
    }


def replace_all(conn: sqlite3.Connection, payload: dict[str, Any]) -> dict[str, int]:
    """
    全量替换。按外键顺序先清后插，id 原样写回，保证关联不断。

    只处理 payload 里出现的表：旧备份没有 body_metrics 就保留现有身体数据，
    不至于导一份老备份把体重历史清空。
    """
    tables = (
        "session_sets",
        "sessions",
        "routine_exercises",
        "routine_days",
        "routines",
        "exercises",
        "body_metrics",
        "progress_photos",
        "nutrition_entries",
        "food_presets",
        "meta",
    )
    inserted: dict[str, int] = {}
    for table in tables:
        rows = payload.get(table)
        if rows is None:
            continue
        conn.execute(f"DELETE FROM {table}")
        if not rows:
            inserted[table] = 0
            continue
        cols = list(rows[0].keys())
        # 只写当前表真实存在的列，防止旧备份带来已删字段
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        cols = [c for c in cols if c in existing]
        placeholders = ", ".join("?" for _ in cols)
        conn.executemany(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
            [tuple(row.get(c) for c in cols) for row in rows],
        )
        inserted[table] = len(rows)
    return inserted
