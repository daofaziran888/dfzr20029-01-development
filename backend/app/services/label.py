"""标签字典领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LabelService(BaseModuleService):
    MODULE = "label"
    ENTITY = "标签"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["标签名称", "标签类别", "判定说明", "例句", "创建人", "使用次数", "状态"]
    REQUIRED_FIELDS = ["标签名称", "标签类别", "判定说明"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交标签": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
