"""标注反馈领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "标注记录"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["舆情编号", "原始预测", "人工标注", "标注人", "标注日期", "是否训练集", "备注"]
    REQUIRED_FIELDS = ["舆情编号", "原始预测", "人工标注"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交标注记录": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
