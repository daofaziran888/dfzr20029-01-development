"""信源核验领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VerifyService(BaseModuleService):
    MODULE = "verify"
    ENTITY = "核验记录"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["信息源编号", "核验日期", "核验方式", "可信度评级", "核验人", "下次核验", "备注"]
    REQUIRED_FIELDS = ["信息源编号", "核验日期", "核验方式"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交核验记录": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
