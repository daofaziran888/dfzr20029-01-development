"""TF-IDF 情感分类器：正面/负面/中性 + 低置信度转人工复核 + 反馈重训练。"""

from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from math import log, sqrt
import os
from pathlib import Path
import re
import sqlite3

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/triage", tags=["情感分类"])

# 情感分类样本库：涵盖不同行业的真实舆情表述
SAMPLES = {
    "正面": [
        "新产品发布后市场反响热烈，用户好评如潮",
        "公司财报显示同比增长，利润大幅提升",
        "客服响应速度获得消费者一致认可",
        "品牌形象持续提升，美誉度达到历史新高",
        "公益捐赠活动获得社会各界广泛赞誉",
        "技术创新成果荣获行业大奖，引领发展",
        "员工满意度调查结果优异，团队士气高涨",
        "合作伙伴点赞产品质量和服务水平",
        "产品质量通过国际权威认证，出口额增长",
        "粉丝社群活跃度持续攀升，口碑传播效应明显",
    ],
    "负面": [
        "用户投诉产品质量问题，退货率大幅增加",
        "数据泄露事件引发公众担忧和信任危机",
        "客服投诉激增处理缓慢用户强烈不满",
        "产品缺陷导致安全事故公司紧急召回",
        "高管不当言论引发网络声讨和抵制",
        "虚假宣传被监管部门调查处罚",
        "薪资拖欠引发员工集体维权行动",
        "环保违规被曝光企业形象严重受损",
        "供应链断裂导致交付延迟客户大规模流失",
        "涉及不正当竞争被同行起诉索赔",
    ],
    "中性": [
        "公司发布新产品技术白皮书供行业参考",
        "行业研究报告分析市场格局和发展趋势",
        "企业参加行业展会展示最新解决方案",
        "政策解读分析相关法规对企业的影响",
        "季度市场调研报告发布行业景气指数",
        "技术标准更新企业需调整合规策略",
        "行业论坛讨论数字化转型的实践案例",
        "宏观经济数据公布市场观望情绪浓厚",
        "企业发布可持续发展报告和ESG评级",
        "行业协会换届选举产生新一届理事会",
    ],
}


class SentimentInput(BaseModel):
    text: str = Field(min_length=2, max_length=1500, pattern=r"\S")
    # 同一 client 令牌只受理一次：断网重试、跨文档重放都回到同一条反馈。
    client: str | None = Field(default=None, max_length=200)
    site: str | None = Field(default=None, max_length=80)


class SentimentReview(BaseModel):
    label: str
    confidence_correction: float | None = None
    site: str | None = Field(default=None, max_length=80)
    client: str | None = Field(default=None, max_length=200)
    ticket: str | None = Field(default=None, max_length=200)


class SiteStamp(BaseModel):
    """跨文档续办时，站点自报的受理身份；同一凭据在两站只能各签一次。"""
    site: str = Field(default="browser", min_length=1, max_length=80)
    client: str | None = Field(default=None, max_length=200)
    ticket: str | None = Field(default=None, max_length=200)


def connect():
    path = Path(os.environ.get("TRIAGE_DB", "runtime/triage.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS feedback ("
        "id INTEGER PRIMARY KEY, "
        "text TEXT NOT NULL, "
        "suggested TEXT, "
        "score REAL, "
        "example TEXT, "
        "reviewed TEXT, "
        "confidence_correction REAL, "
        "client TEXT, "
        "accepted_site TEXT, "
        "accepted_at TEXT, "
        "review_site TEXT, "
        "reviewed_at TEXT)"
    )
    # 老库只补列，不迁移也不丢记录。
    columns = {row[1] for row in db.execute("PRAGMA table_info(feedback)")}
    for column in ("client", "accepted_site", "accepted_at", "review_site", "reviewed_at"):
        if column not in columns:
            db.execute(f"ALTER TABLE feedback ADD COLUMN {column} TEXT")
    # 同一受理令牌唯一：并发重试也只会落一条反馈。
    db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS feedback_client"
        " ON feedback(client) WHERE client IS NOT NULL"
    )
    return db


