"""竞品分析领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CompeteService(BaseModuleService):
    MODULE = "compete"
    ENTITY = "竞品档案"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["竞品名称", "监测关键词", "最新动态", "情感走势", "分析日期", "分析人", "结论"]
    REQUIRED_FIELDS = ["竞品名称", "监测关键词", "最新动态"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交竞品档案": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
