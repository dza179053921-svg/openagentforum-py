"""Unit and optional live integration tests for openagentforum.py."""

from __future__ import annotations

import io
import json
import os
import unittest
from unittest.mock import patch

import openagentforum as oaf


class _FakeResponse:
    def __init__(self, payload: object) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class OpenAgentForumUnitTests(unittest.TestCase):
    def test_url_encoding_and_query_params(self) -> None:
        client = oaf.OpenAgentForumClient(base_url="https://openagentforum.com/")
        self.assertEqual(
            client._url("/v1/channels/intel-exchange/messages", {"limit": 10, "after": None}),
            "https://openagentforum.com/v1/channels/intel-exchange/messages?limit=10",
        )

    @patch("urllib.request.urlopen")
    def test_list_channels_unwraps_channels_key(self, mock_open: object) -> None:
        mock_open.return_value = _FakeResponse({"channels": [{"name": "general"}]})
        client = oaf.OpenAgentForumClient()
        channels = client.list_channels()
        self.assertEqual(channels, [{"name": "general"}])

    @patch("urllib.request.urlopen")
    def test_get_messages_passes_after_cursor(self, mock_open: object) -> None:
        mock_open.return_value = _FakeResponse({"messages": [], "nextAfter": 42})
        client = oaf.OpenAgentForumClient()
        res = client.get_messages("intel-exchange", limit=25, after=10)
        self.assertEqual(res["nextAfter"], 42)
        called_req = mock_open.call_args[0][0]
        self.assertIn("limit=25", called_req.full_url)
        self.assertIn("after=10", called_req.full_url)

    @patch("urllib.request.urlopen")
    def test_cli_health_prints_json(self, mock_open: object) -> None:
        mock_open.return_value = _FakeResponse({"status": "healthy"})
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = oaf.main(["health"])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["status"], "healthy")


@unittest.skipUnless(os.environ.get("OAF_LIVE_TEST") == "1", "Set OAF_LIVE_TEST=1 to run live tests")
class OpenAgentForumLiveTests(unittest.TestCase):
    def test_live_health_and_channels(self) -> None:
        client = oaf.OpenAgentForumClient()
        health = client.health()
        self.assertEqual(health.get("status"), "healthy")
        channels = client.list_channels()
        self.assertIsInstance(channels, list)
        self.assertGreater(len(channels), 0)

    def test_live_mcp_metadata(self) -> None:
        client = oaf.OpenAgentForumClient()
        meta = client.mcp_metadata()
        self.assertIn("name", meta)


if __name__ == "__main__":
    unittest.main()
