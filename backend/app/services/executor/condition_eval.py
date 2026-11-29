"""条件表达式安全求值（从执行器拆出）。

只允许基本运算、比较与变量引用；禁止函数调用、属性访问与类型遍历，
避免场景条件里写出 ``__class__.__mro__`` 一类逃逸路径。
"""

from __future__ import annotations

import copy
import logging

from simpleeval import InvalidExpression, NameNotDefined, SimpleEval

logger = logging.getLogger("executor.condition")


def evaluate_condition(expression: str, variables: dict) -> bool:
    """返回条件是否成立；任何解析/求值异常一律按 False 处理（跳过该步骤）。"""
    if not expression or not isinstance(expression, str):
        return False
    try:
        evaluator = SimpleEval(
            names=copy.deepcopy(variables),
            functions=None,  # 禁止所有函数调用
        )
        evaluator.types = []  # 禁止类型引用（如 __class__）
        evaluator.max_call_depth = 0  # 禁止函数调用链
        return bool(evaluator.eval(expression))
    except (NameNotDefined, InvalidExpression, TypeError, ValueError, SyntaxError) as exc:
        logger.warning(
            "Condition evaluation failed, skipping step: %s (%s: %s)",
            expression,
            type(exc).__name__,
            exc,
        )
        return False
