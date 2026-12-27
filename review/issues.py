"""只检查复核材料是否齐备。无发送、导出或公开功能。"""
import json
from datetime import datetime

from .registry import TEMPLATES, catalog, check_id, filled, now, save_json, sources


def new_issue(case, key):
    directory = case / "issues" / check_id(key)
    template = json.loads((TEMPLATES / "issue.json").read_text(encoding="utf-8"))
    template.update(issue_id=key, history=[{"at": now(), "event": "created"}])
    directory.mkdir()
    save_json(directory / "record.json", template)
    return directory


def reproduced(h):
    if not isinstance(h, dict) or h.get("event") != "reproduced":
        return False
    try:
        return datetime.fromisoformat(h["at"].replace("Z", "+00:00")).tzinfo is not None
    except (KeyError, ValueError, AttributeError):
        return False


def preflight(case, key, verified_sources=None):
    file = case / "issues" / check_id(key) / "record.json"
    obj = json.loads(file.read_text(encoding="utf-8"))
    papers = catalog(case)
    files = sources(case, papers) if verified_sources is None else verified_sources
    missing = []
    if obj.get("issue_id") != key or obj.get("state") != "reproduced":
        missing.append("编号不匹配或尚未复现")
    if obj.get("impact") not in ("unknown", "local", "inference", "main"):
        missing.append("影响类别无效")
    for field in ("question method assumptions reproduction result alternative_explanations "
                  "limitations impact_basis update_check response_status reviewer independent_check "
                  "review_notes public_materials").split():
        if not filled(obj.get(field)):
            missing.append(field)
    if obj.get("privacy_rights_checked") is not True:
        missing.append("未核对隐私、署名和引用范围")
    history = obj.get("history")
    if not isinstance(history, list) or not any(reproduced(h) for h in history):
        missing.append("缺少复现时间记录")
    evidence = obj.get("evidence")
    if not evidence or not isinstance(evidence, list):
        missing.append("缺少证据清单")
    else:
        for e in evidence:
            if not isinstance(e, dict) or not all(filled(e.get(k)) for k in ("source_id", "locator", "observation")):
                missing.append("每条证据须有材料编号、定位和观察")
                continue
            source = files.get(e["source_id"])
            if not source or source["match"] != "verified" or not all(
                filled(source.get(k)) for k in ("version", "origin", "rights")
            ):
                missing.append(e["source_id"] + " 尚未核对材料归属、版本、来源和原件使用条件")
            elif papers[source["paper_id"]]["identity"] != "verified":
                missing.append(source["paper_id"] + " 身份未核实")
    if missing:
        raise ValueError("不满足公开稿复核条件\n- " + "\n- ".join(missing))
    return "必要字段与来源校验通过。仍须查验事实、图文、署名及引用范围，未发布任何内容。"
