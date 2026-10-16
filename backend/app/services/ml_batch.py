"""Batched ML scoring for the ward.

Each ward patient's runner hands its completed feature window to one shared
``MLBatcher``. The batcher collects everything that arrived during one tick
(``WARD_ML_TICK_S``), scores it in a single ``predict_proba`` call on a worker
thread, and resolves each runner's own future with its own result.

If the batched call raises, every row is scored on its own, so one failing
window gets its own exception and the other windows still get their results.

Single-patient sessions do not use this module; they keep their own per-session
scoring in ``simulation_stream``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from backend.app.schemas.inference import InferenceRequest, InferenceResponse
from backend.app.services.inference import InferenceService

# How long the batcher waits, after the first request of a tick, for the other
# ward patients' runners to submit theirs. Ward patients' windows complete within
# the same ~1 s beat, so one tick collects most of them.
WARD_ML_TICK_S = 0.05


@dataclass
class _Pending:
    service: InferenceService
    request: InferenceRequest
    future: asyncio.Future


class MLBatcher:
    """One batch per tick, shared by every ward runner. Not thread-safe: it lives on the event loop."""

    def __init__(self, tick_s: float = WARD_ML_TICK_S) -> None:
        self._tick_s = tick_s
        self._pending: list[_Pending] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._task: asyncio.Task | None = None

    async def score(self, service: InferenceService, request: InferenceRequest) -> InferenceResponse:
        """Queue one request and wait for its result. Raises that request's own error, if any."""
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            # First use, or a new event loop (tests run the app on their own loop): start a fresh batch loop there.
            self._loop = loop
            self._pending = []
            self._wake = asyncio.Event()
            self._task = loop.create_task(self._run())
        future: asyncio.Future = loop.create_future()
        self._pending.append(_Pending(service=service, request=request, future=future))
        assert self._wake is not None
        self._wake.set()
        return await future

    async def _run(self) -> None:
        assert self._wake is not None
        while True:
            await self._wake.wait()
            self._wake.clear()
            await asyncio.sleep(self._tick_s)
            batch, self._pending = self._pending, []
            batch = [item for item in batch if not item.future.done()]
            if not batch:
                continue
            try:
                await self._score(batch)
            except Exception as exc:
                # Never let the batch loop die: every waiting runner gets the error instead of hanging.
                for item in batch:
                    if not item.future.done():
                        item.future.set_exception(exc)

    async def _score(self, batch: list[_Pending]) -> None:
        by_service: dict[int, list[_Pending]] = {}
        for item in batch:
            by_service.setdefault(id(item.service), []).append(item)
        for items in by_service.values():
            outcomes = await asyncio.to_thread(
                _score_rows, items[0].service, [item.request for item in items]
            )
            for item, outcome in zip(items, outcomes):
                if item.future.done():
                    continue  # the runner stopped waiting (its session ended)
                if isinstance(outcome, BaseException):
                    item.future.set_exception(outcome)
                else:
                    item.future.set_result(outcome)


def _score_rows(
    service: InferenceService, requests: list[InferenceRequest]
) -> list[InferenceResponse | BaseException]:
    """Score the rows in one call. If that call fails, score each row alone so
    only the row(s) that actually fail carry an error."""
    try:
        return list(service.predict_many(requests))
    except Exception:
        outcomes: list[InferenceResponse | BaseException] = []
        for request in requests:
            try:
                outcomes.append(service.predict(request))
            except Exception as exc:
                outcomes.append(exc)
        return outcomes


_ward_batcher: MLBatcher | None = None


def get_ward_ml_batcher() -> MLBatcher:
    """The process-wide batcher every ward runner shares."""
    global _ward_batcher
    if _ward_batcher is None:
        _ward_batcher = MLBatcher()
    return _ward_batcher
