"""
HTTP 控制器：只做三件事 —— 解析请求、调用 service、格式化响应。

不写业务规则，不直接碰 SQL。想看"某条规则是什么"去 service.py；
想看"某个字段怎么存"去 repository.py。

【新增一个接口的完整步骤】
1. 在 service.py 写业务函数（输入校验 + 取数/写库）；
2. 在这里写一个 async handler（解析参数 → 调 service → 返回 json）；
3. 在文件底部的 register() 里挂一行路由；
4. 前端在 src/api/ 加一个调用方法。
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from aiohttp import web

import db
import ha_bridge
import service
from errors import ApiError

log = logging.getLogger("bigger.api")


# ---------------------------------------------------------------------------
# 请求解析小工具
# ---------------------------------------------------------------------------


def _cfg(request: web.Request) -> Any:
    """从 app 上取配置。create_app 里挂上去的，全局唯一。"""
    return request.app["cfg"]


async def _json(request: web.Request) -> Any:
    """读 JSON 体；不是合法 JSON 一律回 400，不要把解析异常漏成 500。"""
    try:
        return await request.json()
    except Exception as exc:
        raise ApiError(400, "请求体不是合法 JSON") from exc


def _path_id(request: web.Request, name: str) -> int:
    try:
        return int(request.match_info[name])
    except (KeyError, ValueError) as exc:
        raise ApiError(400, f"{name} 必须是整数") from exc


def _query_int(request: web.Request, name: str, default: int = 0) -> int:
    raw = request.query.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ApiError(400, f"{name} 必须是整数") from exc


# ---------------------------------------------------------------------------
# HA 传感器同步：写操作之后异步推，不拖慢响应
# ---------------------------------------------------------------------------


async def _safe_push(cfg: Any, stats: dict[str, Any]) -> None:
    """包一层 try，保证后台任务失败不会变成 "Task exception was never retrieved"。"""
    try:
        await ha_bridge.push_states(cfg, stats)
    except Exception:
        log.warning("HA sync failed", exc_info=True)


def _queue_push(request: web.Request) -> None:
    """写操作后异步同步传感器，不阻塞响应。没配 HA 时 push_states 会自己跳过。"""
    try:
        stats = service.build_stats(_cfg(request))
        asyncio.create_task(_safe_push(_cfg(request), stats))
    except Exception:
        log.warning("build stats for HA push failed", exc_info=True)


# ---------------------------------------------------------------------------
# 健康检查（HA 的 watchdog 会打 /health）
# ---------------------------------------------------------------------------


async def health(_: web.Request) -> web.Response:
    """存活探针：进程还在就回 200，不碰数据库。"""
    return web.json_response({"status": "ok"})


async def ready(request: web.Request) -> web.Response:
    """就绪探针：能连上数据库才算就绪。"""
    with db.connect(_cfg(request).db_path) as conn:
        conn.execute("SELECT 1")
    return web.json_response({"status": "ready"})


# ---------------------------------------------------------------------------
# 动作库
# ---------------------------------------------------------------------------


async def list_exercises(request: web.Request) -> web.Response:
    """GET /api/exercises?q=卧推&muscle=胸"""
    return web.json_response(
        service.list_exercises(
            _cfg(request),
            request.query.get("q", ""),
            request.query.get("muscle", ""),
        )
    )


async def get_exercise(request: web.Request) -> web.Response:
    return web.json_response(service.get_exercise(_cfg(request), _path_id(request, "exercise_id")))


async def create_exercise(request: web.Request) -> web.Response:
    exercise = service.create_exercise(_cfg(request), await _json(request))
    return web.json_response(exercise, status=201)


async def update_exercise(request: web.Request) -> web.Response:
    exercise = service.update_exercise(
        _cfg(request), _path_id(request, "exercise_id"), await _json(request)
    )
    return web.json_response(exercise)


async def delete_exercise(request: web.Request) -> web.Response:
    result = service.delete_exercise(_cfg(request), _path_id(request, "exercise_id"))
    return web.json_response(result)


# ---------------------------------------------------------------------------
# 训练计划
# ---------------------------------------------------------------------------


async def list_routines(request: web.Request) -> web.Response:
    return web.json_response(service.list_routines(_cfg(request)))


async def get_routine(request: web.Request) -> web.Response:
    return web.json_response(service.get_routine(_cfg(request), _path_id(request, "routine_id")))


async def create_routine(request: web.Request) -> web.Response:
    routine = service.create_routine(_cfg(request), await _json(request))
    return web.json_response(routine, status=201)


async def update_routine(request: web.Request) -> web.Response:
    routine = service.update_routine(
        _cfg(request), _path_id(request, "routine_id"), await _json(request)
    )
    return web.json_response(routine)


async def delete_routine(request: web.Request) -> web.Response:
    return web.json_response(service.delete_routine(_cfg(request), _path_id(request, "routine_id")))


# ---------------------------------------------------------------------------
# 训练会话
# ---------------------------------------------------------------------------


async def list_sessions(request: web.Request) -> web.Response:
    """GET /api/sessions?limit=50&offset=0"""
    limit = max(1, min(_query_int(request, "limit", 50), 200))
    offset = max(0, _query_int(request, "offset", 0))
    return web.json_response(service.list_sessions(_cfg(request), limit, offset))


async def get_active_session(request: web.Request) -> web.Response:
    """GET /api/sessions/active —— 首页判断要不要显示「继续训练」。"""
    return web.json_response(service.get_active(_cfg(request)))


async def get_session(request: web.Request) -> web.Response:
    return web.json_response(service.get_session(_cfg(request), _path_id(request, "session_id")))


async def start_session(request: web.Request) -> web.Response:
    """POST /api/sessions —— {day_id} 按计划开始，或 {name} 空白训练。"""
    result = service.start_session(_cfg(request), await _json(request))
    _queue_push(request)
    return web.json_response(result, status=201)


async def finish_session(request: web.Request) -> web.Response:
    """POST /api/sessions/{id}/finish —— 结束并写备注。"""
    result = service.finish_session(
        _cfg(request), _path_id(request, "session_id"), await _json(request)
    )
    _queue_push(request)
    return web.json_response(result)


async def delete_session(request: web.Request) -> web.Response:
    result = service.delete_session(_cfg(request), _path_id(request, "session_id"))
    _queue_push(request)
    return web.json_response(result)


async def add_session_exercise(request: web.Request) -> web.Response:
    """POST /api/sessions/{id}/exercises —— 训练中临时加动作，默认铺 3 组。"""
    result = service.add_session_exercise(
        _cfg(request), _path_id(request, "session_id"), await _json(request)
    )
    return web.json_response(result)


async def add_set(request: web.Request) -> web.Response:
    """POST /api/sessions/{id}/sets —— 给某个动作追加一组。"""
    result = service.add_set(_cfg(request), _path_id(request, "session_id"), await _json(request))
    return web.json_response(result, status=201)


async def update_set(request: web.Request) -> web.Response:
    """PATCH /api/sessions/{id}/sets/{set_id} —— 改重量 / 次数 / 勾选。"""
    result = service.update_set(
        _cfg(request),
        _path_id(request, "session_id"),
        _path_id(request, "set_id"),
        await _json(request),
    )
    return web.json_response(result)


async def delete_set(request: web.Request) -> web.Response:
    result = service.delete_set(
        _cfg(request), _path_id(request, "session_id"), _path_id(request, "set_id")
    )
    return web.json_response(result)


# ---------------------------------------------------------------------------
# 身体数据
# ---------------------------------------------------------------------------


async def list_body(request: web.Request) -> web.Response:
    """GET /api/body?days=90 —— 0 或不传 = 全部。"""
    return web.json_response(service.list_body(_cfg(request), max(0, _query_int(request, "days", 0))))


async def upsert_body(request: web.Request) -> web.Response:
    """POST /api/body —— 按 day 覆盖写入，同一天只会有一条。"""
    result = service.upsert_body(_cfg(request), await _json(request))
    _queue_push(request)
    return web.json_response(result, status=201)


async def delete_body(request: web.Request) -> web.Response:
    return web.json_response(service.delete_body(_cfg(request), _path_id(request, "body_id")))


# ---------------------------------------------------------------------------
# 统计与备份
# ---------------------------------------------------------------------------


async def get_stats(request: web.Request) -> web.Response:
    """GET /api/stats —— 首屏和 HA 传感器共用同一份口径。"""
    return web.json_response(service.build_stats(_cfg(request)))


async def get_report(request: web.Request) -> web.Response:
    """GET /api/stats/report?days=28 —— 统计页图表数据。"""
    return web.json_response(service.build_report(_cfg(request), _query_int(request, "days", 28)))


async def export_all(request: web.Request) -> web.Response:
    """GET /api/export —— 带 Content-Disposition，浏览器直接下载 JSON。"""
    body = json.dumps(service.export_all(_cfg(request)), ensure_ascii=False, indent=2)
    response = web.Response(text=body, content_type="application/json")
    response.headers["Content-Disposition"] = 'attachment; filename="bigger-backup.json"'
    return response


async def import_all(request: web.Request) -> web.Response:
    """POST /api/import —— 全量替换（老备份缺的表保留现有数据）。"""
    result = service.import_all(_cfg(request), await _json(request))
    _queue_push(request)
    return web.json_response(result)


# ---------------------------------------------------------------------------
# 路由总表：加接口只改这里
# ---------------------------------------------------------------------------


def register(app: web.Application) -> None:
    """
    所有路由在此登记。

    注意顺序：app.py 会在这些之后注册静态资源的 catch-all，
    所以 /api/* 必须先挂上，否则会被 SPA fallback 吃掉。
    /active 也要写在 /{session_id} 前面，否则 "active" 会被当成 id。
    """
    router = app.router
    router.add_get("/health", health)
    router.add_get("/ready", ready)

    router.add_get("/api/exercises", list_exercises)
    router.add_post("/api/exercises", create_exercise)
    router.add_get("/api/exercises/{exercise_id}", get_exercise)
    router.add_patch("/api/exercises/{exercise_id}", update_exercise)
    router.add_put("/api/exercises/{exercise_id}", update_exercise)
    router.add_delete("/api/exercises/{exercise_id}", delete_exercise)

    router.add_get("/api/routines", list_routines)
    router.add_post("/api/routines", create_routine)
    router.add_get("/api/routines/{routine_id}", get_routine)
    router.add_patch("/api/routines/{routine_id}", update_routine)
    router.add_put("/api/routines/{routine_id}", update_routine)
    router.add_delete("/api/routines/{routine_id}", delete_routine)

    router.add_get("/api/sessions", list_sessions)
    router.add_post("/api/sessions", start_session)
    router.add_get("/api/sessions/active", get_active_session)
    router.add_get("/api/sessions/{session_id}", get_session)
    router.add_delete("/api/sessions/{session_id}", delete_session)
    router.add_post("/api/sessions/{session_id}/finish", finish_session)
    router.add_post("/api/sessions/{session_id}/exercises", add_session_exercise)
    router.add_post("/api/sessions/{session_id}/sets", add_set)
    router.add_patch("/api/sessions/{session_id}/sets/{set_id}", update_set)
    router.add_delete("/api/sessions/{session_id}/sets/{set_id}", delete_set)

    router.add_get("/api/body", list_body)
    router.add_post("/api/body", upsert_body)
    router.add_delete("/api/body/{body_id}", delete_body)

    router.add_get("/api/stats", get_stats)
    router.add_get("/api/stats/report", get_report)
    router.add_get("/api/export", export_all)
    router.add_post("/api/import", import_all)
