#!/usr/bin/env python3
"""Sing-box 多协议实验模板静态校验器（纯 Python 3 标准库）。

检查项：
1. JSON 语法与核心顶层段落（log / dns / inbounds / outbounds / route）；
2. Inbound 监听端口唯一性；
3. Outbound tag 唯一性、分组引用完整性（无悬空 tag）及有向环检测；
4. DNS detour 与 Route rules / rule_set 引用完整性；
5. 识别仍未替换的占位节点参数并给出温和提醒（不阻塞离线模板校验）。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple


REQUIRED_SECTIONS = ("log", "dns", "inbounds", "outbounds", "route")
GROUP_TYPES = {"selector", "urltest"}


def detect_outbound_cycles(graph: Dict[str, List[str]]) -> List[str]:
    state: Dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    cycles: List[str] = []

    def dfs(node: str, trail: List[str]) -> None:
        state[node] = 1
        for nxt in graph.get(node, []):
            if nxt not in graph:
                continue
            if state.get(nxt, 0) == 1:
                cycles.append(" -> ".join(trail + [nxt]))
            elif state.get(nxt, 0) == 0:
                dfs(nxt, trail + [nxt])
        state[node] = 2

    for tag in graph:
        if state.get(tag, 0) == 0:
            dfs(tag, [tag])
    return cycles


def validate_singbox_config(config_path: Path) -> Tuple[bool, Dict[str, Any]]:
    errors: List[str] = []
    warnings: List[str] = []

    if not config_path.exists():
        return False, {"path": str(config_path), "errors": ["配置文件不存在"], "warnings": []}

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, {
            "path": str(config_path),
            "errors": [f"JSON 解析失败：{exc}"],
            "warnings": [],
        }

    if not isinstance(data, dict):
        return False, {"path": str(config_path), "errors": ["顶层结构必须为 JSON 对象"], "warnings": []}

    for sec in REQUIRED_SECTIONS:
        if sec not in data:
            errors.append(f"缺少顶层字段：{sec}")

    # 1. Inbounds 端口冲突检查
    seen_ports: Dict[Tuple[str, int], str] = {}
    inbounds = data.get("inbounds", [])
    for idx, ib in enumerate(inbounds if isinstance(inbounds, list) else []):
        listen = str(ib.get("listen", "127.0.0.1"))
        port = ib.get("listen_port")
        tag = str(ib.get("tag", f"inbound-{idx}"))
        if isinstance(port, int):
            key = (listen, port)
            if key in seen_ports:
                errors.append(f"入站端口冲突：{listen}:{port} 同时被 {seen_ports[key]} 与 {tag} 占用")
            seen_ports[key] = tag

    # 2. Outbounds tag 唯一性、协议统计与占位符提示
    outbounds = data.get("outbounds", [])
    outbound_tags: Set[str] = set()
    group_graph: Dict[str, List[str]] = {}
    proto_counts: Dict[str, int] = {}

    for ob in outbounds if isinstance(outbounds, list) else []:
        tag = ob.get("tag")
        otype = str(ob.get("type", "unknown"))
        proto_counts[otype] = proto_counts.get(otype, 0) + 1
        if not tag:
            errors.append(f"存在缺少 tag 的 outbound（type={otype}）")
            continue
        if tag in outbound_tags:
            errors.append(f"重复的 outbound tag：{tag}")
        outbound_tags.add(tag)

        server = str(ob.get("server", ""))
        if server.endswith(".example.invalid") or str(ob.get("password", "")).startswith("REPLACE_"):
            warnings.append(f"节点 {tag} ({otype}) 仍为模板占位参数，上线前请替换为真实订阅节点")

    # 3. 分组引用完整性与环路检测
    for ob in outbounds if isinstance(outbounds, list) else []:
        tag = ob.get("tag")
        otype = ob.get("type")
        if otype in GROUP_TYPES and tag:
            members = ob.get("outbounds", [])
            group_graph[tag] = [m for m in members if isinstance(m, str)]
            for m in group_graph[tag]:
                if m not in outbound_tags:
                    errors.append(f"策略组 {tag} 引用了未定义的 outbound：{m}")
            default_member = ob.get("default")
            if default_member and default_member not in group_graph[tag]:
                errors.append(f"策略组 {tag} 的 default ({default_member}) 不在成员列表中")

    for cyc in detect_outbound_cycles(group_graph):
        errors.append(f"检测到 outbound 策略组环路：{cyc}")

    # 4. DNS detour 与 server 引用检查
    dns = data.get("dns", {})
    dns_server_tags: Set[str] = set()
    if isinstance(dns, dict):
        for srv in dns.get("servers", []):
            stag = srv.get("tag")
            if stag:
                dns_server_tags.add(stag)
            detour = srv.get("detour")
            if detour and detour not in outbound_tags:
                errors.append(f"DNS 服务器 {stag} 的 detour 引用了未知 outbound：{detour}")
        if dns.get("final") and dns["final"] not in dns_server_tags:
            errors.append(f"DNS final 引用了未知服务器：{dns['final']}")
        for rule in dns.get("rules", []):
            srv_ref = rule.get("server")
            if srv_ref and srv_ref not in dns_server_tags:
                errors.append(f"DNS 规则引用了未知服务器：{srv_ref}")

    # 5. Route rule_set 与 outbound 引用检查
    route = data.get("route", {})
    rule_set_tags: Set[str] = set()
    if isinstance(route, dict):
        for rs in route.get("rule_set", []):
            rtag = rs.get("tag")
            if rtag:
                rule_set_tags.add(rtag)
            dl = rs.get("download_detour")
            if dl and dl not in outbound_tags:
                errors.append(f"rule_set {rtag} 的 download_detour 引用了未知 outbound：{dl}")
        for idx, rule in enumerate(route.get("rules", [])):
            ob_ref = rule.get("outbound")
            if ob_ref and ob_ref not in outbound_tags:
                errors.append(f"路由规则 #{idx} 引用了未知 outbound：{ob_ref}")
            for rs_ref in rule.get("rule_set", []):
                if rs_ref not in rule_set_tags:
                    errors.append(f"路由规则 #{idx} 引用了未知 rule_set：{rs_ref}")
        final_ob = route.get("final")
        if final_ob and final_ob not in outbound_tags:
            errors.append(f"route.final 引用了未知 outbound：{final_ob}")

    summary = {
        "path": str(config_path),
        "passed": len(errors) == 0,
        "inbounds_count": len(inbounds) if isinstance(inbounds, list) else 0,
        "outbounds_count": len(outbound_tags),
        "protocol_breakdown": proto_counts,
        "rule_sets_count": len(rule_set_tags),
        "errors": errors,
        "warnings": warnings,
    }
    return len(errors) == 0, summary


def format_summary(summary: Dict[str, Any]) -> str:
    lines = [
        f"配置文件：{summary['path']}",
        f"静态校验：{'PASS' if summary['passed'] else 'FAIL'}",
        f"入站数量：{summary['inbounds_count']} | 出站数量：{summary['outbounds_count']} | 规则集：{summary['rule_sets_count']}",
        "协议分布：" + ", ".join(f"{k}={v}" for k, v in sorted(summary["protocol_breakdown"].items())),
    ]
    if summary["errors"]:
        lines.append("错误列表：")
        lines.extend(f"  [ERR]  {e}" for e in summary["errors"])
    if summary["warnings"]:
        lines.append("上线前提示：")
        lines.extend(f"  [WARN] {w}" for w in summary["warnings"])
    return "\n".join(lines)


def main() -> int:
    default_cfg = Path(__file__).resolve().parent.parent / "configs" / "singbox_saiboyun_lab.json"
    parser = argparse.ArgumentParser(description="校验 Sing-box 多协议实验配置文件结构与引用闭包。")
    parser.add_argument("--config", type=Path, default=default_cfg, help="待校验的 Sing-box JSON 路径")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出校验结果")
    args = parser.parse_args()

    ok, summary = validate_singbox_config(args.config)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(format_summary(summary))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
