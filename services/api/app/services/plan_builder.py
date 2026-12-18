from __future__ import annotations

from app.models.tables import Project, RequirementMessage, RequirementVersion
from app.services.interactions import interaction_from_item, parse_interaction_body


def _format_answer(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value).strip()


def _open_question_answer(body: str) -> str | None:
    if "\n\nAnswer:" in body:
        return body.split("\n\nAnswer:", 1)[1].strip()
    if body.strip().endswith("(Waived by Product Owner.)"):
        return "Waived by Product Owner"
    return None


def collect_product_owner_decisions(version: RequirementVersion) -> list[str]:
    lines: list[str] = []
    interactions = [i for i in version.items if i.type == "interaction"]
    for item in sorted(interactions, key=lambda i: (i.sort_order, i.title)):
        parsed = interaction_from_item(item)
        if not parsed:
            continue
        answer = _format_answer(parsed.get("answer"))
        if answer:
            lines.append(f"- **{parsed['label']}**: {answer}")
            continue
        meta = parse_interaction_body(item.body)
        if meta.get("answer") is not None:
            lines.append(f"- **{parsed['label']}**: {_format_answer(meta.get('answer'))}")

    for item in sorted(
        (i for i in version.items if i.type == "open_question"),
        key=lambda i: (i.sort_order, i.title),
    ):
        answer = _open_question_answer(item.body)
        if answer:
            lines.append(f"- **{item.title}**: {answer}")

    return lines


def _parse_answer_block(content: str) -> list[str]:
    """Lines from [Your answers] sections inside saved user messages."""
    lines: list[str] = []
    if "[Your answers]" not in content:
        return lines
    section = content.split("[Your answers]", 1)[1]
    if "[Your feedback]" in section:
        section = section.split("[Your feedback]", 1)[0]
    for raw in section.splitlines():
        line = raw.strip()
        if line.startswith("- "):
            lines.append(f"- {line[2:].strip()}")
        elif line:
            lines.append(f"- {line}")
    return lines


def collect_answers_from_messages(messages: list[RequirementMessage]) -> list[str]:
    seen: set[str] = set()
    lines: list[str] = []
    for message in sorted(messages, key=lambda m: m.created_at):
        if message.role != "user":
            continue
        for line in _parse_answer_block(message.content):
            if line not in seen:
                seen.add(line)
                lines.append(line)
    return lines


def collect_user_turns(messages: list[RequirementMessage]) -> list[str]:
    blocks: list[str] = []
    turn = 0
    for message in sorted(messages, key=lambda m: m.created_at):
        if message.role != "user":
            continue
        turn += 1
        blocks.append(f"### Round {turn}")
        blocks.append(message.content.strip())
        blocks.append("")
    return blocks


def build_plan_markdown(project: Project, version: RequirementVersion) -> str:
    lines = [
        f"# Implementation plan — {project.name}",
        "",
        f"Version: {version.number}",
        f"Budget ceiling: EUR {project.budget_eur}",
        "",
        "## Product Owner decisions",
        "",
        "Structured answers and open questions you resolved during the interview.",
        "",
    ]

    decisions = collect_product_owner_decisions(version)
    from_messages = collect_answers_from_messages(version.messages)
    if decisions:
        lines.extend(decisions)
    elif from_messages:
        lines.append("_From your submitted interview rounds:_")
        lines.extend(from_messages)
    else:
        lines.append("_No structured prompts were recorded as answered yet._")
    lines.append("")

    if decisions and from_messages:
        extra = [line for line in from_messages if line not in decisions]
        if extra:
            lines.extend(["", "_Also captured in interview rounds:_", *extra, ""])

    user_blocks = collect_user_turns(version.messages)
    if user_blocks:
        lines.extend(["## Your submitted rounds", ""])
        lines.extend(user_blocks)

    lines.extend(["## Requirements catalog", ""])
    catalog = [
        i
        for i in sorted(version.items, key=lambda i: (i.sort_order, i.title))
        if i.type not in ("interaction",)
    ]
    if not catalog:
        lines.append("_No requirement items yet._")
    else:
        for item in catalog:
            lines.append(f"### [{item.type}] {item.title}")
            body = item.body
            if item.type == "open_question":
                base = body.split("\n\nAnswer:")[0].strip()
                lines.append(base)
                ans = _open_question_answer(body)
                if ans:
                    lines.append("")
                    lines.append(f"**Your answer:** {ans}")
            else:
                lines.append(body)
            lines.append("")

    lines.extend(
        [
            "## Suggested agents",
            "- Business Analyst (complete)",
            "- Solution Architect (contracts & ADR)",
            "- Developer (web + API)",
            "- QA Engineer",
            "- Code Reviewer",
            "",
            "## Note",
            "Execution agents are enabled in phase P3 after plan approval.",
        ]
    )
    return "\n".join(lines)