"""舆情收录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InboxService(BaseModuleService):
    MODULE = "inbox"
    ENTITY = "舆情条目"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["标题", "来源", "URL", "发布时间", "采集时间", "原始正文", "状态"]
    REQUIRED_FIELDS = ["标题", "来源", "URL"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交舆情条目": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
