"""
Shared aiohttp ClientSession and executor for blocking calls.
"""
from typing import Optional
import aiohttp
import logging
from concurrent.futures import ThreadPoolExecutor

logger = logging.getLogger(__name__)

_session: Optional[aiohttp.ClientSession] = None
_executor: Optional[ThreadPoolExecutor] = None

def get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession()
    return _session

async def start_session(max_workers: int = 4) -> None:
    global _session, _executor
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession()
        logger.info("Started shared aiohttp ClientSession")
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=max_workers)
        logger.info("Created ThreadPoolExecutor with max_workers=%d", max_workers)

async def close_session() -> None:
    global _session, _executor
    if _session and not _session.closed:
        await _session.close()
        logger.info("Closed shared aiohttp ClientSession")
    if _executor is not None:
        _executor.shutdown(wait=False)
        logger.info("Shutdown ThreadPoolExecutor")

def get_executor() -> ThreadPoolExecutor:
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=4)
    return _executor
