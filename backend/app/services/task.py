"""复核任务领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TaskService(BaseModuleService):
    MODULE = "task"
    ENTITY = "复核单"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["任务编号", "舆情编号", "复核原因", "分派人员", "分派时间", "完成时间", "复核结论"]
    REQUIRED_FIELDS = ["任务编号", "舆情编号", "复核原因"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交复核单": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
