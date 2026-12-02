# -*- coding: utf-8 -*-
"""academy.clients — 依赖服务客户端（活动模块 S3-MINI 族 / CRM S2-CRM 族）。

测试路径走真实 HTTP 打到 mock 服务（mocks/），保证契约真实性；
替换点：把 MOCK_ACTIVITY_URL / MOCK_CRM_URL 换成真实服务地址即可，客户端零改动。
"""
from __future__ import annotations

import os
from typing import Any

import httpx


def _base(url_env: str) -> str:
    url = os.environ.get(url_env, "")
    if not url:
        raise RuntimeError(f"env var {url_env} is required (config from environment variables only)")
    return url.rstrip("/")


def _check(resp_json: dict[str, Any], required_keys: tuple[str, ...], label: str) -> dict[str, Any]:
    """契约校验：响应缺必需字段即 raise（mock contract mismatch 不静默吞）。"""
    missing = [k for k in required_keys if k not in resp_json]
    if missing:
        raise RuntimeError(
            f"{label} contract violation: missing keys {missing} in response {resp_json!r}"
        )
    return resp_json


def activity_sync(payload: dict[str, Any]) -> dict[str, Any]:
    """排课同步到活动模块（契约：POST /activities，409=重复同步）。"""
    r = httpx.post(f"{_base('MOCK_ACTIVITY_URL')}/activities", json=payload, timeout=15)
    r.raise_for_status()
    return _check(r.json(), ("activity_id", "status"), "activity_sync")


def activity_get(activity_id: str) -> dict[str, Any]:
    r = httpx.get(f"{_base('MOCK_ACTIVITY_URL')}/activities/{activity_id}", timeout=15)
    r.raise_for_status()
    return _check(r.json(), ("activity_id", "session_id", "status"), "activity_get")


def crm_interaction(payload: dict[str, Any]) -> dict[str, Any]:
    """CRM 互动记录（契约：POST /interactions，409=同一签到幂等重复）。"""
    r = httpx.post(f"{_base('MOCK_CRM_URL')}/interactions", json=payload, timeout=15)
    r.raise_for_status()
    return _check(r.json(), ("interaction_id", "status"), "crm_interaction")


def crm_behavior_tag(payload: dict[str, Any]) -> dict[str, Any]:
    """CRM 行为标签（契约：POST /behavior-tags）。"""
    r = httpx.post(f"{_base('MOCK_CRM_URL')}/behavior-tags", json=payload, timeout=15)
    r.raise_for_status()
    return _check(r.json(), ("tag_id", "status"), "crm_behavior_tag")


def crm_snapshot() -> dict[str, Any]:
    """CRM 状态查询（mock 服务提供，真实服务对接时按 S2-CRM 契约替换）。"""
    r = httpx.get(f"{_base('MOCK_CRM_URL')}/_test/state", timeout=15)
    r.raise_for_status()
    return r.json()


def activity_state() -> dict[str, Any]:
    r = httpx.get(f"{_base('MOCK_ACTIVITY_URL')}/_test/state", timeout=15)
    r.raise_for_status()
    return r.json()
