"""Render service alerts as markdown for dashboard cards."""

from .coordinator import Situation

# Longer lines are never treated as subheadings.
MAX_SUBHEADING_LENGTH = 60
SENTENCE_ENDINGS = (".", "!", "?")


def _is_subheading(line: str, following: str) -> bool:
    if line.endswith(":"):
        return True
    return (
        len(line) <= MAX_SUBHEADING_LENGTH
        and not line.endswith(SENTENCE_ENDINGS)
        and following.endswith(SENTENCE_ENDINGS)
    )


def _description_markdown(description: str) -> str:
    """Return paragraphs, subheadings and lists separated by blank lines."""
    lines = [line.strip() for line in description.splitlines() if line.strip()]
    blocks: list[str] = []
    items: list[str] = []
    for index, line in enumerate(lines):
        following = lines[index + 1] if index + 1 < len(lines) else ""
        heading = _is_subheading(line, following)
        if not heading and index > 0:
            items.append(f"- {line}")
            continue
        if items:
            blocks.append("\n".join(items))
            items = []
        blocks.append(f"**{line}**" if heading else line)
    if items:
        blocks.append("\n".join(items))
    return "\n\n".join(blocks)


def situations_to_markdown(situations: list[Situation]) -> str:
    """Return all situations as a markdown document with collapsed details."""
    alerts: list[str] = []
    for situation in situations:
        parts: list[str] = []
        if situation.summary:
            parts.append(f"#### {situation.summary}")
        details: list[str] = []
        if description := _description_markdown(situation.description):
            details.append(description)
        if situation.url:
            details.append(f"[More information about this alert]({situation.url})")
        if details:
            body = "\n\n".join(details)
            parts.append(
                f"<details>\n<summary>Show details</summary>\n\n{body}\n\n</details>"
            )
        alerts.append("\n\n".join(parts))
    return "\n\n---\n\n".join(alerts)
