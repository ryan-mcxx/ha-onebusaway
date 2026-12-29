"""Test request pacing."""

import asyncio
from unittest.mock import patch

from custom_components.onebusaway.gate import RequestGate


async def test_requests_are_spaced() -> None:
    """Simultaneous requests start one interval apart."""
    gate = RequestGate()
    loop = asyncio.get_running_loop()
    starts: list[float] = []

    async def request() -> None:
        await gate.wait()
        starts.append(loop.time())

    with patch("custom_components.onebusaway.gate.REQUEST_SPACING_SECONDS", 0.05):
        await asyncio.gather(request(), request(), request())

    assert all(b - a >= 0.045 for a, b in zip(starts, starts[1:]))
