"""预警规则领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RuleService(BaseModuleService):
    MODULE = "rule"
    ENTITY = "预警规则"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["规则名称", "触发条件", "预警等级", "通知方式", "通知对象", "是否启用", "创建人"]
    REQUIRED_FIELDS = ["规则名称", "触发条件", "预警等级"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交预警规则": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
