"""시스템 프롬프트 — prompts/<판>.md + 기준 문서의 해당 절(RUNBOOK 5.8 · HANDOFF_DECISIONS 3 · 5 · 12절).

{{POLICY}} 는 원문 그대로(agent_v1 — 지난 판 재현), {{POLICY_FILTERED}} 는 누출 거르기를 거친 사본(agent_v2~, policy.filter_policy).
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DEFAULT_VERSION = "agent_v1"


def _section(text, head, nxt="\n## "):
    i = text.index(head)
    j = text.find(nxt, i + len(head))
    return text[i:] if j < 0 else text[i:j]


def policy(repo=REPO):
    rb = (Path(repo) / "docs" / "RUNBOOK.md").read_text()
    hd = (Path(repo) / "docs" / "HANDOFF_DECISIONS.md").read_text()
    parts = [_section(rb, "## 5.8."), _section(hd, "## 3. 행동 목록"), _section(hd, "## 5. 규칙만으로"),
             _section(hd, "## 12. 사람이 정한 기준")]
    return "\n\n".join(p.strip() for p in parts)


def policy_filtered(repo=REPO):
    from .policy import filter_policy
    return filter_policy(policy(repo))


def system_prompt(version=DEFAULT_VERSION, repo=REPO):
    path = Path(__file__).parent / "prompts" / f"{version}.md"
    text = path.read_text()
    m = re.search(r"prompt_version:\s*(\S+)", text)
    if not m or m.group(1) != version:
        raise ValueError(f"{path.name} 의 prompt_version 표지가 파일 이름과 다르다")
    if "{{POLICY_FILTERED}}" in text:
        return text.replace("{{POLICY_FILTERED}}", policy_filtered(repo)), version
    return text.replace("{{POLICY}}", policy(repo)), version
