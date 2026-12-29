"""Render service alerts as markdown for dashboard cards."""

from .coordinator import Situation

# Longer descriptions are collapsed to one comma separated line.
MAX_BULLETED_LINE_BREAKS = 6


def _description_lines(description: str) -> list[str]:
    lines = [line.strip() for line in description.splitlines() if line.strip()]
    if description.count("\r\n") >= MAX_BULLETED_LINE_BREAKS:
        return [", ".join(lines)]

    result: list[str] = []
    under_heading = False
    for line in lines:
        if line.endswith(":"):
            result.append(f"- {line}")
            under_heading = True
        else:
            result.append(f"  - {line}" if under_heading else f"- {line}")
    return result


def situations_to_markdown(situations: list[Situation]) -> str:
    """Return all situations as a markdown document."""
    blocks: list[str] = []
    for situation in situations:
        lines: list[str] = []
        if summary := situation.summary:
            url = situation.url
            lines.append(f"**[{summary}]({url})**" if url else f"**{summary}**")
        lines.extend(_description_lines(situation.description))
        blocks.append("\n".join(lines))
    return "\n\n---\n\n".join(blocks)
