#!/usr/bin/env python3
"""인계 결정 기록(eval/handoff/*/*.json) 형식 검사 — docs/HANDOFF_DECISIONS.md.

  python3 tests/test_handoff_cases.py

표준 라이브러리만 쓴다 (jsonschema 를 CI 의존성에 넣지 않는다). eval/handoff/schema.json 의
부분 집합(type · const · enum · pattern · required · properties · additionalProperties · items)만 해석한다 —
스키마에 그 밖의 키워드를 쓰면 이 시험이 멈춘다(조용히 건너뛰지 않는다).

검사: 스키마 일치 · action.type 이 닫힌 집합 · id = 파일 이름 · id 중복 없음 · set 이 폴더와 맞음 ·
사유가 없으면 reason_missing 이 있음 · agent 결정이면 model · policy · prompt_version ·
given.inputs 에 결정의 결과물이 없음 · 금지 문자열(개인 경로 · 시트 해시 · 프롬프트 필드 · 속도 목표 수치) 없음.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "eval" / "handoff"
SCHEMA = json.loads((ROOT / "schema.json").read_text())
KNOWN = {"$schema", "$id", "title", "type", "const", "enum", "pattern", "required", "properties",
         "additionalProperties", "items"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None), "integer": int}

# 결정 뒤에 생기는 파일 — given.inputs 에 있으면 정답이 새어 나간다
OUTCOME_PATTERNS = [r"track_select\.json$", r"blend_seam\.json$", r"clip_roles\.json", r"/g4_after/",
                    r"12_g4_final98/", r"09_sweeptest/", r"_collar10\.json$", r"_c10arm20\.json$", r"_ga/"]
# 들어가면 안 되는 것 (docs/HANDOFF_DECISIONS.md 6절)
FORBIDDEN_TEXT = [r"/Users/", r"/home/", r"xlsx_sha256", r"\.xlsx", r"엑셀", r"시트 원문",
                  r"[0-9.]+\s*유닛\s*/\s*(s|초)", r"[0-9.]+\s*m/s", r"목표\s*(walk|run)",
                  r"AIza[0-9A-Za-z_\-]{35}"]   # Google API 키 모양 (2026-11-29~, 인계 에이전트)
FORBIDDEN_KEYS = {"prompt", "prompt_removed_suffix", "prompt_xlsx", "prompt_note", "xlsx_sha256", "request"}


def check(node, schema, where, errs):
    bad = set(schema) - KNOWN
    if bad:
        raise SystemExit(f"[오류] schema.json 에 이 시험이 해석하지 않는 키워드: {sorted(bad)} ({where})")
    if "type" in schema:
        ts = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        ok = any(isinstance(node, TYPES[t]) and not (t != "boolean" and isinstance(node, bool)) for t in ts)
        if not ok:
            errs.append(f"{where}: 형이 {ts} 가 아니다 ({type(node).__name__})")
            return
    if "const" in schema and node != schema["const"]:
        errs.append(f"{where}: {node!r} != {schema['const']!r}")
    if "enum" in schema and node not in schema["enum"]:
        errs.append(f"{where}: {node!r} 는 {schema['enum']} 밖이다")
    if "pattern" in schema and isinstance(node, str) and not re.search(schema["pattern"], node):
        errs.append(f"{where}: {node!r} 가 {schema['pattern']} 와 맞지 않는다")
    if isinstance(node, dict):
        for k in schema.get("required", []):
            if k not in node:
                errs.append(f"{where}: 필수 필드 없음 — {k}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in node:
                if k not in props:
                    errs.append(f"{where}: 정의되지 않은 필드 — {k}")
        for k, sub in props.items():
            if k in node:
                check(node[k], sub, f"{where}.{k}", errs)
    if isinstance(node, list) and "items" in schema:
        for i, x in enumerate(node):
            check(x, schema["items"], f"{where}[{i}]", errs)


def walk_keys(node, where, errs):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in FORBIDDEN_KEYS:
                errs.append(f"{where}.{k}: 금지 필드")
            walk_keys(v, f"{where}.{k}", errs)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk_keys(v, f"{where}[{i}]", errs)


def check_case(path, ids):
    errs = []
    text = path.read_text()
    c = json.loads(text)
    check(c, SCHEMA, path.name, errs)
    if errs:
        return errs
    g, lab = c["given"], c["label"]
    if g["id"] + ".json" != path.name:
        errs.append(f"id {g['id']} 가 파일 이름과 다르다")
    if g["id"] in ids:
        errs.append(f"id 중복: {g['id']} ({ids[g['id']]})")
    ids[g["id"]] = path.name
    want = {"cases": "main", "heldout": "heldout", "constructed": "constructed"}[path.parent.name]
    if c["set"] != want:
        errs.append(f"set {c['set']} 이 폴더 {path.parent.name} 와 맞지 않는다")
    if lab["reason"] is None and not lab["reason_missing"]:
        errs.append("reason 이 없는데 reason_missing 도 없다 — 사유를 지어내지 않되, 없다는 사실은 적는다")
    if lab["rule_solvable"] and not lab["rule_id"]:
        errs.append("rule_solvable=true 인데 rule_id 가 없다")
    d = lab["decided_by"]
    if d["kind"] == "constructed" and (path.parent.name != "constructed" or not any(
            "constructed_from" in e for e in c["label"]["evidence"])):
        errs.append("만든 사례(constructed)는 constructed/ 폴더에, label.evidence 에 constructed_from 이 있어야 한다")
    if d["kind"] == "agent" and not all(k in d for k in ("model", "policy", "prompt_version")):
        errs.append("agent 결정에 model · policy · prompt_version 이 다 있어야 한다")
    for i, x in enumerate(g["inputs"]):
        for pat in OUTCOME_PATTERNS:
            if re.search(pat, x["path"]):
                errs.append(f"given.inputs[{i}] {x['path']} — 결정의 결과물이다(label 쪽에 둔다)")
        if x["root"] == "volume" and x["exists"] is not None:
            errs.append(f"given.inputs[{i}] — volume 입력의 exists 는 null(Pod 필요)")
    sit = g.get("situation") or {}
    if g["handoff"].startswith("G4-") and "parts" in sit:
        gate = g["handoff"][3:]
        pv = (sit["parts"].get(gate) or {}).get("verdict")
        if pv in ("ACCEPTED", "PASS", "EXEMPT", "N/A"):
            errs.append(f"given.situation.parts.{gate}.verdict={pv} — 결정 뒤의 판정이다(인계 시점은 CHECK · FAIL)")
    for pat in FORBIDDEN_TEXT:
        if re.search(pat, text):
            errs.append(f"금지 문자열: {pat}")
    walk_keys(c, "case", errs)
    return errs


def main():
    n_bad = 0
    builder = REPO / "tools" / "eval" / "build_handoff_cases.py"
    btext = builder.read_text()
    for pat in FORBIDDEN_TEXT:
        if re.search(pat, btext):
            print(f"FAIL {builder.relative_to(REPO)} — 금지 문자열: {pat}")
            n_bad += 1
    files = sorted(ROOT.glob("cases/*.json")) + sorted(ROOT.glob("heldout/*.json")) + sorted(ROOT.glob("constructed/*.json"))
    if not files:
        print("FAIL: 사례 파일이 없다")
        return 1
    ids = {}
    for f in files:
        errs = check_case(f, ids)
        if errs:
            n_bad += 1
            print(f"FAIL {f.relative_to(REPO)}")
            for e in errs:
                print(f"    {e}")
    # 자체 시험 — 검사기가 실제로 잡는가 (잘못된 사례를 만들어 넣어 본다)
    sample = json.loads(files[0].read_text())
    probes = {
        "action.type 밖": lambda c: c["label"]["action"].update(type="transplant"),
        "개인 경로": lambda c: c["label"].update(reason="/Users/x/data"),
        "결과물이 given 에": lambda c: c["given"]["inputs"].append(
            {"kind": "x", "root": "data", "path": "06_rig/a/motions/b/track_select.json", "exists": True}),
        "agent 정보 누락": lambda c: c["label"].update(decided_by={"kind": "agent"}),
        "프롬프트 필드": lambda c: c["given"].update(situation={"prompt": "..."}),
        "개인 경로(값)": lambda c: c["given"]["inputs"].append(
            {"kind": "x", "root": "data", "path": "/home/u/data/x", "exists": True}),
    }
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "cases" / "probe-x-00000000.json"
        tmp.parent.mkdir()
        base = json.loads(json.dumps(sample))
        base["given"]["id"], base["set"] = "probe-x-00000000", "main"
        tmp.write_text(json.dumps(base, ensure_ascii=False))
        if check_case(tmp, {}):
            print("FAIL 자체 시험 — 고치지 않은 표본이 이미 불합격이다(아래 탐침이 무의미해진다)")
            n_bad += 1
        for what, mut in probes.items():
            c = json.loads(json.dumps(base))
            mut(c)
            tmp.write_text(json.dumps(c, ensure_ascii=False))
            caught = check_case(tmp, {})
            if not caught:
                print(f"FAIL 자체 시험 — '{what}' 를 잡지 못했다")
                n_bad += 1
    # 결정 묶음 — size 가 실제 구성원 수와 같고, 둘 이상이면 근거가 있어야 한다
    groups = {}
    for f in files:
        c = json.loads(f.read_text())
        dg = c["label"]["decision_group"]
        groups.setdefault(dg["id"], []).append((f.name, dg))
    for gid, mem in groups.items():
        sizes = {dg["size"] for _, dg in mem}
        if sizes != {len(mem)}:
            print(f"FAIL 묶음 {gid}: size {sorted(sizes)} != 구성원 {len(mem)}")
            n_bad += 1
        if len(mem) > 1 and not all(dg["evidence"] for _, dg in mem):
            print(f"FAIL 묶음 {gid}: 둘 이상 묶었는데 근거(evidence)가 없다")
            n_bad += 1
    print(f"{len(files)}건 검사 · 묶음 {len(groups)} · 불합격 {n_bad}")
    return 0 if n_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
