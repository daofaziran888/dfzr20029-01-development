"""采集任务领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CrawlService(BaseModuleService):
    MODULE = "crawl"
    ENTITY = "采集任务"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["任务名称", "信息源", "关键词", "采集周期", "开始时间", "执行状态", "最后采集"]
    REQUIRED_FIELDS = ["任务名称", "信息源", "关键词"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交采集任务": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
