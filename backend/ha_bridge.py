"""
HA 桥接：把训练汇总写进 Home Assistant 的传感器实体。

只同步汇总，不同步明细 —— 几百组记录灌进 HA 的 recorder 会撑爆数据库，
仪表盘上也只需要「本周练了几次 / 连续多少天 / 最近体重 / 上次训练」。

【要加传感器】
在 push_states() 的 entities 字典里加一条即可，entity_id 用 sensor.bigger_xxx，
HA 会自动创建。失败策略：任何一个推失败只记 warning，绝不影响主流程。
"""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

log = logging.getLogger("bigger.ha")

TIMEOUT = aiohttp.ClientTimeout(total=8)


async def push_states(cfg: Any, stats: dict[str, Any]) -> None:
    """
    推送 5 个传感器。

    stats 来自 service.build_stats()：
    week_workouts / week_goal / week_volume / streak / weight / weight_change /
    weight_day / last_training_day / days_since_training / total_sessions
    """
    if not cfg.ha_enabled:
        return

    headers = {
        "Authorization": f"Bearer {cfg.ha_token}",
        "Content-Type": "application/json",
    }

    week_attrs: dict[str, Any] = {
        "friendly_name": "本周训练",
        "icon": "mdi:dumbbell",
        "unit_of_measurement": "次",
        "目标": stats["week_goal"],
        "本周容量": stats["week_volume"],
    }

    weight_state = "unknown" if stats["weight"] is None else str(stats["weight"])
    weight_attrs: dict[str, Any] = {
        "friendly_name": "最近体重",
        "icon": "mdi:scale-bathroom",
        "unit_of_measurement": "kg",
    }
    if stats.get("weight_day"):
        weight_attrs["日期"] = stats["weight_day"]
    if stats.get("weight_change") is not None:
        weight_attrs["较上次"] = stats["weight_change"]

    # 「上次训练」用天数当状态（0 = 今天练了），日期放属性里
    since = stats.get("days_since_training")
    last_state = "unknown" if since is None else str(since)
    last_attrs: dict[str, Any] = {
        "friendly_name": "上次训练",
        "icon": "mdi:history",
        "unit_of_measurement": "天前",
    }
    if stats.get("last_training_day"):
        last_attrs["日期"] = stats["last_training_day"]

    entities = {
        "sensor.bigger_week_workouts": {
            "state": str(stats["week_workouts"]),
            "attributes": week_attrs,
        },
        "sensor.bigger_streak": {
            "state": str(stats["streak"]),
            "attributes": {
                "friendly_name": "连续训练",
                "icon": "mdi:fire",
                "unit_of_measurement": "天",
            },
        },
        "sensor.bigger_weight": {"state": weight_state, "attributes": weight_attrs},
        "sensor.bigger_last_training": {"state": last_state, "attributes": last_attrs},
        "sensor.bigger_total_sessions": {
            "state": str(stats["total_sessions"]),
            "attributes": {
                "friendly_name": "累计训练",
                "icon": "mdi:chart-timeline-variant",
                "unit_of_measurement": "次",
                "累计容量": stats["total_volume"],
            },
        },
    }

    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=headers) as session:
        for entity_id, body in entities.items():
            try:
                async with session.post(
                    f"{cfg.ha_url}/api/states/{entity_id}", json=body
                ) as resp:
                    if resp.status >= 400:
                        log.warning(
                            "HA rejected %s: %s %s", entity_id, resp.status, await resp.text()
                        )
            except Exception:
                # 传感器同步失败不应该影响主流程
                log.warning("push %s failed", entity_id, exc_info=True)
