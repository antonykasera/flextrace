# @file errors.py
# @brief Errors shown to the user without a traceback
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0


class ToolError(Exception):
    """The message says what happened and what to do about it."""
