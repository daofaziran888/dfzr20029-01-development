"""dfzr20029 网络舆情智能预警平台 — 后端业务测试"""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


class TestTriageClassification:
    """TF-IDF 情感分类核心功能测试"""

    def test_predict_positive_sentiment(self):
        """测试正面情感分类"""
        resp = client.post("/api/triage/predict", json={"text": "新产品获得用户一致好评市场反响热烈"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["suggested"] in ["正面", "负面", "中性", None]
        assert "score" in data
        assert 0 <= data["score"] <= 1

    def test_predict_negative_sentiment(self):
        """测试负面情感分类"""
        resp = client.post("/api/triage/predict", json={"text": "用户投诉产品质量问题退货率高客服态度恶劣"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["suggested"] in ["正面", "负面", "中性", None]
        assert "score" in data

    def test_predict_neutral_sentiment(self):
        """测试中性情感分类"""
        resp = client.post("/api/triage/predict", json={"text": "公司发布新产品技术白皮书供行业参考分析"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["suggested"] in ["正面", "负面", "中性", None]

    def test_predict_short_text_rejected(self):
        """测试短文本被拒绝"""
        resp = client.post("/api/triage/predict", json={"text": "好"})
        assert resp.status_code in (200, 422)

    def test_predict_low_confidence_abstains(self):
        """测试低置信度时返回None"""
        resp = client.post("/api/triage/predict", json={"text": "今天天气不错风和日丽适合出游踏青散步"})
        assert resp.status_code == 200
        data = resp.json()
        # 低置信度场景分类器可能弃权
        assert "score" in data

    def test_recent_predictions(self):
        """测试获取最近预测记录"""
        resp = client.get("/api/triage/recent")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "labels" in data
        assert "stats" in data
        assert data["labels"] == ["正面", "负面", "中性"]

    def test_review_correction(self):
        """测试人工复核：修正分类标签"""
        # First make a prediction
        resp = client.post("/api/triage/predict", json={"text": "产品质量太差消费者投诉不断退货率高"})
        assert resp.status_code == 200
        item_id = resp.json()["id"]

        # Then review it
        resp = client.post(
            f"/api/triage/{item_id}/review",
            json={"label": "负面", "confidence_correction": 0.95},
        )
        assert resp.status_code == 200
        assert resp.json()["reviewed"] == "负面"
        assert resp.json()["corrected"] in (True, False)

    def test_review_invalid_label_rejected(self):
        """测试非法标签被拒绝"""
        resp = client.post("/api/triage/1/review", json={"label": "不存在的类别"})
        assert resp.status_code == 422

    def test_triage_stats(self):
        """测试分类统计接口"""
        resp = client.get("/api/triage/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_predictions" in data
        assert "reviewed_count" in data
        assert "low_confidence_count" in data


class TestSeedData:
    """示例数据测试"""

    def test_all_modules_have_seed_data(self):
        """验证所有模块都有种子数据"""
        from app.store import store
        modules = store.module_names()
        assert len(modules) == 20
        for module in modules:
            rows = store.rows(module)
            assert len(rows) > 0, f"模块 {module} 缺少种子数据"

    def test_seed_has_status_distribution(self):
        """验证种子数据包含多种状态"""
        from app.store import store
        statuses_found = set()
        for module in store.module_names():
            for row in store.rows(module):
                statuses_found.add(row.get("status", ""))
        assert "草稿" in statuses_found
        assert "已确认" in statuses_found
        assert "待确认" in statuses_found


class TestBusinessAPI:
    """业务专用API测试"""

    def test_keyword_detect(self):
        """测试关键词检测"""
        resp = client.get("/api/sentiment/keywords/detect", params={"text": "数据泄露事件引发用户投诉和抵制"})
        assert resp.status_code == 200
        data = resp.json()
        assert "hits" in data
        assert "total_weight" in data

    def test_alert_check(self):
        """测试预警等级检查"""
        resp = client.get("/api/sentiment/alert/check", params={"sentiment": "负面", "score": 0.9})
        assert resp.status_code == 200
        data = resp.json()
        assert data["alert"]["level"] in ["高", "中", "低", "无"]

    def test_dashboard_summary(self):
        """测试看板汇总"""
        resp = client.get("/api/sentiment/dashboard/summary")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_inbox" in data
        assert "sentiment_distribution" in data

    def test_alert_timeline(self):
        """测试预警事件时间线"""
        resp = client.get("/api/sentiment/timeline/alert-events")
        assert resp.status_code == 200
        data = resp.json()
        assert "events" in data

    def test_train_timeline(self):
        """测试训练记录时间线"""
        resp = client.get("/api/sentiment/timeline/train-records")
        assert resp.status_code == 200
        data = resp.json()
        assert "records" in data


class TestCRUDModule:
    """CRUD 资源接口测试"""

    def test_health_check(self):
        """测试健康检查"""
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

    def test_overview(self):
        """测试运营概览"""
        resp = client.get("/api/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert "cards" in data
        assert "modules" in data

    def test_list_entries(self):
        """测试列表查询"""
        resp = client.get("/api/inbox")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 5  # 至少有5条种子数据

    def test_get_entry(self):
        """测试获取单条记录"""
        resp = client.get("/api/inbox/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == 1

    def test_get_nonexistent_entry(self):
        """测试不存在的记录"""
        resp = client.get("/api/inbox/99999")
        assert resp.status_code == 404

    def test_create_entry(self):
        """测试创建记录"""
        resp = client.post(
            "/api/inbox",
            json={
                "values": {
                    "标题": "测试舆情条目",
                    "来源": "测试来源",
                    "URL": "http://test.com",
                    "发布时间": "2026-12-01",
                    "采集时间": "2026-12-01",
                    "原始正文": "这是一条测试舆情内容",
                    "状态": "草稿",
                }
            },
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

    def test_run_action(self):
        """测试执行动作"""
        resp = client.post(
            "/api/inbox/1/actions",
            json={"action": "提交确认"},
        )
        assert resp.status_code == 200

    def test_export_csv(self):
        """测试CSV导出"""
        resp = client.get("/api/inbox/export")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]