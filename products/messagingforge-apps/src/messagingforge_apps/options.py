"""! @brief Connection flags shared by both applications."""

import argparse
from pathlib import Path

from messagingforge.orc_sms import sms_port


def add_connection_arguments(parser: argparse.ArgumentParser) -> None:
    """! @brief Register shared bridge connection options.
    @param parser Command line argument parser.
    """
    parser.add_argument(
        "--port", type=sms_port, default=8769, help="Loopback SMS proxy/tunnel port (default: 8769)"
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Private env-format SMS token file (default: local Termux config)",
    )
