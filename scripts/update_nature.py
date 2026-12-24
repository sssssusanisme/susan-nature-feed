#!/usr/bin/env python3
"""Generate one verified nature note and matching transparent sticker every 48 hours."""
from __future__ import annotations

import base64
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
FEED_DIR = ROOT / "feed"
LATEST = FEED_DIR / "latest.json"
HISTORY = FEED_DIR / "history.json"
ARCHIVE = FEED_DIR / "archive"
TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-6.3-astra")
IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare")
API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
FORCE = os.getenv("FORCE_UPDATE", "false").lower() in {"1", "true", "yes"}
SGT = timezone(timedelta(hours=8))

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "category": {"type": "string"},
        "emoji": {"type": "string"},
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "surprise": {"type": "string"},
        "source_name": {"type": "string"},
        "source_url": {"type": "string"},
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "publisher": {"type": "string"},
                    "url": {"type": "string"},
                },
                "required": ["title", "publisher", "url"],
            },
        },
        "image_prompt": {"type": "string"},
    },
    "required": [
        "category", "emoji", "title", "summary", "surprise", "source_name",
        "source_url", "sources", "image_prompt"
    ],
}


def load_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback


def is_due() -> bool:
    if FORCE:
        return True
    current = load_json(LATEST, {})
    stamp = current.get("created_at") or current.get("published_at")
    if not stamp:
        return True
    try:
        previous = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if previous.tzinfo is None:
            previous = previous.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - previous.astimezone(timezone.utc) >= timedelta(hours=48)
    except ValueError:
        return True


def extract_output_text(response_json: dict) -> str:
    parts = []
    for item in response_json.get("output", []):
        if item.get("type") == "message":
            for part in item.get("content", []):
                if part.get("type") == "output_text" and part.get("text"):
                    parts.append(part["text"])
    if not parts:
        raise RuntimeError("Responses API 没有返回可读取的科普内容。")
    return "\n".join(parts).strip()


def valid_https_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return parsed.scheme == "https" and bool(parsed.netloc)
    except Exception:
        return False


def create_fact(history: list[dict]) -> dict:
    recent = history[-24:]
    recent_text = "\n".join(
        f"- {item.get('category', '')}｜{item.get('title', '')}" for item in recent
    ) or "（暂无历史记录）"
    system_prompt = (
        "你是一位严谨、生动的自然科学编辑。必须先通过联网检索核实事实，不要凭记忆编造。"
        "优先使用大学、科研机构、自然博物馆、国家公园、自然保护组织、政府科学机构等一手或权威来源。"
        "正文用简体中文，准确、好懂、有画面感，不夸张，不把推测写成事实。"
    )
    user_prompt = f"""
请为 Susan 的自然收藏角制作一则新的全球自然小知识。

选题范围：动物、植物、菌物、海洋、生态系统、自然地理、自然现象。尽量轮换主题，优先少见、惊喜、容易理解的发现。
最近已用过的主题，请避免重复：
{recent_text}

要求：
1. 必须使用 web_search 检索并交叉核对至少两个可靠来源；主来源 source_url 必须是可直接打开的 https 链接。
2. 标题约 12–24 个汉字；summary 约 80–150 个汉字；surprise 是额外、具体的小细节，约 20–60 个汉字。
3. sources 至少给出 2 个不同的来源，每项写准确标题、发布机构和直接网址。不要把搜索结果页当来源。
4. image_prompt 写成适用于透明背景 PNG 的单主体手绘贴纸提示词：一只动物、一株植物、一朵菌物或一个自然主体；独立完整、居中、四周留白；柔和蜡笔/彩铅手绘质感，奶油色、苔绿色、暖灰等低饱和色；轻微纸张颗粒；不含文字、标志、水印、背景场景、边框、拼贴或多个主体。主体必须与科普主题吻合。
5. emoji 写一个最贴切的单个 emoji；category 用“主题 / 地点或生态环境”的格式。
6. 只返回符合 JSON Schema 的内容，不要附加 Markdown 或代码围栏。
"""
    payload = {
        "model": TEXT_MODEL,
        "tools": [{"type": "web_search"}],
        "tool_choice": "required",
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
            {"role": "user", "content": [{"type": "input_text", "text": user_prompt}]},
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "susan_nature_note",
                "strict": True,
                "schema": SCHEMA,
            }
        },
    }
    response = requests.post(
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json=payload,
        timeout=300,
    )
    if not response.ok:
        raise RuntimeError(f"自然科普生成失败：HTTP {response.status_code} {response.text[:1000]}")
    text = extract_output_text(response.json())
    try:
        fact = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"模型返回内容不是有效 JSON：{text[:800]}") from exc

    if not fact.get("title") or not fact.get("summary"):
        raise RuntimeError("生成内容缺少标题或正文。")
    if not valid_https_url(fact.get("source_url", "")):
        raise RuntimeError("主来源不是有效的 HTTPS 链接。")

    sources = []
    seen = set()
    for item in fact.get("sources", []):
        url = item.get("url", "")
        if valid_https_url(url) and url not in seen:
            seen.add(url)
            sources.append(item)
    if fact["source_url"] not in seen:
        sources.insert(0, {
            "title": fact.get("title", "自然科普资料"),
            "publisher": fact.get("source_name", "资料来源"),
            "url": fact["source_url"],
        })
    if len(sources) < 2:
        raise RuntimeError("检索结果不足两个不同的有效来源，停止发布。")
    fact["sources"] = sources[:4]
    return fact


