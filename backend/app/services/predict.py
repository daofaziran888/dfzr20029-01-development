"""情感分析领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PredictService(BaseModuleService):
    MODULE = "predict"
    ENTITY = "分析结果"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["舆情编号", "预测情感", "置信度", "关键词命中", "预测时间", "模型版本", "自动判定"]
    REQUIRED_FIELDS = ["舆情编号", "预测情感", "置信度"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交分析结果": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
