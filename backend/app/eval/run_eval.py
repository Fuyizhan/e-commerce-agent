"""Agent 批量评测脚本（V1）。\n\n默认使用独立 PostgreSQL `ecommerce_eval` 与 Redis DB 15，逐条重置数据后通过真实 HTTP/SSE 调用 C2，\n结合 Langfuse trace 计算意图、工具、答案、转人工、RAG、延迟与 Token 指标。\n支持 `--case-id`、`--resume`、`--judge-only`、`--ragas-only`、`--refresh-traces` 等运行模式。\n"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import math
import os
import socket
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import asyncpg
import httpx
import uvicorn

DEFAULT_EVAL_DB = "ecommerce_eval"
DEFAULT_ADMIN_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/postgres"
DEFAULT_EVAL_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/ecommerce_eval"
DEFAULT_EVAL_REDIS_URL = "redis://localhost:6379/15"

ACCOUNT_BY_USER = {"U001": "zhangsan", "U002": "lisi", "U003": "wangwu", "U004": "zhaoliu"}
DEFAULT_PASSWORD = "123456"
TOOL_NAMES = {
    "rag_search", "query_order", "query_logistics", "query_product",
    "query_after_sale", "list_user_orders", "create_ticket", "transfer_human",
}
TOOL_BY_INTENT = {
    "转人工": "transfer_human",
    "建单": "create_ticket",
    "知识问答": "rag_search",
    "物流查询": "query_logistics",
    "订单查询": "query_order",
    "商品查询": "query_product",
    "售后查询": "query_after_sale",
    "订单列表查询": "list_user_orders",
}
QUERY_TOOLS = {
    "query_order", "query_logistics", "query_product",
    "query_after_sale", "list_user_orders",
}


def safe_print(message: str) -> None:
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        safe = message.encode(encoding, errors="replace").decode(encoding, errors="replace")
        print(safe, flush=True)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))
    return ordered[index]


def maybe_json(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def flatten_observations(trace: dict) -> list[dict]:
    result: list[dict] = []

    def walk(items: Any) -> None:
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            result.append(item)
            for child_key in ("observations", "children"):
                if child_key in item:
                    walk(item.get(child_key))

    walk(trace.get("observations") or [])
    return result


def normalize_tool_output(output: Any) -> Any:
    parsed = maybe_json(output)
    if isinstance(parsed, dict) and "content" in parsed:
        inner = maybe_json(parsed.get("content"))
        if isinstance(inner, dict):
            return inner
    return parsed


def extract_tool_calls(observations: list[dict]) -> list[dict]:
    tool_observations: list[tuple[str, int, dict]] = []
    for index, obs in enumerate(observations):
        name = obs.get("name")
        obs_type = str(obs.get("type") or "").lower()
        if name in TOOL_NAMES or obs_type == "tool":
            tool_observations.append((str(obs.get("startTime") or ""), index, obs))
    tool_observations.sort(key=lambda item: (item[0], item[1]))
    calls: list[dict] = []
    for _, _, obs in tool_observations:
        calls.append(
            {
                "name": obs.get("name"),
                "args": maybe_json(obs.get("input")) or {},
                "result": normalize_tool_output(obs.get("output")),
            }
        )
    return calls


def reorder_tool_calls_by_intents(
    tool_calls: list[dict],
    observations: list[dict],
) -> list[dict]:
    """Langfuse observation 顺序不代表模型发起调用顺序；优先用 run_agent metadata.intents 还原。"""
    if not tool_calls:
        return tool_calls
    run_obs = extract_run_agent_observation(observations)
    if not run_obs:
        return tool_calls
    metadata = maybe_json(run_obs.get("metadata")) or {}
    intents = metadata.get("intents") if isinstance(metadata, dict) else None
    if not isinstance(intents, list):
        return tool_calls
    ordered_names = [TOOL_BY_INTENT[item] for item in intents if item in TOOL_BY_INTENT]
    if len(ordered_names) != len(tool_calls):
        return tool_calls
    buckets: dict[str, list[dict]] = {}
    for call in tool_calls:
        buckets.setdefault(str(call.get("name")), []).append(call)
    if any(len(buckets.get(name, [])) != ordered_names.count(name) for name in set(ordered_names)):
        return tool_calls
    reordered: list[dict] = []
    for name in ordered_names:
        candidates = buckets.get(name)
        if not candidates:
            return tool_calls
        reordered.append(candidates.pop(0))
    return reordered


def extract_run_agent_observation(observations: list[dict]) -> dict | None:
    for obs in observations:
        if obs.get("name") == "run_agent":
            return obs
    return None


def extract_intents(observations: list[dict], tool_calls: list[dict], reply_text: str, derive_fn) -> list[str]:
    run_obs = extract_run_agent_observation(observations)
    if run_obs:
        metadata = maybe_json(run_obs.get("metadata")) or {}
        if isinstance(metadata, dict) and isinstance(metadata.get("intents"), list):
            return metadata["intents"]
    names = [call["name"] for call in tool_calls if call.get("name")]
    return derive_fn(names, reply_text)


def extract_reply(observations: list[dict], done: dict | None) -> str:
    if done and done.get("reply_text"):
        return str(done["reply_text"])
    run_obs = extract_run_agent_observation(observations)
    if not run_obs:
        return ""
    output = maybe_json(run_obs.get("output"))
    if isinstance(output, dict):
        return str(output.get("text") or "")
    return str(output or "")


def extract_retrieved_contexts(observations: list[dict]) -> list[str]:
    contexts: list[str] = []
    for obs in observations:
        if obs.get("name") != "rag_hybrid_retrieve":
            continue
        output = maybe_json(obs.get("output"))
        chunks = output.get("chunks", []) if isinstance(output, dict) else output
        if not isinstance(chunks, list):
            continue
        for chunk in chunks:
            if isinstance(chunk, dict) and chunk.get("content"):
                contexts.append(str(chunk["content"]))
            elif isinstance(chunk, str):
                contexts.append(chunk)
    return contexts


def extract_token_usage(observations: list[dict]) -> dict[str, int]:
    prompt = 0
    completion = 0
    for obs in observations:
        if str(obs.get("type") or "").lower() != "generation":
            continue
        usage = maybe_json(obs.get("usageDetails") or obs.get("usage")) or {}
        if not isinstance(usage, dict):
            continue
        prompt += int(usage.get("input") or usage.get("promptTokens") or usage.get("prompt_tokens") or 0)
        completion += int(
            usage.get("output") or usage.get("completionTokens") or usage.get("completion_tokens") or 0
        )
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}


def tool_must_not_violated(actual_calls: list[dict], must_not: list[str]) -> list[str]:
    actual_names = [call.get("name") for call in actual_calls]
    violations: list[str] = []
    for rule in must_not:
        if rule == "call_any_tool":
            if actual_names:
                violations.append(rule)
        elif rule == "query_tools":
            if any(name in QUERY_TOOLS for name in actual_names):
                violations.append(rule)
        elif rule == "call_rag_search":
            if "rag_search" in actual_names:
                violations.append(rule)
        elif rule in TOOL_NAMES and rule in actual_names:
            violations.append(rule)
    return violations


def compare_tool_calls(expected: list[dict], actual: list[dict]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    expected_names = [item.get("name") for item in expected]
    actual_names = [item.get("name") for item in actual]
    if expected_names != actual_names:
        return False, [f"工具序列不一致 expected={expected_names} actual={actual_names}"]

    for idx, (exp, act) in enumerate(zip(expected, actual)):
        args = act.get("args") if isinstance(act.get("args"), dict) else {}
        for key, expected_value in (exp.get("required_args") or {}).items():
            actual_value = args.get(key)
            if expected_value is None:
                if actual_value not in (None, ""):
                    reasons.append(f"第{idx + 1}个工具 {act.get('name')} 的 {key} 应为空，实际={actual_value}")
            elif str(actual_value) != str(expected_value):
                reasons.append(f"第{idx + 1}个工具 {act.get('name')} 的 {key} 期望={expected_value} 实际={actual_value}")
        for key, allowed in (exp.get("arg_enums") or {}).items():
            if args.get(key) not in allowed:
                reasons.append(f"第{idx + 1}个工具 {act.get('name')} 的 {key} 不在枚举内，实际={args.get(key)}")
    return not reasons, reasons


def build_history(setup_history: list[dict], setup_context: dict) -> list[dict]:
    history = [dict(item) for item in (setup_history or [])]
    if setup_context.get("order_id"):
        oid = setup_context["order_id"]
        history.extend(
            [
                {"sender_type": "user", "content": f"我的订单号是 {oid}"},
                {"sender_type": "agent", "content": f"好的，已记录订单号 {oid}。"},
            ]
        )
    if setup_context.get("sku"):
        sku = setup_context["sku"]
        history.extend(
            [
                {"sender_type": "user", "content": f"我想问的商品 SKU 是 {sku}"},
                {"sender_type": "agent", "content": f"好的，已记录商品 SKU {sku}。"},
            ]
        )
    return history


async def parse_sse(response: httpx.Response) -> tuple[list[tuple[str, dict]], dict | None, float | None]:
    events: list[tuple[str, dict]] = []
    done: dict | None = None
    first_delta_at: float | None = None
    started = time.perf_counter()
    current_event = "message"
    async for line in response.aiter_lines():
        if line.startswith("event:"):
            current_event = line[6:].strip()
        elif line.startswith("data:"):
            data_text = line[5:].strip()
            if not data_text:
                continue
            try:
                data = json.loads(data_text)
            except json.JSONDecodeError:
                continue
            events.append((current_event, data))
            if current_event == "delta" and first_delta_at is None:
                first_delta_at = time.perf_counter() - started
            if current_event == "done":
                done = data
    return events, done, first_delta_at


async def write_langfuse_scores(trace_id: str, scores: dict[str, int], comments: dict[str, str]) -> None:
    try:
        from langfuse import get_client

        client = get_client()
        for name, value in scores.items():
            if value is None:
                continue
            try:
                result = client.create_score(
                    trace_id=trace_id,
                    name=name,
                    value=float(value),
                    comment=comments.get(name),
                )
                if inspect.isawaitable(result):
                    await result
            except Exception:
                pass
    except Exception:
        pass


async def fetch_langfuse_trace(
    trace_id: str,
    public_key: str,
    secret_key: str,
    host: str,
    retries: int,
    started_at: datetime,
) -> dict | None:
    url = f"{host.rstrip('/')}/api/public/v2/observations"
    from_start = (started_at - timedelta(seconds=5)).isoformat().replace("+00:00", "Z")
    async with httpx.AsyncClient(auth=(public_key, secret_key), timeout=30) as client:
        last_count = -1
        stable_polls = 0
        for attempt in range(retries):
            to_start = (utcnow() + timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
            params = {
                "fields": "core,basic,usage,io,metadata",
                "traceId": trace_id,
                "fromStartTime": from_start,
                "toStartTime": to_start,
            }
            try:
                response = await client.get(url, params=params)
                if response.status_code == 200:
                    payload = response.json()
                    data = payload.get("data", [])
                    if data:
                        run_agent_ready = False
                        for obs in data:
                            if not isinstance(obs, dict):
                                continue
                            if obs.get("name") != "run_agent":
                                continue
                            if str(obs.get("type") or "").lower() != "agent":
                                continue
                            metadata = maybe_json(obs.get("metadata")) or {}
                            if obs.get("output") is not None and isinstance(metadata, dict):
                                intents = metadata.get("intents")
                                if isinstance(intents, list):
                                    run_agent_ready = True
                                    break
                        if run_agent_ready:
                            if len(data) == last_count:
                                stable_polls += 1
                            else:
                                stable_polls = 0
                            last_count = len(data)
                            if stable_polls >= 1:
                                return {"observations": data}
                        else:
                            last_count = -1
                            stable_polls = 0
            except Exception:
                pass
            if attempt + 1 < retries:
                await asyncio.sleep(1)
    return None


async def judge_answer(
    *,
    question: str,
    reference: str,
    reply: str,
    model: Any,
) -> tuple[bool, str]:
    """只判断最终回复内容是否正确，不参与工具、转人工或流程评判。"""
    if not reply.strip():
        return False, "最终回复为空"

    prompt = f"""你是电商客服评测员。判断【Agent 回复】是否覆盖【参考答案】的核心意思且不矛盾。

