"""专题追踪领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TopicService(BaseModuleService):
    MODULE = "topic"
    ENTITY = "专题"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["专题名称", "关键词组合", "创建日期", "关联舆情数", "热度趋势", "负责人", "状态"]
    REQUIRED_FIELDS = ["专题名称", "关键词组合", "创建日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交专题": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
