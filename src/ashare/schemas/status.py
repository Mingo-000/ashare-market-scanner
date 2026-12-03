"""Canonical row status values."""

from enum import StrEnum


class RowStatus(StrEnum):
    VALID = "valid"
    PRE_LISTING = "pre_listing"
    MISSING = "missing"
    SOURCE_ERROR = "source_error"
    INVALID = "invalid"