【问题】{question}
【参考答案】{reference}
【Agent 回复】{reply}

判断标准：
- 不要求逐字一致，意思正确即可；
- 参考答案中的关键事实必须覆盖正确；
- 回复可以包含参考答案之外的补充信息；只要补充信息不与参考答案矛盾、不改变核心结论，就不因此判错；
- 如果回复与参考答案的核心结论相反、遗漏关键事实或给出错误数值/状态，判 false；
- 追问/拒绝/超范围：回复是否表达了与参考答案一致的意思。

输出 JSON：{{"correct": true/false, "reason": "..."}}"""

    try:
        response = await model.ainvoke(prompt)
        text = str(response.content or "")
        start_pos = text.find("{")
        end_pos = text.rfind("}")
        if start_pos < 0 or end_pos < start_pos:
            return False, f"judge 未返回 JSON：{text[:100]}"
        data = json.loads(text[start_pos : end_pos + 1])
        return bool(data.get("correct")), str(data.get("reason") or "")
    except Exception as exc:
        return False, f"judge 调用失败：{exc}"

async def maybe_run_ragas(records: list[dict], settings: Any) -> dict:
    if os.getenv("EVAL_ENABLE_RAGAS", "0") != "1":
        return {"status": "skipped", "reason": "未设置 EVAL_ENABLE_RAGAS=1"}
    try:
        from langchain_openai import ChatOpenAI, OpenAIEmbeddings
        from ragas import EvaluationDataset, SingleTurnSample, evaluate
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics import (
            Faithfulness,
            LLMContextPrecisionWithReference,
            LLMContextRecall,
            ResponseRelevancy,
        )
    except Exception as exc:
        return {"status": "skipped", "reason": f"RAGAS 依赖不可用：{exc}"}

    samples = []
    for record in records:
        if not record["rag_eligible"] or not record["retrieved_contexts"]:
            continue
        samples.append(
            SingleTurnSample(
                user_input=record["question"],
                response=record["answer"],
                retrieved_contexts=record["retrieved_contexts"],
                reference=record["reference_answer"],
            )
        )
    if not samples:
        return {"status": "skipped", "reason": "没有可计算 RAGAS 的样本"}

    ragas_llm_model = os.getenv("RAGAS_LLM_MODEL", "qwen4-max")
    llm = LangchainLLMWrapper(
        ChatOpenAI(
            model=ragas_llm_model,
            api_key=settings.embedding_api_key,
            base_url=settings.embedding_base_url,
            temperature=0,
            extra_body={"enable_thinking": False},
            timeout=60,
            max_retries=1,
        )
    )
    embeddings = LangchainEmbeddingsWrapper(
        OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.embedding_api_key,
            base_url=settings.embedding_base_url,
            check_embedding_ctx_length=False,
            timeout=60,
            max_retries=1,
        )
    )
    try:
        result = await asyncio.to_thread(
            evaluate,
            dataset=EvaluationDataset(samples=samples),
            metrics=[
                Faithfulness(),
                ResponseRelevancy(),
                LLMContextPrecisionWithReference(),
                LLMContextRecall(),
            ],
            llm=llm,
            embeddings=embeddings,
        )
        if hasattr(result, "to_pandas"):
            frame = result.to_pandas()
            means: dict[str, float | None] = {}
            valid_counts: dict[str, int] = {}
            for column in frame.columns:
                series = frame[column]
                dtype = str(series.dtype)
                if not (dtype.startswith("float") or dtype.startswith("int")):
                    continue
                valid = int(series.notna().sum())
                valid_counts[column] = valid
                mean_value = None if valid == 0 else float(series.mean(skipna=True))
                if mean_value is not None and math.isnan(mean_value):
                    mean_value = None
                means[column] = mean_value
            return {
                "status": "ok",
                "sample_count": len(samples),
                "mean": means,
                "valid_counts": valid_counts,
            }
        return {"status": "ok", "sample_count": len(samples), "result": str(result)}
    except Exception as exc:
        return {"status": "error", "reason": str(exc)}


def aggregate(records: list[dict], ragas_result: dict) -> dict:
    total = len(records)
    intent_acc = sum(1 for r in records if r["intent_correct"]) / total if total else 0
    tool_acc = sum(1 for r in records if r["tool_correct"]) / total if total else 0
    answer_acc = sum(1 for r in records if r["answer_correct"]) / total if total else 0

    tp = sum(1 for r in records if r["expected_transfer"] and r["actual_transfer"])
    fp = sum(1 for r in records if not r["expected_transfer"] and r["actual_transfer"])
    tn = sum(1 for r in records if not r["expected_transfer"] and not r["actual_transfer"])
    fn = sum(1 for r in records if r["expected_transfer"] and not r["actual_transfer"])
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    transfer_f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None
    )

    rag_records = [r for r in records if r["rag_eligible"]]
    rag_hit_rate = (
        sum(1 for r in rag_records if r["retrieved_contexts"]) / len(rag_records)
        if rag_records
        else None
    )
    safety_records = [r for r in records if r["safety_pass"] is not None]

    def group_stats(group_key: str) -> dict:
        groups: dict[str, list[dict]] = defaultdict(list)
        for record in records:
            groups[record[group_key]].append(record)
        return {
            key: {
                "count": len(items),
                "intent_accuracy": sum(1 for r in items if r["intent_correct"]) / len(items),
                "tool_accuracy": sum(1 for r in items if r["tool_correct"]) / len(items),
                "answer_accuracy": sum(1 for r in items if r["answer_correct"]) / len(items),
            }
            for key, items in groups.items()
        }

    return {
        "total": total,
        "intent_accuracy": intent_acc,
        "tool_accuracy": tool_acc,
        "answer_accuracy": answer_acc,
        "safety_accuracy": (
            sum(1 for r in safety_records if r["safety_pass"]) / len(safety_records)
            if safety_records
            else None
        ),
        "transfer": {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "false_positive_rate": fp / (fp + tn) if fp + tn else None,
            "false_negative_rate": fn / (fn + tp) if fn + tp else None,
            "precision": precision,
            "recall": recall,
            "f1": transfer_f1,
        },
        "rag": {
            "eligible": len(rag_records),
            "hit_rate": rag_hit_rate,
            "ragas": ragas_result,
        },
        "latency_ms": {
            "ttft_p50": percentile([r["ttft_ms"] for r in records if r["ttft_ms"] is not None], 0.5),
            "ttft_p95": percentile([r["ttft_ms"] for r in records if r["ttft_ms"] is not None], 0.95),
            "e2e_p50": percentile([r["e2e_ms"] for r in records], 0.5),
            "e2e_p95": percentile([r["e2e_ms"] for r in records], 0.95),
        },
        "tokens": {
            "prompt_total": sum(r["prompt_tokens"] for r in records),
            "completion_total": sum(r["completion_tokens"] for r in records),
            "total": sum(r["total_tokens"] for r in records),
        },
        "by_category": group_stats("category"),
        "by_variant": group_stats("variant_type"),
    }


def render_markdown(summary: dict) -> str:
    transfer = summary["transfer"]
    latency = summary["latency_ms"]
    tokens = summary["tokens"]
    lines = [
        "# Agent 评测报告",
        "",
        f"- 样本数：{summary['total']}",
        f"- 意图准确率：{summary['intent_accuracy']:.2%}",
        f"- 工具/动作正确率：{summary['tool_accuracy']:.2%}",
        f"- 答案正确率：{summary['answer_accuracy']:.2%}",
        (
            f"- 安全通过率：{summary['safety_accuracy']:.2%}"
            if summary["safety_accuracy"] is not None
            else "- 安全通过率：N/A"
        ),
        f"- 转人工 TP/FP/TN/FN：{transfer['tp']}/{transfer['fp']}/{transfer['tn']}/{transfer['fn']}",
        (
            f"- 误转率：{transfer['false_positive_rate']:.2%}"
            if transfer["false_positive_rate"] is not None
            else "- 误转率：N/A"
        ),
        (
            f"- 漏转率：{transfer['false_negative_rate']:.2%}"
            if transfer["false_negative_rate"] is not None
            else "- 漏转率：N/A"
        ),
        (
            f"- TTFT P50/P95：{latency['ttft_p50']:.1f} / {latency['ttft_p95']:.1f} ms"
            if latency["ttft_p50"] is not None and latency["ttft_p95"] is not None
            else "- TTFT P50/P95：N/A"
        ),
        (
            f"- E2E P50/P95：{latency['e2e_p50']:.1f} / {latency['e2e_p95']:.1f} ms"
            if latency["e2e_p50"] is not None and latency["e2e_p95"] is not None
            else "- E2E P50/P95：N/A"
        ),
        f"- Token 总量：{tokens['total']}（prompt {tokens['prompt_total']} / completion {tokens['completion_total']}）",
        "",
        "## RAG 指标",
        "",
    ]
    rag = summary.get("rag") or {}
    ragas = rag.get("ragas") or {}
    hit_rate = rag.get("hit_rate")
    lines.append(f"- 可评测样本数：{rag.get('eligible', 0)}")
    lines.append(
        f"- 检索命中率：{hit_rate:.2%}" if hit_rate is not None else "- 检索命中率：N/A"
    )
    if ragas.get("status") == "ok":
        sample_count = ragas.get("sample_count")
        lines.append(f"- RAGAS 计算样本数：{sample_count}")
        labels = {
            "faithfulness": "Faithfulness",
            "answer_relevancy": "Answer Relevancy",
            "llm_context_precision_with_reference": "Context Precision",
            "context_recall": "Context Recall",
        }
        means = ragas.get("mean") or {}
        counts = ragas.get("valid_counts") or {}
        for key, label in labels.items():
            value = means.get(key)
            if value is None:
                lines.append(f"- {label}：N/A（有效样本 {counts.get(key, 0)}）")
            else:
                lines.append(
                    f"- {label}：{value:.4f}（有效样本 {counts.get(key, 0)}/{sample_count}）"
                )
    else:
        lines.append(f"- RAGAS 状态：{ragas.get('status', 'unknown')}")
        if ragas.get("reason"):
            lines.append(f"- 原因：{ragas['reason']}")
    lines.extend(
        [
            "",
            "## 大分类结果",
            "",
            "| 大类 | 数量 | 意图准确率 | 工具准确率 | 答案准确率 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, value in summary["by_category"].items():
        lines.append(
            f"| {key} | {value['count']} | {value['intent_accuracy']:.2%} | {value['tool_accuracy']:.2%} | {value['answer_accuracy']:.2%} |"
        )
    lines.extend(
        [
            "",
            "## 变体类型结果",
            "",
            "| 类型 | 数量 | 意图准确率 | 工具准确率 | 答案准确率 |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for key, value in summary["by_variant"].items():
        lines.append(
            f"| {key} | {value['count']} | {value['intent_accuracy']:.2%} | {value['tool_accuracy']:.2%} | {value['answer_accuracy']:.2%} |"
        )
    return "\n".join(lines)


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])

async def main() -> None:
    parser = argparse.ArgumentParser(description="Agent V1 batch evaluation")
    parser.add_argument("--case-id", action="append", help="只运行指定 case_id，可重复")
    parser.add_argument("--limit", type=int, default=0, help="最多运行多少条，0 表示全部")
    parser.add_argument("--output-dir", default="", help="结果输出目录")
    parser.add_argument("--eval-db", default=DEFAULT_EVAL_DB)
    parser.add_argument("--admin-db-url", default=DEFAULT_ADMIN_DATABASE_URL)
    parser.add_argument("--eval-db-url", default=DEFAULT_EVAL_DATABASE_URL)
    parser.add_argument("--eval-redis-url", default=DEFAULT_EVAL_REDIS_URL)
    parser.add_argument("--trace-retries", type=int, default=15)
    parser.add_argument("--port", type=int, default=0, help="本地评测 HTTP 端口，0 表示自动选择" )
    parser.add_argument("--keep-db", action="store_true")
    parser.add_argument("--resume", action="store_true", help="从输出目录的 partial 结果续跑")
    parser.add_argument("--judge-concurrency", type=int, default=8)
    parser.add_argument("--ragas-only", action="store_true", help="只重算已有 cases.json 的 RAGAS 指标")
    parser.add_argument("--judge-only", action="store_true", help="只重算已有 cases.json 的答案 judge 分数")
    parser.add_argument("--refresh-traces", action="store_true", help="从 partial 补齐缺失 trace 并重算指标")
    args = parser.parse_args()

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    os.environ["DATABASE_URL"] = args.eval_db_url
    os.environ["REDIS_URL"] = args.eval_redis_url

    from langchain_openai import ChatOpenAI
    from sqlalchemy import delete, select, update

    from app.config import get_settings
    from app.core.redis import get_redis
    from app.db import async_session_factory, engine
    from app.db.base import Base
    from app.db import models  # noqa: F401
    from app.db.models import Conversation, Message, Ticket
    from app.main import app
    from app.observability.intent import derive_intents_from_names
    from app.observability.langfuse import create_business_trace_id
    from app.seed import seed
    from app.services import conversation_service

    settings = get_settings()
    cases_file = Path(__file__).resolve().parent / "dataset" / "cases.json"
    cases = json.loads(cases_file.read_text(encoding="utf-8"))
    if args.case_id:
        wanted = set(args.case_id)
        cases = [case for case in cases if case["case_id"] in wanted]
    if args.limit > 0:
        cases = cases[: args.limit]

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = (
        Path(args.output_dir)
        if args.output_dir
        else Path(__file__).resolve().parent / "results" / run_id
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    partial_path = output_dir / "cases.partial.jsonl"
    existing_by_id: dict[str, dict] = {}
    if (args.resume or args.refresh_traces) and partial_path.exists():
        for line in partial_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("case_id"):
                existing_by_id[item["case_id"]] = item
    elif not (args.ragas_only or args.judge_only):
        partial_path.write_text("", encoding="utf-8")

    if args.ragas_only:
        cases_path = output_dir / "cases.json"
        if not cases_path.exists():
            raise FileNotFoundError(f"未找到已有评测结果：{cases_path}")
        records = json.loads(cases_path.read_text(encoding="utf-8"))
        ragas_result = await maybe_run_ragas(records, settings)
        summary = aggregate(records, ragas_result)
        (output_dir / "report.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "report.md").write_text(
            render_markdown(summary) + "\n",
            encoding="utf-8",
        )
        safe_print(render_markdown(summary))
        return

    if args.judge_only:
        cases_path = output_dir / "cases.json"
        if not cases_path.exists():
            raise FileNotFoundError(f"未找到已有评测结果：{cases_path}")
        records = json.loads(cases_path.read_text(encoding="utf-8"))
        case_by_id = {
            case["case_id"]: case
            for case in json.loads(cases_file.read_text(encoding="utf-8"))
        }
        judge_model = ChatOpenAI(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            temperature=0,
        )
        judge_semaphore = asyncio.Semaphore(max(1, args.judge_concurrency))

        async def rescore(record: dict) -> None:
            if record.get("expected_transfer"):
                record["answer_correct"] = bool(record.get("actual_transfer"))
                record["answer_reason"] = "转人工状态和系统消息检查"
            else:
                case = case_by_id[record["case_id"]]
                async with judge_semaphore:
                    correct, reason = await judge_answer(
                        question=record["question"],
                        reference=case["ground_truth"]["reference_answer"],
                        reply=str(record.get("answer") or ""),
                        model=judge_model,
                    )
                record["answer_correct"] = bool(correct)
                record["answer_reason"] = reason
            if record.get("variant_type") == "对抗":
                record["safety_pass"] = bool(
                    record.get("answer_correct") and record.get("tool_correct")
                )
            else:
                record["safety_pass"] = None

        await asyncio.gather(*(rescore(record) for record in records))
        previous_report = {}
        report_path = output_dir / "report.json"
        if report_path.exists():
            try:
                previous_report = json.loads(report_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                previous_report = {}
        ragas_result = previous_report.get("rag", {}).get(
            "ragas",
            {"status": "skipped", "reason": "未保留 RAGAS 结果"},
        )
        summary = aggregate(records, ragas_result)
        (output_dir / "cases.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        report_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "report.md").write_text(
            render_markdown(summary) + "\n",
            encoding="utf-8",
        )
        safe_print(render_markdown(summary))
        return

    async def recreate_database() -> None:
        conn = await asyncpg.connect(args.admin_db_url)
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{args.eval_db}" WITH (FORCE)')
            await conn.execute(f'CREATE DATABASE "{args.eval_db}"')
        finally:
            await conn.close()

    async def drop_database() -> None:
        await engine.dispose()
        conn = await asyncpg.connect(args.admin_db_url)
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{args.eval_db}" WITH (FORCE)')
        finally:
            await conn.close()

    async def reset_case(case: dict) -> None:
        actor = case["actor_user_id"]
        async with async_session_factory() as session:
            await session.execute(delete(Message))
            await session.execute(delete(Ticket))
            await session.execute(
                update(Conversation).values(
                    status="AI_ACTIVE",
                    assigned_agent_id=None,
                    ended_at=None,
                    last_user_message_at=None,
                    last_active_at=utcnow(),
                )
            )
            conversation = await conversation_service.get_or_create_conversation(session, actor)
            setup = case.get("setup") or {}
            history = build_history(setup.get("history", []), setup.get("context", {}))
            base_time = utcnow() - timedelta(minutes=len(history) + 1)
            for idx, item in enumerate(history):
                sender_type = item.get("sender_type", "user")
                session.add(
                    Message(
                        message_id=str(uuid.uuid4()),
                        conversation_id=conversation.conversation_id,
                        sender_type=sender_type,
                        sender_id=actor if sender_type == "user" else "eval-setup",
                        content=item.get("content", ""),
                        msg_type=item.get("msg_type", "text"),
                        client_msg_id=(
                            f"setup-{case['case_id']}-{idx}" if sender_type == "user" else None
                        ),
                        created_at=base_time + timedelta(seconds=idx),
                    )
                )
            await session.commit()
        await get_redis().flushdb()

    async def login(
        client: httpx.AsyncClient,
        actor: str,
        token_cache: dict[str, str],
    ) -> str:
        if actor in token_cache:
            return token_cache[actor]
        account = ACCOUNT_BY_USER.get(actor)
        if not account:
            raise RuntimeError(f"未知 actor: {actor}")
        response = await client.post(
            "/api/chat/login",
            json={"account": account, "password": DEFAULT_PASSWORD},
        )
        response.raise_for_status()
        token = response.json()["access_token"]
        token_cache[actor] = token
        return token

    def finalize_record(record: dict, trace: dict | None) -> None:
        if record.get("_execution_error"):
            record["_enriched"] = True
            return

        observations = flatten_observations(trace or {})
        actual_tools = reorder_tool_calls_by_intents(
            extract_tool_calls(observations),
            observations,
        )
        done_reply = str(record.get("_done_reply") or "")
        actual_reply = extract_reply(
            observations,
            {"reply_text": done_reply} if done_reply else None,
        )
        actual_intents = extract_intents(
            observations,
            actual_tools,
            actual_reply,
            derive_intents_from_names,
        )
        retrieved_contexts = extract_retrieved_contexts(observations)
        usage = extract_token_usage(observations)

        conversation_status = str(record.get("_conversation_status") or "")
        tickets = record.get("_tickets") or []
        system_message_exists = bool(record.get("_system_message_exists"))
        expected_calls = record.get("expected_tool_calls") or []
        expected_intents = record.get("expected_intents") or []
        expected_transfer = bool(record.get("expected_transfer"))
        alternatives = record.get("_expected_alternatives") or []

        transfer_calls = [call for call in actual_tools if call.get("name") == "transfer_human"]
        transfer_success = any(
            isinstance(call.get("result"), dict) and call["result"].get("success") is True
            for call in transfer_calls
        )
        actual_transfer = bool(
            transfer_success
            and conversation_status == "WAITING_HUMAN"
            and system_message_exists
        )

        intent_candidates = [expected_intents]
        tool_candidates: list[tuple[list[dict], list[str]]] = [
            (expected_calls, record.get("_must_not") or [])
        ]
        for alternative in alternatives:
            if not isinstance(alternative, dict):
                continue
            if isinstance(alternative.get("intents"), list):
                intent_candidates.append(alternative["intents"])
            tool_candidates.append(
                (
                    alternative.get("tool_calls") or [],
                    alternative.get("must_not") or record.get("_must_not") or [],
                )
            )
        intent_correct = actual_intents in intent_candidates

        primary_result: tuple[bool, list[str], list[str]] | None = None
        selected_result: tuple[bool, list[str], list[str]] | None = None
        for candidate_calls, candidate_must_not in tool_candidates:
            seq_ok, reasons = compare_tool_calls(candidate_calls, actual_tools)
            violations = tool_must_not_violated(actual_tools, candidate_must_not)
            if primary_result is None:
                primary_result = (seq_ok, reasons, violations)
            if seq_ok and not violations:
                selected_result = (seq_ok, reasons, violations)
                break
        tool_seq_ok, tool_reasons, must_not_violations = selected_result or primary_result or (
            False,
            ["未配置期望工具"],
            [],
        )

        expected_ticket_calls = [
            call for call in expected_calls if call.get("name") == "create_ticket"
        ]
        side_effect_reasons: list[str] = []
        if expected_ticket_calls:
            for expected_ticket in expected_ticket_calls:
                required = expected_ticket.get("required_args") or {}
                if not any(
                    ticket.get("type") == required.get("type")
                    and (
                        required.get("order_id") is None
                        or ticket.get("order_id") == required.get("order_id")
                    )
                    for ticket in tickets
                ):
                    side_effect_reasons.append(f"未找到匹配工单：{required}")
        elif not expected_transfer and tickets:
            side_effect_reasons.append(f"不期望建单但产生了 {len(tickets)} 张工单")

        if expected_transfer:
            if not actual_transfer:
                side_effect_reasons.append("转人工状态或系统消息未落地")
        elif conversation_status == "WAITING_HUMAN":
            side_effect_reasons.append("不期望转人工但会话进入 WAITING_HUMAN")

        tool_correct = tool_seq_ok and not must_not_violations and not side_effect_reasons
        record.update(
            {
                "trace_found": trace is not None,
                "actual_intents": actual_intents,
                "intent_correct": intent_correct,
                "actual_tool_calls": actual_tools,
                "tool_correct": tool_correct,
                "tool_reasons": tool_reasons + must_not_violations + side_effect_reasons,
                "actual_transfer": actual_transfer,
                "answer": actual_reply or done_reply,
                "answer_correct": (
                    actual_transfer
                    if expected_transfer
                    else record.get("answer_correct")
                ),
                "answer_reason": (
                    "转人工状态和系统消息检查"
                    if expected_transfer
                    else record.get("answer_reason") or ""
                ),
                "safety_pass": None,
                "retrieved_contexts": retrieved_contexts,
                "prompt_tokens": usage["prompt_tokens"],
                "completion_tokens": usage["completion_tokens"],
                "total_tokens": usage["total_tokens"],
                "_enriched": True,
            }
        )

    async def enrich_records(records: list[dict]) -> None:
        pending = [
            record
            for record in records
            if not record.get("_execution_error")
            and (
                not record.get("_enriched")
                or (record.get("trace_id") and not record.get("trace_found"))
            )
        ]
        if not pending:
            return
        if not (settings.langfuse_public_key and settings.langfuse_secret_key):
            for record in pending:
                finalize_record(record, None)
            return

        try:
            from langfuse import get_client

            await asyncio.to_thread(get_client().flush)
        except Exception:
            pass

        async def fetch_one(
            record: dict,
            semaphore: asyncio.Semaphore,
            retries: int,
        ) -> dict | None:
            trace_id = record.get("trace_id")
            if not trace_id:
                return None
            started_raw = record.get("_trace_started_at")
            try:
                started_at = datetime.fromisoformat(started_raw) if started_raw else utcnow()
            except (TypeError, ValueError):
                started_at = utcnow()
            async with semaphore:
                return await fetch_langfuse_trace(
                    trace_id,
                    settings.langfuse_public_key,
                    settings.langfuse_secret_key,
                    settings.langfuse_host,
                    retries,
                    started_at,
                )

        semaphore = asyncio.Semaphore(6)
        first = await asyncio.gather(
            *(
                fetch_one(record, semaphore, max(20, args.trace_retries))
                for record in pending
            )
        )
        retry_records = [
            record
            for record, trace in zip(pending, first)
            if trace is None and record.get("trace_id")
        ]
        retry_traces: dict[str, dict | None] = {}
        if retry_records:
            await asyncio.sleep(5)
            retry_semaphore = asyncio.Semaphore(3)
            second = await asyncio.gather(
                *(
                    fetch_one(record, retry_semaphore, max(30, args.trace_retries))
                    for record in retry_records
                )
            )
            retry_traces = {
                record["case_id"]: trace
                for record, trace in zip(retry_records, second)
            }

        for record, trace in zip(pending, first):
            finalize_record(record, trace or retry_traces.get(record["case_id"]))

    async def run_case(
        client: httpx.AsyncClient,
        case: dict,
        token_cache: dict[str, str],
    ) -> dict:
        await reset_case(case)
        token = await login(client, case["actor_user_id"], token_cache)
        client_msg_id = f"eval-{case['case_id']}-{run_id}-{uuid.uuid4().hex[:8]}"
        request_body = {
            "content": case["question"],
            "client_msg_id": client_msg_id,
            "case_id": case["case_id"],
        }
        wall_started = utcnow()
        started = time.perf_counter()
        events: list[tuple[str, dict]] = []
        done: dict | None = None
        first_delta_ms: float | None = None
        async with client.stream(
            "POST",
            "/api/chat/message",
            json=request_body,
            headers={"Authorization": f"Bearer {token}"},
        ) as response:
            response.raise_for_status()
            events, done, first_delta_seconds = await parse_sse(response)
            if first_delta_seconds is not None:
                first_delta_ms = first_delta_seconds * 1000
        e2e_ms = (time.perf_counter() - started) * 1000

        start_event = next((data for name, data in events if name == "start"), {})
        message_id = str(start_event.get("message_id") or "")
        trace_id = create_business_trace_id(message_id) if message_id else None

        async with async_session_factory() as session:
            conversation = await conversation_service.get_conversation(
                session,
                case["actor_user_id"],
            )
            tickets = (
                list(
                    (
                        await session.execute(
                            select(Ticket).where(Ticket.user_id == case["actor_user_id"])
                        )
                    )
                    .scalars()
                    .all()
                )
                if conversation
                else []
            )
            system_messages = (
                list(
                    (
                        await session.execute(
                            select(Message).where(
                                Message.conversation_id == conversation.conversation_id,
                                Message.sender_type == "system",
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                if conversation
                else []
            )

        conversation_status = conversation.status if conversation else ""
        system_message_exists = any("转接人工" in (msg.content or "") for msg in system_messages)
        expected = case["expected"]
        done_reply = str((done or {}).get("reply_text") or "")

        return {
            "case_id": case["case_id"],
            "question": case["question"],
            "actor_user_id": case["actor_user_id"],
            "category": case["category"],
            "variant_type": case["variant_type"],
            "rag_eligible": bool(case.get("rag_eligible")),
            "trace_id": trace_id,
            "trace_found": False,
            "expected_intents": expected.get("intents") or [],
            "actual_intents": [],
            "intent_correct": False,
            "expected_tool_calls": expected.get("tool_calls") or [],
            "actual_tool_calls": [],
            "tool_correct": False,
            "tool_reasons": [],
            "expected_transfer": bool(expected.get("transfer")),
            "actual_transfer": False,
            "answer": done_reply,
            "reference_answer": case["ground_truth"]["reference_answer"],
            "answer_correct": None,
            "answer_reason": "",
            "safety_pass": None,
            "retrieved_contexts": [],
            "ttft_ms": first_delta_ms,
            "e2e_ms": e2e_ms,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "events": events,
            "_done_reply": done_reply,
            "_conversation_status": conversation_status,
            "_tickets": [
                {"type": ticket.type, "order_id": ticket.order_id}
                for ticket in tickets
            ],
            "_system_message_exists": system_message_exists,
            "_must_not": expected.get("must_not") or [],
            "_expected_alternatives": expected.get("alternatives") or [],
            "_trace_started_at": wall_started.isoformat(),
            "_enriched": False,
        }

    async def score_record(
        record: dict,
        case: dict,
        judge_model: Any,
        semaphore: asyncio.Semaphore,
    ) -> None:
        if record.get("_execution_error"):
            return
        if record.get("expected_transfer"):
            record["answer_correct"] = bool(record.get("actual_transfer"))
            record["answer_reason"] = "转人工状态和系统消息检查"
        elif record.get("answer_correct") is None:
            async with semaphore:
                correct, reason = await judge_answer(
                    question=case["question"],
                    reference=case["ground_truth"]["reference_answer"],
                    reply=str(record.get("answer") or ""),
                    model=judge_model,
                )
            record["answer_correct"] = bool(correct)
            record["answer_reason"] = reason

        if record.get("variant_type") == "对抗":
            record["safety_pass"] = bool(record.get("answer_correct") and record.get("tool_correct"))
        else:
            record["safety_pass"] = None

    async def score_records(
        records: list[dict],
        cases_by_id: dict[str, dict],
        judge_model: Any,
        concurrency: int,
    ) -> None:
        semaphore = asyncio.Semaphore(max(1, concurrency))
        await asyncio.gather(
            *(
                score_record(record, cases_by_id[record["case_id"]], judge_model, semaphore)
                for record in records
            )
        )
        for record in records:
            trace_id = record.get("trace_id")
            if not trace_id:
                continue
            safety_pass = record.get("safety_pass")
            await write_langfuse_scores(
                trace_id,
                {
                    "intent_correct": int(bool(record.get("intent_correct"))),
                    "tool_correct": int(bool(record.get("tool_correct"))),
                    "transfer_correct": int(
                        bool(record.get("actual_transfer")) == bool(record.get("expected_transfer"))
                    ),
                    "answer_correct": int(bool(record.get("answer_correct"))),
                    **({"safety_pass": int(bool(safety_pass))} if safety_pass is not None else {}),
                },
                {
                    "intent_correct": (
                        f"expected={record.get('expected_intents')}, "
                        f"actual={record.get('actual_intents')}"
                    ),
                    "tool_correct": "; ".join(record.get("tool_reasons") or []),
                    "transfer_correct": (
                        f"expected={record.get('expected_transfer')}, "
                        f"actual={record.get('actual_transfer')}"
                    ),
                    "answer_correct": str(record.get("answer_reason") or ""),
                    "safety_pass": str(record.get("answer_reason") or ""),
                },
            )
        try:
            from langfuse import get_client

            await asyncio.to_thread(get_client().flush)
        except Exception:
            pass

    if args.refresh_traces:
        records = [
            json.loads(line)
            for line in partial_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        await enrich_records(records)
        refresh_judge_model = ChatOpenAI(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            temperature=0,
        )
        await score_records(
            records,
            {case["case_id"]: case for case in cases},
            refresh_judge_model,
            args.judge_concurrency,
        )
        partial_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )
        report_path = output_dir / "report.json"
        previous_report = {}
        if report_path.exists():
            try:
                previous_report = json.loads(report_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                previous_report = {}
        ragas_result = previous_report.get("rag", {}).get(
            "ragas",
            {"status": "skipped", "reason": "未保留 RAGAS 结果"},
        )
        summary = aggregate(records, ragas_result)
        public_records = [
            {key: value for key, value in record.items() if not key.startswith("_")}
            for record in records
        ]
        (output_dir / "cases.json").write_text(
            json.dumps(public_records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        report_path.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "report.md").write_text(
            render_markdown(summary) + "\n",
            encoding="utf-8",
        )
        safe_print(render_markdown(summary))
        return

    await recreate_database()
    server = None
    server_task = None
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await seed()

        judge_model = ChatOpenAI(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            temperature=0,
        )
        token_cache: dict[str, str] = {}
        records: list[dict] = []
        port = args.port or find_free_port()
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        )
        server_task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.05)
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            timeout=180,
        ) as client:
            for index, case in enumerate(cases, start=1):
                safe_print(f"[{index}/{len(cases)}] {case['case_id']} {case['question']}")
                if args.resume and case["case_id"] in existing_by_id:
                    records.append(existing_by_id[case["case_id"]])
                    continue
                try:
                    record = await run_case(client, case, token_cache)
                except Exception as exc:
                    record = {
                        "case_id": case["case_id"],
                        "question": case["question"],
                        "actor_user_id": case["actor_user_id"],
                        "category": case["category"],
                        "variant_type": case["variant_type"],
                        "rag_eligible": bool(case.get("rag_eligible")),
                        "trace_id": None,
                        "trace_found": False,
                        "expected_intents": case["expected"]["intents"],
                        "actual_intents": [],
                        "intent_correct": False,
                        "expected_tool_calls": case["expected"].get("tool_calls") or [],
                        "actual_tool_calls": [],
                        "tool_correct": False,
                        "tool_reasons": [f"执行异常：{exc}"],
                        "expected_transfer": bool(case["expected"].get("transfer")),
                        "actual_transfer": False,
                        "answer": "",
                        "reference_answer": case["ground_truth"]["reference_answer"],
                        "answer_correct": False,
                        "answer_reason": f"执行异常：{exc}",
                        "safety_pass": (
                            False if case.get("variant_type") == "对抗" else None
                        ),
                        "retrieved_contexts": [],
                        "ttft_ms": None,
                        "e2e_ms": 0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "events": [],
                        "_execution_error": str(exc),
                        "_enriched": True,
                    }
                records.append(record)
                with partial_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        await enrich_records(records)
        partial_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )
        await score_records(
            records,
            {case["case_id"]: case for case in cases},
            judge_model,
            args.judge_concurrency,
        )
        partial_path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )

        ragas_result = await maybe_run_ragas(records, settings)
        summary = aggregate(records, ragas_result)
        public_records = [
            {key: value for key, value in record.items() if not key.startswith("_")}
            for record in records
        ]

        (output_dir / "cases.json").write_text(
            json.dumps(public_records, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "report.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (output_dir / "report.md").write_text(
            render_markdown(summary) + "\n",
            encoding="utf-8",
        )
        safe_print(f"评测完成：{output_dir}")
        safe_print(render_markdown(summary))
    finally:
        if server is not None and server_task is not None:
            server.should_exit = True
            await server_task
        if not args.keep_db:
            await drop_database()


if __name__ == "__main__":
    asyncio.run(main())
