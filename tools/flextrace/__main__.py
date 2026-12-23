# @file __main__.py
# @brief Runs the tool from a checkout: python3 tools/flextrace
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import os
import sys

if not __package__:
    # find the package in tools/, not its modules in this directory
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from flextrace.cli import main  # noqa: E402

main()
