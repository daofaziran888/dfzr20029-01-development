"""趋势分析领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TrendService(BaseModuleService):
    MODULE = "trend"
    ENTITY = "趋势数据"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["分析日期", "话题名称", "热度值", "情感占比", "信息源分布", "环比变化", "分析员"]
    REQUIRED_FIELDS = ["分析日期", "话题名称", "热度值"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交趋势数据": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