def create_sticker(prompt: str, destination: Path) -> None:
    final_prompt = (
        "Create one standalone hand-drawn nature sticker, matching a gentle colored-pencil and wax-crayon illustration. "
        "Use soft natural pastel colors, subtle paper grain, a warm and charming editorial children's-book feel. "
        "One single subject only, fully visible, centered, isolated, with generous transparent space around it. "
        "No text, no logo, no watermark, no frame, no collage, no scenery, no floor or cast shadow. "
        "Transparent background required. Subject description: " + prompt
    )
    response = requests.post(
        "https://api.openai.com/v1/images/generations",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": IMAGE_MODEL,
            "prompt": final_prompt,
            "size": "1024x1024",
            "quality": "medium",
            "background": "transparent",
            "output_format": "png",
            "n": 1,
        },
        timeout=300,
    )
    if not response.ok:
        raise RuntimeError(f"手绘贴纸生成失败：HTTP {response.status_code} {response.text[:1000]}")
    data = response.json().get("data") or []
    encoded = data[0].get("b64_json") if data else None
    if not encoded:
        raise RuntimeError("图片 API 没有返回 PNG 图像数据。")
    destination.write_bytes(base64.b64decode(encoded))


def main() -> int:
    FEED_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    if not is_due():
        print("距离上一期尚未满 48 小时，跳过本次检查。")
        return 0
    if not API_KEY:
        print("缺少 OPENAI_API_KEY。请在 GitHub 仓库 Actions Secrets 中配置。", file=sys.stderr)
        return 2

    history_data = load_json(HISTORY, {"items": []})
    history = history_data.get("items", []) if isinstance(history_data, dict) else []
    fact = create_fact(history)

    now = datetime.now(SGT)
    stamp = now.strftime("%Y%m%dT%H%M%S%z")
    sticker_name = f"sticker_{stamp}.png"
    sticker_path = FEED_DIR / sticker_name
    create_sticker(fact["image_prompt"], sticker_path)

    record = {
        "version": 1,
        "id": stamp,
        "created_at": now.isoformat(timespec="seconds"),
        "display_days": 2,
        "category": fact["category"],
        "emoji": fact["emoji"],
        "title": fact["title"],
        "summary": fact["summary"],
        "surprise": fact["surprise"],
        "source_name": fact["source_name"],
        "source_url": fact["source_url"],
        "sources": fact["sources"],
        "sticker_url": sticker_name,
        "image_prompt": fact["image_prompt"],
    }
    LATEST.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ARCHIVE / f"{stamp}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    history.append({
        "created_at": record["created_at"],
        "category": fact["category"],
        "title": fact["title"],
    })
    HISTORY.write_text(
        json.dumps({"version": 1, "items": history[-36:]}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"已更新：{fact['title']}；贴纸：feed/{sticker_name}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