def receipt(row: sqlite3.Row | dict, decisions: dict[str, dict] | None = None) -> dict:
    entry = dict(row)
    decisions = decisions or {}
    return dict(
        entry,
        # 两份受理回执：首次预测受理，以及最近一次人工复核受理。
        prediction_receipt=dict(
            site=entry.get("accepted_site"),
            at=entry.get("accepted_at"),
            suggested=entry.get("suggested"),
            score=entry.get("score"),
        ),
        review_receipt=dict(
            site=entry.get("review_site"),
            at=entry.get("reviewed_at"),
            label=entry.get("reviewed"),
        ),
        corrected=(
            entry.get("suggested") != entry.get("reviewed")
            if entry.get("reviewed") else None
        ),
        decision=decisions or None,
    )


SLOT_TABLE = (
    "CREATE TABLE IF NOT EXISTS review_slot ("
    "ticket TEXT PRIMARY KEY, holder TEXT, holder_at TEXT, "
    "holder_progress INTEGER NOT NULL DEFAULT 0, "
    "holder_compatibility INTEGER NOT NULL DEFAULT 0, "
    "waiters TEXT NOT NULL DEFAULT '[]')"
)

SLOT_LOG = (
    "CREATE TABLE IF NOT EXISTS review_slot_log ("
    "id INTEGER PRIMARY KEY, ticket TEXT, site TEXT, granted INTEGER,"
    " holder TEXT, at TEXT)"
)


def slot_conn():
    db = connect()
    db.execute(SLOT_TABLE)
    db.execute(SLOT_LOG)
    return db


def slot_rank(progress: int, compatibility: int) -> tuple:
    """主管预授权：先比兼容程度，再比已办理进度；同分保留已持有名额的一方。"""
    return (int(compatibility), int(progress))


def _slot_row(db, ticket: str):
    return db.execute("SELECT * FROM review_slot WHERE ticket=?", (ticket,)).fetchone()


def _log(db, ticket: str, site: str, granted: bool, holder: str | None) -> None:
    db.execute(
        "INSERT INTO review_slot_log(ticket,site,granted,holder,at) VALUES(?,?,?,?,?)",
        (ticket, site, int(granted), holder, now()),
    )


def review_slot_state(ticket: str) -> dict:
    with closing(slot_conn()) as db, db:
        row = _slot_row(db, ticket)
        if not row:
            return dict(ticket=ticket, holder=None, waiters=[], granted=False)
        return dict(
            ticket=ticket,
            holder=row["holder"],
            holder_progress=row["holder_progress"],
            holder_compatibility=row["holder_compatibility"],
            holder_at=row["holder_at"],
            waiters=json.loads(row["waiters"] or "[]"),
            granted=bool(row["holder"]),
        )


SLOT_LEASE_SECONDS = 45


def _holder_active(row, lease: int = SLOT_LEASE_SECONDS) -> bool:
    """持有站在租期内持续刷名额；超过租期视为离线，可被恢复站接手。"""
    if not row or not row["holder_at"]:
        return False
    try:
        from datetime import datetime, timezone

        seen = datetime.fromisoformat(row["holder_at"])
    except ValueError:
        return False
    return (datetime.now(timezone.utc) - seen).total_seconds() < lease


