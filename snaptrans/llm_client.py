"""OpenAI 兼容视觉大模型流式客户端 (基于 httpx SSE)."""

from __future__ import annotations

import base64
import json
import threading
from typing import Callable, Optional, Tuple

import httpx

from .config import AppConfig, get_prompts


def normalize_chat_url(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if not url:
        raise ValueError("请先在设置中填写 API Base URL")
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def _build_headers(cfg: AppConfig) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    key = cfg.api_key.strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    elif "localhost" in cfg.base_url or "127.0.0.1" in cfg.base_url:
        headers["Authorization"] = "Bearer ollama"
    return headers


def _build_client(cfg: AppConfig, timeout_sec: Optional[float] = None) -> httpx.Client:
    proxy = cfg.proxy.strip() or None
    t = timeout_sec if timeout_sec is not None else float(cfg.timeout_sec)
    is_local = "localhost" in cfg.base_url or "127.0.0.1" in cfg.base_url
    # 若显式填写代理则按代理走；若是本地 Ollama 则跳过系统代理避免被 Clash/VPN 拦截；否则继承系统代理
    if proxy:
        return httpx.Client(
            timeout=httpx.Timeout(connect=15.0, read=t, write=30.0, pool=15.0),
            proxy=proxy,
            trust_env=False,
            follow_redirects=True,
        )
    return httpx.Client(
        timeout=httpx.Timeout(connect=15.0, read=t, write=30.0, pool=15.0),
        trust_env=not is_local,
        follow_redirects=True,
    )


def _format_http_error(status_code: int, body_text: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body_text)
        err = parsed.get("error")
        if isinstance(err, dict):
            detail = err.get("message") or str(err)
        elif isinstance(err, str):
            detail = err
        elif "message" in parsed:
            detail = str(parsed["message"])
    except Exception:
        detail = body_text[:280].strip()

    if status_code == 401:
        hint = "API Key 无效或未授权，请检查设置中的 API Key。"
    elif status_code == 403:
        hint = "无权限访问该接口或模型（可能是余额不足、地区受限或未开通模型权限）。"
    elif status_code == 404:
        hint = "接口地址或模型名称不存在，请检查 Base URL 与模型名。"
    elif status_code == 429:
        hint = "请求频率过高或额度已用完（429），请稍后重试。"
    elif status_code == 400:
        hint = "请求参数被拒绝（请确认所选模型支持视觉/图片输入）。"
    elif status_code >= 500:
        hint = f"大模型服务端暂时异常（HTTP {status_code}），请稍后重试。"
    else:
        hint = f"接口请求失败（HTTP {status_code}）。"

    return f"{hint}\n\n详细信息：{detail}" if detail else hint


def stream_vision_translate(
    cfg: AppConfig,
    image_png_bytes: bytes,
    mode: str,
    on_chunk: Callable[[str], None],
    on_status: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """流式调用视觉大模型翻译图片，返回完整译文；支持随时取消."""
    url = normalize_chat_url(cfg.base_url)
    sys_prompt, user_prompt = get_prompts(mode, cfg.style, cfg.custom_prompt)
    b64 = base64.b64encode(image_png_bytes).decode("ascii")

    payload = {
        "model": cfg.model.strip(),
        "stream": True,
        "temperature": cfg.temperature,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{b64}",
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
    }

    full_parts: list[str] = []
    saw_reasoning = False

    try:
        with _build_client(cfg) as client:
            with client.stream(
                "POST", url, headers=_build_headers(cfg), json=payload
            ) as resp:
                if resp.status_code >= 400:
                    body = resp.read().decode("utf-8", errors="replace")
                    raise RuntimeError(_format_http_error(resp.status_code, body))

                content_type = resp.headers.get("content-type", "").lower()
                # 少数兼容接口即便传 stream=True 也可能直接返回 JSON
                if "application/json" in content_type:
                    raw_json = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(raw_json)
                    text = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content", "")
                    )
                    if text:
                        full_parts.append(text)
                        on_chunk(text)
                    return "".join(full_parts)

                for line in resp.iter_lines():
                    if cancel_event and cancel_event.is_set():
                        return "".join(full_parts)
                    if not line:
                        continue
                    stripped = line.strip()
                    if not stripped.startswith("data:"):
                        continue
                    data_str = stripped[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        break
                    try:
                        chunk_obj = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    choices = chunk_obj.get("choices")
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}

                    # 若模型处于思考阶段，友好提示状态，不刷屏占用弹窗空间
                    reasoning = delta.get("reasoning_content")
                    if reasoning and not full_parts and not saw_reasoning:
                        saw_reasoning = True
                        if on_status:
                            on_status("模型深度思考中…")

                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        full_parts.append(content)
                        on_chunk(content)
                    elif isinstance(content, list):
                        for item in content:
                            if isinstance(item, dict) and item.get("type") == "text":
                                piece = item.get("text", "")
                                if piece:
                                    full_parts.append(piece)
                                    on_chunk(piece)

    except httpx.ConnectError as exc:
        if "localhost" in url or "127.0.0.1" in url:
            raise RuntimeError(
                f"无法连接到本地服务（{url}），请确认 Ollama 等本地模型服务已启动。"
            ) from exc
        raise RuntimeError(
            f"网络连接失败，无法访问 {url}。若访问海外 API，请检查网络或在设置中配置代理。\n\n详情：{exc}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise RuntimeError(
            f"大模型响应超时（>{cfg.timeout_sec}秒），请稍后重试或更换响应更快的模型。"
        ) from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"网络请求异常：{exc}") from exc

    result = "".join(full_parts).strip()
    if not result and not (cancel_event and cancel_event.is_set()):
        raise RuntimeError("模型返回内容为空，请确认所选模型支持图片识别（Vision）。")
    return result


def test_connection(cfg: AppConfig) -> Tuple[bool, str]:
    """用极小的 1x1 测试图校验视觉模型接口是否连通可用."""
    url = normalize_chat_url(cfg.base_url)
    # 极简 8x8 白色 PNG，测试视觉接口兼容性
    from PIL import Image
    import io

    img = Image.new("RGB", (16, 16), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    payload = {
        "model": cfg.model.strip(),
        "stream": False,
        "max_tokens": 16,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Reply with OK."},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    },
                ],
            }
        ],
    }

    try:
        with _build_client(cfg, timeout_sec=25.0) as client:
            resp = client.post(url, headers=_build_headers(cfg), json=payload)
            if resp.status_code >= 400:
                return False, _format_http_error(resp.status_code, resp.text)
            data = resp.json()
            reply = (
                data.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            return True, f"连接成功！模型响应：{reply or 'OK'}"
    except httpx.ConnectError as exc:
        return False, f"无法连接到 {url}：{exc}"
    except httpx.TimeoutException:
        return False, "连接超时，请检查网络或代理设置。"
    except Exception as exc:
        return False, f"测试失败：{exc}"
