"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.source import SourceService
from app.services.crawl import CrawlService
from app.services.inbox import InboxService
from app.services.model import ModelService
from app.services.predict import PredictService
from app.services.rule import RuleService
from app.services.alert import AlertService
from app.services.topic import TopicService
from app.services.review import ReviewService
from app.services.task import TaskService
from app.services.label import LabelService
from app.services.keyword import KeywordService
from app.services.report import ReportService
from app.services.trend import TrendService
from app.services.feedback import FeedbackService
from app.services.retrain import RetrainService
from app.services.sensitive import SensitiveService
from app.services.compete import CompeteService
from app.services.verify import VerifyService
from app.services.dashboard import DashboardService

SERVICES: dict[str, BaseModuleService] = {
    "source": SourceService(),
    "crawl": CrawlService(),
    "inbox": InboxService(),
    "model": ModelService(),
    "predict": PredictService(),
    "rule": RuleService(),
    "alert": AlertService(),
    "topic": TopicService(),
    "review": ReviewService(),
    "task": TaskService(),
    "label": LabelService(),
    "keyword": KeywordService(),
    "report": ReportService(),
    "trend": TrendService(),
    "feedback": FeedbackService(),
    "retrain": RetrainService(),
    "sensitive": SensitiveService(),
    "compete": CompeteService(),
    "verify": VerifyService(),
    "dashboard": DashboardService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