def review_slot_claim(
    ticket: str,
    site: str,
    progress: int = 0,
    compatibility: int = 0,
    release: bool = False,
    recover: bool = False,
) -> dict:
    """申领唯一续办名额。

    - 同一凭据只有一格名额；两站同时获准也只落一个持有站。
    - release=True 表示持有站断网/下线，名额空出后交接。
    - recover=True 表示等待站恢复，按兼容程度或办理进度自动接手剩余工作。
    """
    with closing(slot_conn()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _slot_row(db, ticket)
        waiters = [w for w in json.loads(row["waiters"] or "[]") if isinstance(w, dict)] if row else []
        waiters = [w for w in waiters if w.get("site") != site]
        candidate = dict(site=site, progress=int(progress), compatibility=int(compatibility))
        holder = row["holder"] if row else None
        holder_state = (
            dict(site=holder, progress=row["holder_progress"],
                 compatibility=row["holder_compatibility"]) if row and holder else None
        )

        def save(new_holder: dict | None, queue: list[dict], granted: bool) -> dict:
            db.execute(
                "INSERT INTO review_slot(ticket,holder,holder_at,holder_progress,"
                "holder_compatibility,waiters) VALUES(?,?,?,?,?,?)"
                " ON CONFLICT(ticket) DO UPDATE SET holder=excluded.holder,"
                " holder_at=excluded.holder_at, holder_progress=excluded.holder_progress,"
                " holder_compatibility=excluded.holder_compatibility,"
                " waiters=excluded.waiters",
                (ticket, new_holder["site"] if new_holder else None, now(),
                 (new_holder or {}).get("progress", 0),
                 (new_holder or {}).get("compatibility", 0),
                 json.dumps(queue, ensure_ascii=False)),
            )
            _log(db, ticket, site, granted, new_holder["site"] if new_holder else None)
            return dict(ticket=ticket, granted=granted,
                        holder=new_holder["site"] if new_holder else None,
                        holder_materials=holder_state, waiters=queue, site=site)

        if release and holder == site:
            # 持有站离线：名额留给队列里优先级最高的等待站，没有等待站就空着。
            nxt = max(waiters, key=lambda w: slot_rank(w.get("progress", 0), w.get("compatibility", 0)),
                      default=None)
            queue = [w for w in waiters if not nxt or w.get("site") != nxt.get("site")]
            return save(nxt, queue, bool(nxt))

        if holder is None:
            queue = waiters if recover else waiters
            return save(candidate, queue, True)

        if holder == site:
            merged = dict(candidate, progress=max(int(progress), row["holder_progress"]))
            return save(merged, waiters, True)

        if recover and _holder_active(row):
            # 持有站还在线（刚刷新过名额）：恢复站先只回查，不做抢占。
            waiters.append(candidate)
            save(holder_state, waiters, False)
            return dict(ticket=ticket, granted=False, holder=holder,
                        holder_materials=holder_state, waiters=waiters, site=site)

        if recover or slot_rank(progress, compatibility) > slot_rank(
            row["holder_progress"], row["holder_compatibility"]
        ):
            # 兼容程度/办理进度更高的一站自动接手；原持有站留在队列回查。
            queue = [holder_state, *waiters] if holder_state else waiters
            return save(candidate, queue, True)

        waiters.append(candidate)
        save(holder_state, waiters, False)
        return dict(ticket=ticket, granted=False, holder=holder,
                    holder_materials=holder_state, waiters=waiters, site=site)


def review_slot_complete(ticket: str, site: str) -> dict:
    """名额持有站签回后释放名额，等待站恢复时按预授权顺序接手剩余工作。"""
    with closing(slot_conn()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _slot_row(db, ticket)
        if not row or row["holder"] != site:
            return review_slot_state(ticket)
        waiters = [w for w in json.loads(row["waiters"] or "[]") if isinstance(w, dict)]
        nxt = max(waiters, key=lambda w: slot_rank(
            w.get("progress", 0), w.get("compatibility", 0)), default=None)
        db.execute(
            "UPDATE review_slot SET holder=?, holder_at=?, holder_progress=?,"
            " holder_compatibility=?, waiters=? WHERE ticket=?",
            (nxt["site"] if nxt else None, now(),
             (nxt or {}).get("progress", 0), (nxt or {}).get("compatibility", 0),
             json.dumps([w for w in waiters if nxt and w.get("site") != nxt["site"]], ensure_ascii=False),
             ticket),
        )
        _log(db, ticket, site, bool(nxt is None), nxt["site"] if nxt else None)
    # 事务提交后再读回状态，避免看到尚未落库的旧持有站。
    return review_slot_state(ticket)


def review_slot_drop(ticket: str, site: str) -> dict:
    """断网站只交回名额、保留已签材料；等待站恢复后按预授权顺序补位。"""
    with closing(slot_conn()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = _slot_row(db, ticket)
        if not row or row["holder"] != site:
            return review_slot_state(ticket)
        waiters = [w for w in json.loads(row["waiters"] or "[]") if isinstance(w, dict)]
        nxt = max(waiters, key=lambda w: slot_rank(
            w.get("progress", 0), w.get("compatibility", 0)), default=None)
        db.execute(
            "UPDATE review_slot SET holder=?, holder_at=?, holder_progress=?,"
            " holder_compatibility=?, waiters=? WHERE ticket=?",
            (nxt["site"] if nxt else None, now(),
             (nxt or {}).get("progress", 0), (nxt or {}).get("compatibility", 0),
             json.dumps([w for w in waiters if not nxt or w.get("site") != nxt["site"]], ensure_ascii=False),
             ticket),
        )
        _log(db, ticket, site, False, nxt["site"] if nxt else None)
    return review_slot_state(ticket)


def stamp(site: SiteStamp | None) -> str:
    return (site.site if site else "browser").strip() or "browser"


def now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def tokens(text):
    chunks = re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.lower())
    return Counter(
        token
        for chunk in chunks
        for token in (
            [chunk]
            if chunk.isascii() or len(chunk) == 1
            else [chunk[i : i + 2] for i in range(len(chunk) - 1)]
        )
    )


def classify(text, examples):
    documents = [tokens(sample) for _, sample in examples]
    frequency = Counter(term for doc in documents for term in doc)

    def vector(counts):
        return {
            t: (1 + log(n)) * (1 + log((1 + len(documents)) / (1 + frequency[t])))
            for t, n in counts.items()
        }

    query = vector(tokens(text))
    query_norm = sqrt(sum(v * v for v in query.values()))
    scores = {}
    for (label, sample), doc in zip(examples, documents):
        vec = vector(doc)
        denom = query_norm * sqrt(sum(v * v for v in vec.values()))
        sim = sum(v * vec.get(t, 0) for t, v in query.items()) / denom if denom else 0
        if label not in scores or sim > scores[label][0]:
            scores[label] = (sim, sample)
    ranked = sorted(scores, key=lambda label: scores[label][0], reverse=True)
    best = ranked[0]
    score, sample = scores[best]
    runner_up = scores[ranked[1]][0] if len(ranked) > 1 else 0.0
    # 情感分类阈值：正面/负面区分度要求更高
    certain = score >= 0.15 and score - runner_up >= 0.04
    return (best if certain else None, round(score, 4), sample if score else None)


def detect_keywords(text, keyword_list):
    """关键词命中检测和加权评分"""
    hits = []
    total_weight = 0.0
    for kw in keyword_list:
        if kw.get("关键词", "") and kw["关键词"] in text:
            try:
                weight = float(kw.get("权重", 1))
            except (ValueError, TypeError):
                weight = 1.0
            hits.append({"keyword": kw["关键词"], "weight": weight, "category": kw.get("所属类别", "")})
            total_weight += weight
    return {"hits": hits, "total_weight": total_weight, "hit_count": len(hits)}


def check_alert_rules(sentiment, score, keyword_hits):
    """预警规则引擎：根据情感和关键词命中判定预警等级"""
    level = "无"
    reasons = []
    # 负面情感+高置信度 → 高级别预警
    if sentiment == "负面" and score >= 0.3:
        level = "高"
        reasons.append("负面情感高置信度")
    # 关键词命中权重高
    if keyword_hits.get("total_weight", 0) >= 2.0:
        if level == "无":
            level = "中"
        elif level == "中":
            level = "高"
        reasons.append(f"关键词命中权重{keyword_hits['total_weight']:.1f}")
    # 低置信度
    if score < 0.15:
        if level == "无":
            level = "低"
        reasons.append("低置信度需人工研判")
    return {"level": level, "reasons": reasons, "need_review": score < 0.15}


@router.post("/predict")
def predict(item: SentimentInput):
    text = item.text.strip()
    if len(text) < 2:
        raise HTTPException(422, "请至少输入两个字符")
    client = (item.client or "").strip() or None
    site = (item.site or "browser").strip() or "browser"
    with closing(connect()) as db, db:
        # 幂等受理：同一 client 令牌在同一站重试（含跨文档重放）只落一份记录，
        # 返回的仍是上一次的编号和回执。
        if client:
            existing = db.execute(
                "SELECT * FROM feedback WHERE client=?", (client,)
            ).fetchone()
            if existing:
                return receipt(existing, {"reused": True, "site": site})
        base = [(k, s) for k, samples in SAMPLES.items() for s in samples]
        corpus = {sample: label for label, sample in base}
        for row in db.execute(
            "SELECT text,reviewed FROM feedback WHERE reviewed IS NOT NULL ORDER BY id"
        ):
            corpus[row["text"]] = row["reviewed"]
        sentiment, score, source = classify(text, [(k, s) for s, k in corpus.items()])
        try:
            cursor = db.execute(
                "INSERT INTO feedback(text,suggested,score,example,client,accepted_site,accepted_at)"
                " VALUES(?,?,?,?,?,?,?)",
                (text, sentiment, score, source, client, site, now()),
            )
        except sqlite3.IntegrityError:
            # 并发重放：另一个请求刚受理了同一令牌，回到它那条记录。
            row = db.execute("SELECT * FROM feedback WHERE client=?", (client,)).fetchone()
            return receipt(row, {"reused": True, "site": site})
        row = db.execute("SELECT * FROM feedback WHERE id=?", (cursor.lastrowid,)).fetchone()
        return receipt(row, {"reused": False, "site": site})


@router.post("/predict/batch")
def predict_batch(texts: list[str]):
    """批量情感分析"""
    results = []
    for text in texts:
        results.append(predict(SentimentInput(text=text)))
    return {"total": len(results), "results": results}


@router.get("/recent")
def recent():
    with closing(connect()) as db:
        items = [
            receipt(r)
            for r in db.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT 50")
        ]
        # 统计分布
        stats = {"正面": 0, "负面": 0, "中性": 0, "未确定": 0}
        for item in items:
            label = item.get("reviewed") or item.get("suggested") or "未确定"
            if label in stats:
                stats[label] += 1
            else:
                stats["未确定"] += 1
        return {
            "labels": list(SAMPLES),
            "items": items,
            "stats": stats,
            "model_version": "sentiment-v1.0",
        }


@router.post("/{item_id}/review")
def review(item_id: int, item: SentimentReview):
    if item.label not in SAMPLES:
        raise HTTPException(422, "未知情感类别")
    site = (item.site or "browser").strip() or "browser"
    if item.ticket:
        # 凭迁移凭据续办时，只有拿到唯一名额的一站能签回。
        slot = review_slot_state(item.ticket)
        if slot.get("holder") and slot["holder"] != site:
            raise HTTPException(409, f"续办名额在 {slot['holder']}，本页只可回查")
    with closing(connect()) as db, db:
        row = db.execute("SELECT * FROM feedback WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(404, "反馈不存在")
        # 已签材料只签一次：原站的原样重试回到原回执，不再开第二个名额。
        if row["reviewed"] and (not item.client or item.client == row["client"]):
            result = receipt(row, {"reused": True, "site": row["review_site"] or site})
            result["reviewer"] = row["review_site"]
            return result
        # 迁移后的另一站凭同一份已签材料续办：改由对方签回，仍是同一条记录。
        db.execute(
            "UPDATE feedback SET reviewed=?, confidence_correction=?, review_site=?, reviewed_at=?"
            " WHERE id=?",
            (item.label, item.confidence_correction, site, now(), item_id),
        )
        row = db.execute("SELECT * FROM feedback WHERE id=?", (item_id,)).fetchone()
        result = receipt(row, {"reused": False, "site": site})
    if item.ticket:
        # 本店签回完成，释放名额；等待站恢复后自动接手剩余工作。
        result["slot"] = review_slot_complete(item.ticket, site)
    return result


@router.get("/stats")
def triage_stats():
    """获取分类统计概览"""
    with closing(connect()) as db:
        total = db.execute("SELECT COUNT(*) as cnt FROM feedback").fetchone()["cnt"]
        reviewed = db.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE reviewed IS NOT NULL"
        ).fetchone()["cnt"]
        low_confidence = db.execute(
            "SELECT COUNT(*) as cnt FROM feedback WHERE score < 0.15 AND suggested IS NOT NULL"
        ).fetchone()["cnt"]
        return {
            "total_predictions": total,
            "reviewed_count": reviewed,
            "low_confidence_count": low_confidence,
            "review_rate": round(reviewed / total * 100, 1) if total else 0,
            "classification_labels": list(SAMPLES.keys()),
        }


@router.get("/{item_id}")
def feedback_item(item_id: int):
    """按编号回查一条反馈（含两份受理回执）。"""
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM feedback WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(404, "反馈不存在")
        return receipt(row)
