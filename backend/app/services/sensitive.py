"""敏感词管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SensitiveService(BaseModuleService):
    MODULE = "sensitive"
    ENTITY = "敏感词"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["敏感词", "级别", "启用日期", "启用原因", "创建人", "解除日期", "状态"]
    REQUIRED_FIELDS = ["敏感词", "级别", "启用日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交敏感词": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
