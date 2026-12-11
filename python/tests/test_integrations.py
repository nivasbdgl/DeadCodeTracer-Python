"""Unit tests for DeadTrace auth helper and framework integration contracts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deadtrace.integrations import is_token_authorized


class IntegrationAuthTests(unittest.TestCase):
    def test_no_token_configured_allows_access(self) -> None:
        self.assertTrue(is_token_authorized(None, None, None))
        self.assertTrue(is_token_authorized(None, None, ""))

    def test_bearer_and_header_token_validation(self) -> None:
        self.assertTrue(is_token_authorized("Bearer secret-123", None, "secret-123"))
        self.assertTrue(is_token_authorized(None, "secret-123", "secret-123"))
        self.assertFalse(is_token_authorized("Bearer wrong", None, "secret-123"))
        self.assertFalse(is_token_authorized(None, None, "secret-123"))


if __name__ == "__main__":
    unittest.main()
