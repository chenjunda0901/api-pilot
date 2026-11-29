"""报告落库与变量合并（从线性执行器中拆出）。

执行器只负责编排；把「结果字典 → ReportStep」的字段映射、脚本输出合并、
变量列表就地合并这些纯逻辑放在这里，便于单测与复用（场景执行、单步调试、
数据驱动执行共用同一套落库语义）。
"""

from __future__ import annotations

import json
from typing import Any

from app.models.report_step import ReportStep
from app.models.scene_step import SceneStep


def sanitize_error_message(exc: Exception) -> str:
    """写入报告的异常信息脱敏：只留类型，不落路径/连接串。"""
    return f"{type(exc).__name__}: 步骤执行异常，详情请查看服务端日志"


def _join_script_output(result: dict, prefix: str, field: str) -> str | None:
    parts = []
    for stage in ("pre", "post"):
        value = result.get(f"{stage}_script_{field}")
        if value:
            label = "前置脚本" if stage == "pre" else "后置脚本"
            parts.append(f"[{label}] {value}")
    return "\n".join(parts) if parts else None


def build_report_step(report_id: int, step: SceneStep, result: dict[str, Any]) -> ReportStep:
    """把单步执行结果字典转换成 ReportStep 记录。

    统一三处（普通步骤 / 循环体 / 失败分支）的构造逻辑，避免字段漂移。
    """
    return ReportStep(
        report_id=report_id,
        scene_step_id=step.id,
        api_id=step.api_id,
        sort_order=step.sort_order,
        status=result.get("status", "error"),
        duration=result.get("duration", 0),
        request_url=result.get("request_url", ""),
        request_method=result.get("request_method", ""),
        request_headers=json.dumps(result.get("request_headers", {})),
        request_body=result.get("request_body", ""),
        response_status=result.get("response_status", 0),
        response_headers=json.dumps(result.get("response_headers", {})),
        response_body=result.get("response_body", ""),
        assertions=json.dumps(result.get("assertions", [])),
        error_message=result.get("error_message"),
        script_output=_join_script_output(result, "", "output"),
        script_error=_join_script_output(result, "", "error"),
    )


def merge_persisted_vars(existing_vars: list, changed_vars: dict) -> None:
    """把脚本提取的变量合并进已有变量列表（就地更新）。

    key 已存在则更新 value，不存在则追加为 enabled 的新变量。
    """
    for key, value in changed_vars.items():
        for item in existing_vars:
            if isinstance(item, dict) and item.get("key") == key:
                item["value"] = value
                break
        else:
            existing_vars.append({"key": key, "value": value, "enabled": True})
