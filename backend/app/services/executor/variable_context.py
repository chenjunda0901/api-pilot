"""场景变量上下文的构建（从执行器拆出）。

优先级：项目全局变量 < 环境变量。预加载的全局变量可传入以避免 N+1 查询。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.environment import Environment
from app.models.project import Project
from app.utils.json_helpers import safe_json_load

logger = logging.getLogger("executor.variables")


async def build_variables(
    db: AsyncSession,
    env: Environment | None,
    project_id: int | None = None,
    preloaded_globals: dict | None = None,
) -> dict[str, Any]:
    """构建变量字典：项目全局变量先入，环境变量覆盖同名键。"""
    variables: dict[str, Any] = {}

    if project_id and preloaded_globals:
        variables.update(preloaded_globals)
    elif project_id:
        try:
            result = await db.execute(select(Project).where(Project.id == project_id))
            project = result.scalar_one_or_none()
            if project and project.global_variables:
                for item in safe_json_load(project.global_variables, []):
                    if (
                        isinstance(item, dict)
                        and item.get("key")
                        and item.get("enabled", True)
                    ):
                        variables[item["key"]] = item.get("value", "")
        except (OSError, ValueError) as exc:
            logger.warning("加载项目全局变量失败: %s: %s", type(exc).__name__, exc)

    if env:
        for item in safe_json_load(env.variables, []):
            if isinstance(item, dict) and item.get("key"):
                variables[item["key"]] = item.get("value", "")

    return variables
