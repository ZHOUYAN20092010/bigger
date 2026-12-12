"""
数据层基础：连接管理 + 建表。

设计要点（每条都是踩过的坑）：
- 显式 contextmanager，不用 `with sqlite3.connect(...)` —— 那个不会关连接；
- 全局串行锁：SQLite 是单写多读，串行化写入避免 "database is locked"；
- WAL 模式：读不阻塞写，训练中反复写组记录也不会互相卡；
- 表结构只在这里定义一次。

【加字段时】
改 SCHEMA 后，还要同步 repository 里的 COLUMNS / INSERT 列表，
否则 service 的校验不认这个字段、更新时会漏掉。
老库不会自动重建，但 _MIGRATIONS 会在启动时补列（只做加列）。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Iterator

# 全局锁：所有连接串行进出，简单但足够个人/家庭场景
_LOCK = Lock()

SCHEMA = """
-- 动作库。训练日模板和训练记录都引用它，所以删动作前要先看有没有人用。
CREATE TABLE IF NOT EXISTS exercises (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,                 -- 动作名，唯一
    muscle     TEXT NOT NULL DEFAULT '',      -- 主要肌群：胸 / 背 / 腿 / 肩 / 手臂 / 核心 / 有氧
    equipment  TEXT NOT NULL DEFAULT '',      -- 器械：杠铃 / 哑铃 / 器械 / 自重 / 弹力带 / 壶铃 / 其他
    note       TEXT NOT NULL DEFAULT '',      -- 动作要点
    image      TEXT NOT NULL DEFAULT '',      -- 示意图文件名（/media 下），空 = 没上传
    is_preset  INTEGER NOT NULL DEFAULT 0,    -- 1 = 预置动作，删除后不会被种子补回来
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_exercises_name ON exercises(name);
CREATE INDEX IF NOT EXISTS idx_exercises_muscle ON exercises(muscle);

-- 训练计划（一个计划 = 若干训练日，比如「推 / 拉 / 腿」）
CREATE TABLE IF NOT EXISTS routines (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    sort       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_routines_name ON routines(name);

-- 训练日：第 1 天 / 推日 / 腿日……
CREATE TABLE IF NOT EXISTS routine_days (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    routine_id INTEGER NOT NULL,
    name       TEXT NOT NULL,
    -- 绑定星期几：0 = 不排期，1~7 = 周一~周日（ISO 口径，和 date.weekday() 一致）。
    -- 有了它日历才能在没有训练记录的日子上标出「计划该练」。
    weekday    INTEGER NOT NULL DEFAULT 0,
    sort       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_routine_days_routine ON routine_days(routine_id);

-- 训练日里的动作安排：目标组数 / 次数 / 重量 / 组间休息
-- 一次训练开始时会按这份模板预先铺好每一组（done=0），训练中只要改数字和勾选。
--
-- measure 决定这个动作怎么计量（wger 那套按组设目标的做法）：
--   weight   → reps 次 × weight kg（力量动作）
--   time     → duration_sec 秒（平板支撑、静蹲）
--   distance → distance_m 米（划船机、跑步机按距离）
-- 三种互斥，切换类型时另外两个字段置 0，免得留下会被统计误读的残余值。
CREATE TABLE IF NOT EXISTS routine_exercises (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day_id       INTEGER NOT NULL,
    exercise_id  INTEGER NOT NULL,
    measure      TEXT NOT NULL DEFAULT 'weight',
    sets         INTEGER NOT NULL DEFAULT 3,
    reps         INTEGER NOT NULL DEFAULT 10,
    weight       REAL NOT NULL DEFAULT 0,
    duration_sec INTEGER NOT NULL DEFAULT 0,
    distance_m   REAL NOT NULL DEFAULT 0,
    rest_sec     INTEGER NOT NULL DEFAULT 90,
    note         TEXT NOT NULL DEFAULT '',
    sort         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_routine_ex_day ON routine_exercises(day_id);

-- 一次训练。finished_at 为空 = 还在进行中（同一时间只允许一条进行中）。
CREATE TABLE IF NOT EXISTS sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    routine_id   INTEGER NOT NULL DEFAULT 0,
    day_id       INTEGER NOT NULL DEFAULT 0,
    name         TEXT NOT NULL,
    started_at   TEXT NOT NULL DEFAULT '',
    finished_at  TEXT NOT NULL DEFAULT '',
    -- 主观强度 RPE 1~10（0 = 没评）。wger 记「这次练得怎么样」就靠它，
    -- 比备注更容易做趋势：同样的容量，RPE 降了就是进步。
    rpe          INTEGER NOT NULL DEFAULT 0,
    note         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sessions_started ON sessions(started_at);
CREATE INDEX IF NOT EXISTS idx_sessions_finished ON sessions(finished_at);

-- 每一组的实际记录。这⾥是全部统计、PR、容量趋势的唯一数据源。
-- 历史记录保留 exercise_id 和当时的重量/次数，删动作时不允许删有记录的动作。
--
-- 「有效组」的判定见 repository.VALID_SET：次数 > 0 或有氧的时段/距离 > 0，
-- 三列全空才算没记。重量型动作 duration_sec/distance_m 恒为 0，反之亦然。
CREATE TABLE IF NOT EXISTS session_sets (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL,
    exercise_id  INTEGER NOT NULL,
    set_index    INTEGER NOT NULL DEFAULT 1,
    weight       REAL NOT NULL DEFAULT 0,
    reps         INTEGER NOT NULL DEFAULT 0,
    duration_sec INTEGER NOT NULL DEFAULT 0,
    distance_m   REAL NOT NULL DEFAULT 0,
    done         INTEGER NOT NULL DEFAULT 0,
    -- 组间休息秒数。从计划模板带过来，训练中可按动作改；
    -- 前端拿它做休息倒计时，不同动作（大肌群 3 分钟、小肌群 60 秒）不必共用一个值。
    rest_sec    INTEGER NOT NULL DEFAULT 90,
    created_at  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sets_session ON session_sets(session_id);
CREATE INDEX IF NOT EXISTS idx_sets_exercise ON session_sets(exercise_id);

-- 身体数据：一天一条（day 唯一），体重 / 体脂 / 围度。
-- 用 UPSERT 写入，同一天改两次就是覆盖，不会堆出一串重复点。
CREATE TABLE IF NOT EXISTS body_metrics (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL,
    weight     REAL NOT NULL DEFAULT 0,
    body_fat   REAL NOT NULL DEFAULT 0,
    waist      REAL NOT NULL DEFAULT 0,
    chest      REAL NOT NULL DEFAULT 0,
    arm        REAL NOT NULL DEFAULT 0,
    thigh      REAL NOT NULL DEFAULT 0,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_body_day ON body_metrics(day);

-- 进度照片（wger 的 photo log）：一天可以多张，按姿势区分，时间线对比用。
-- 图片文件落在 MEDIA_DIR（加载项内是 /data/media），这里只存文件名。
CREATE TABLE IF NOT EXISTS progress_photos (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL,
    pose       TEXT NOT NULL DEFAULT '正面',
    file       TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_photos_day ON progress_photos(day);

-- 饮食记录：一条 = 一次吃的东西，某天的总量是当天所有条目求和。
-- 不做食物库，靠「常用食物」把常吃的那几样存成模板，点一下就是一条记录。
CREATE TABLE IF NOT EXISTS nutrition_entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT NOT NULL,
    name       TEXT NOT NULL DEFAULT '',
    kcal       INTEGER NOT NULL DEFAULT 0,
    protein    REAL NOT NULL DEFAULT 0,
    carb       REAL NOT NULL DEFAULT 0,
    fat        REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_nutrition_day ON nutrition_entries(day);

-- 常用食物模板：名字唯一，点一下往当天追加同样的一条记录。
CREATE TABLE IF NOT EXISTS food_presets (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    kcal       INTEGER NOT NULL DEFAULT 0,
    protein    REAL NOT NULL DEFAULT 0,
    carb       REAL NOT NULL DEFAULT 0,
    fat        REAL NOT NULL DEFAULT 0,
    sort       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_food_preset_name ON food_presets(name);

-- 杂项键值。目前放 exercises_seed：标记「预置动作已经种过」。
-- 没有这条标记，用户删掉的预置动作每次启动都会被补回来。
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);
"""

# 依赖迁移补出来的列，所以不能放在 SCHEMA 里——老库执行到建索引那一步会报
# "no such column"。补完列之后再建索引，顺序才正确。
_POST_MIGRATION_SQL = """
CREATE INDEX IF NOT EXISTS idx_sets_session ON session_sets(session_id);
CREATE INDEX IF NOT EXISTS idx_sets_exercise ON session_sets(exercise_id);
"""

# 轻量迁移：老库（表已存在但缺列）在这里补列，避免每次加字段都删库。
# 只做「加列」这一件事；改类型、删列仍然要手动处理。
_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    # 预置动作标记。早期库没有这一列，补上后种子逻辑才不会把它当用户动作。
    ("exercises", "is_preset", "INTEGER NOT NULL DEFAULT 0"),
    # 训练记录的自由备注（「今天状态差」「换窄握」）。
    ("sessions", "note", "TEXT NOT NULL DEFAULT ''"),
    # 每组自己的休息时长。老库补上后默认 90 秒，不影响已有记录。
    ("session_sets", "rest_sec", "INTEGER NOT NULL DEFAULT 90"),
    # --- 0.2.0：日历 / 计量类型 / RPE / 动作图 ---
    # 动作示意图。老动作留空，前端显示占位图标。
    ("exercises", "image", "TEXT NOT NULL DEFAULT ''"),
    # 训练日绑星期几（0 = 不排期）。
    ("routine_days", "weekday", "INTEGER NOT NULL DEFAULT 0"),
    # 动作的计量方式：weight / time / distance。
    ("routine_exercises", "measure", "TEXT NOT NULL DEFAULT 'weight'"),
    ("routine_exercises", "duration_sec", "INTEGER NOT NULL DEFAULT 0"),
    ("routine_exercises", "distance_m", "REAL NOT NULL DEFAULT 0"),
    # 每组的时长 / 距离。默认 0 = 这个动作不走这种计量，老数据不受影响。
    ("session_sets", "duration_sec", "INTEGER NOT NULL DEFAULT 0"),
    ("session_sets", "distance_m", "REAL NOT NULL DEFAULT 0"),
    # 主观强度，0 = 没评。
    ("sessions", "rpe", "INTEGER NOT NULL DEFAULT 0"),
)


@contextmanager
def connect(db_path: str) -> Iterator[sqlite3.Connection]:
    """
    打开连接并保证关闭。

    用法：
        with db.connect(cfg.db_path) as conn:
            conn.execute(...)
    正常退出自动 commit，异常自动 rollback，最后一定 close。
    """
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with _LOCK:
        conn = sqlite3.connect(str(target), timeout=10)
        conn.row_factory = sqlite3.Row  # 查询结果可以按列名取值
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db(db_path: str) -> None:
    """启动时建表 + 补列。CREATE TABLE IF NOT EXISTS，重复调用安全。"""
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
        _apply_migrations(conn)


def _apply_migrations(conn: sqlite3.Connection) -> None:
    """缺哪列补哪列。PRAGMA table_info 拿现有列名，已存在就跳过。"""
    for table, column, ddl in _MIGRATIONS:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    conn.executescript(_POST_MIGRATION_SQL)
