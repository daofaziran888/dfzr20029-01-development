"""模型重训领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RetrainService(BaseModuleService):
    MODULE = "retrain"
    ENTITY = "训练记录"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["训练编号", "训练样本", "训练日期", "准确率", "训练耗时", "操作人", "部署状态"]
    REQUIRED_FIELDS = ["训练编号", "训练样本", "训练日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交训练记录": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
