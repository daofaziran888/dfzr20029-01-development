"""舆情分析专用API：关键词检测、预警引擎、趋势分析等。"""
from __future__ import annotations

from fastapi import APIRouter, Query
from app.store import store
from app.triage_feature import detect_keywords, check_alert_rules, SAMPLES

router = APIRouter(prefix="/api/sentiment", tags=["舆情分析"])


@router.get("/keywords/detect")
def detect_keywords_api(text: str = Query(..., min_length=2)):
    """检测文本中命中的关键词并返回加权评分"""
    keyword_rows = store.rows("keyword")
    result = detect_keywords(text, keyword_rows)
    return {"text": text, **result}


@router.get("/alert/check")
def check_alert_api(sentiment: str, score: float, text: str = ""):
    """根据情感和关键词检查预警等级"""
    keyword_rows = store.rows("keyword")
    kw_result = detect_keywords(text, keyword_rows) if text else {"hits": [], "total_weight": 0, "hit_count": 0}
    alert = check_alert_rules(sentiment, score, kw_result)
    return {"sentiment": sentiment, "score": score, "alert": alert}


@router.get("/trend/heatmap")
def trend_heatmap():
    """舆情热度趋势统计：按话题聚合热度值"""
    trend_rows = store.rows("trend")
    topics = {}
    for row in trend_rows:
        if row.get("status") == "已确认":
            topic = row.get("话题名称", "未知")
            try:
                heat = float(row.get("热度值", 0))
            except (ValueError, TypeError):
                heat = 0.0
            if topic not in topics:
                topics[topic] = []
            topics[topic].append({
                "date": row.get("分析日期", ""),
                "heat": heat,
                "sentiment_ratio": row.get("情感占比", ""),
                "change": row.get("环比变化", ""),
            })
    return {"topics": topics}


@router.get("/dashboard/summary")
def dashboard_summary():
    """舆情监控实时看板汇总数据"""
    inbox_rows = store.rows("inbox")
    predict_rows = store.rows("predict")
    alert_rows = store.rows("alert")
    review_rows = store.rows("review")

    # 情感分布统计
    sentiment_count = {"正面": 0, "负面": 0, "中性": 0, "未分类": 0}
    for row in predict_rows:
        sent = row.get("预测情感", "未分类")
        if sent in sentiment_count:
            sentiment_count[sent] += 1
        else:
            sentiment_count["未分类"] += 1

    # 预警等级分布
    alert_levels = {"高": 0, "中": 0, "低": 0}
    for row in alert_rows:
        level = row.get("预警等级", "低")
        if level in alert_levels:
            alert_levels[level] += 1

    return {
        "total_inbox": len(inbox_rows),
        "total_predictions": len(predict_rows),
        "total_alerts": len(alert_rows),
        "total_reviews": len(review_rows),
        "sentiment_distribution": sentiment_count,
        "alert_distribution": alert_levels,
        "pending_reviews": sum(1 for r in review_rows if r.get("pending")),
        "model_labels": list(SAMPLES.keys()),
    }


@router.get("/timeline/alert-events")
def alert_timeline():
    """预警事件时间线"""
    alert_rows = sorted(
        store.rows("alert"),
        key=lambda r: r.get("触发时间", ""),
        reverse=True,
    )
    return {
        "events": [
            {
                "id": r.get("事件编号", ""),
                "time": r.get("触发时间", ""),
                "level": r.get("预警等级", ""),
                "rule": r.get("触发规则", ""),
                "status": r.get("处理状态", ""),
            }
            for r in alert_rows
        ]
    }


@router.get("/timeline/train-records")
def train_timeline():
    """模型训练记录时间线"""
    train_rows = sorted(
        store.rows("retrain"),
        key=lambda r: r.get("训练日期", ""),
        reverse=True,
    )
    return {
        "records": [
            {
                "id": r.get("训练编号", ""),
                "date": r.get("训练日期", ""),
                "accuracy": r.get("准确率", ""),
                "samples": r.get("训练样本", ""),
                "deploy": r.get("部署状态", ""),
                "operator": r.get("操作人", ""),
            }
            for r in train_rows
        ]
    }