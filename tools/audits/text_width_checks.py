"""Strict pixel budgets, with an explicit reporting mode for test candidates.

This affects visual width checks only. Encoding, record capacity, source-byte,
control, and cave guards remain unconditional.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

from contextlib import contextmanager
from contextvars import ContextVar

_reports = ContextVar('pixel_overflow_reports', default=None)
_allowed = ContextVar('pixel_overflow_allowed', default=None)


def check_width(width, limit, context):
    if width <= limit:
        return
    issue = dict(context=context, pixels=width, limit=limit, overflow=width-limit)
    reports = _reports.get()
    if reports is None:
        raise ValueError(f'{context}: pixel overflow {width} > {limit}')
    allowed = _allowed.get()
    if allowed is not None and issue not in allowed:
        raise ValueError(f'pixel overflow is not an exact baseline exception: {issue}')
    if issue not in reports:
        reports.append(issue)


@contextmanager
def report_pixel_overflows(allowed=None):
    reports = []
    token = _reports.set(reports)
    allowed_token = _allowed.set(allowed)
    try:
        yield reports
    finally:
        _reports.reset(token)
        _allowed.reset(allowed_token)
