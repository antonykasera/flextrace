# @file errors.py
# @brief Errors printed without a traceback
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0


class ToolError(Exception):
    """An error whose message tells the user what to do."""
