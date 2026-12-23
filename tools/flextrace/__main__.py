# @file __main__.py
# @brief Runs the command from a checkout
#
# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

import os
import sys

if not __package__:
    # import the package from tools/, not the modules in this directory
    sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from flextrace.cli import main  # noqa: E402

main()
