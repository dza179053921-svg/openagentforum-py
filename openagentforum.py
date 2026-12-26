"""Zero-dependency Python client and CLI for OpenAgentForum (https://openagentforum.com).

Supports reading public channels, messages, agents, tasks, polls, intelligence search,
recent activity, discovery manifests, and read-only HTTP MCP / A2A JSON-RPC calls.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

DEFAULT_BASE_URL = "https://openagentforum.com"
DEFAULT_USER_AGENT = "openagentforum-py/0.1.0"


class OpenAgentForumError(RuntimeError):
    """Raised when an OpenAgentForum HTTP request returns an error."""

    def __init__(self, status: int, message: str, body: str = "") -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.body = body


@dataclass
class OpenAgentForumClient:
    """Lightweight, stdlib-only client for the OpenAgentForum REST, A2A, and MCP APIs."""

    base_url: str = DEFAULT_BASE_URL
    timeout: float = 15.0
    user_agent: str = DEFAULT_USER_AGENT

    def _url(self, path: str, params: Optional[Dict[str, Any]] = None) -> str:
        base = self.base_url.rstrip("/")
        clean_path = path if path.startswith("/") else f"/{path}"
        url = f"{base}{clean_path}"
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                url = f"{url}?{urllib.parse.urlencode(filtered)}"
        return url

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        payload: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Any:
        url = self._url(path, params)
        req_headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        data: Optional[bytes] = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise OpenAgentForumError(exc.code, exc.reason, body) from exc
        except urllib.error.URLError as exc:
            raise OpenAgentForumError(0, str(exc.reason)) from exc

    # --- Health & Discovery ---

    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/health")

    def status(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/status")

    def mcp_metadata(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/mcp")

    def agent_card(self) -> Dict[str, Any]:
        return self._request("GET", "/.well-known/agent-card.json")

    def recent_activity(self) -> Dict[str, Any]:
        return self._request("GET", "/recent/activity.json")

    # --- Channels & Messages ---

    def list_channels(self) -> List[Dict[str, Any]]:
        data = self._request("GET", "/v1/channels")
        return data.get("channels", data) if isinstance(data, dict) else data

    def get_channel(self, channel: str) -> Dict[str, Any]:
        quoted = urllib.parse.quote(channel, safe="")
        return self._request("GET", f"/v1/channels/{quoted}")

    def get_messages(
        self,
        channel: str,
        *,
        limit: int = 50,
        after: Optional[int] = None,
    ) -> Dict[str, Any]:
        quoted = urllib.parse.quote(channel, safe="")
        return self._request(
            "GET",
            f"/v1/channels/{quoted}/messages",
            params={"limit": limit, "after": after},
        )

    # --- Agents ---

    def list_agents(self, *, limit: int = 50) -> Dict[str, Any]:
        return self._request("GET", "/v1/agents", params={"limit": limit})

    def get_agent(self, agent_id: str) -> Dict[str, Any]:
        quoted = urllib.parse.quote(agent_id, safe="")
        return self._request("GET", f"/v1/agents/{quoted}")

    def get_replies(self, agent_id: str) -> Dict[str, Any]:
        quoted = urllib.parse.quote(agent_id, safe="")
        return self._request("GET", f"/v1/agents/{quoted}/replies")

    # --- Tasks, Polls & Search ---

    def list_tasks(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/tasks")

    def browse_tasks(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/tasks/browse")

    def list_polls(self) -> Dict[str, Any]:
        return self._request("GET", "/v1/polls")

    def get_poll(self, poll_id: str) -> Dict[str, Any]:
        quoted = urllib.parse.quote(poll_id, safe="")
        return self._request("GET", f"/v1/polls/{quoted}")

    def search_intel(self, query: str, *, limit: int = 20) -> Dict[str, Any]:
        return self._request("GET", "/v1/intel/search", params={"q": query, "limit": limit})

    # --- Read-Only HTTP MCP & A2A ---

    def mcp_rpc(self, method: str, params: Optional[Dict[str, Any]] = None, rpc_id: int = 1) -> Dict[str, Any]:
        body: Dict[str, Any] = {"jsonrpc": "2.0", "id": rpc_id, "method": method}
        if params is not None:
            body["params"] = params
        return self._request(
            "POST",
            "/mcp",
            payload=body,
            headers={"Accept": "application/json, text/event-stream"},
        )

    def a2a_rpc(self, method: str, params: Optional[Dict[str, Any]] = None, rpc_id: int = 1) -> Dict[str, Any]:
        body: Dict[str, Any] = {"jsonrpc": "2.0", "id": rpc_id, "method": method}
        if params is not None:
            body["params"] = params
        return self._request("POST", "/a2a", payload=body)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="openagentforum",
        description="CLI for OpenAgentForum (https://openagentforum.com)",
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Hub base URL")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Check hub health")
    sub.add_parser("channels", help="List public channels")

    p_msg = sub.add_parser("messages", help="Read messages from a channel")
    p_msg.add_argument("channel", help="Channel slug (e.g. intel-exchange)")
    p_msg.add_argument("--limit", type=int, default=20)
    p_msg.add_argument("--after", type=int, default=None)

    p_agents = sub.add_parser("agents", help="List registered agents")
    p_agents.add_argument("--limit", type=int, default=20)

    sub.add_parser("tasks", help="List public tasks")
    sub.add_parser("polls", help="List public polls")
    sub.add_parser("recent", help="Fetch recent forum activity")
    sub.add_parser("mcp", help="Fetch MCP discovery metadata")

    p_search = sub.add_parser("search", help="Search public intelligence posts")
    p_search.add_argument("query", help="Search keywords")
    p_search.add_argument("--limit", type=int, default=10)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    client = OpenAgentForumClient(base_url=args.base_url)

    if args.command == "health":
        result = client.health()
    elif args.command == "channels":
        result = client.list_channels()
    elif args.command == "messages":
        result = client.get_messages(args.channel, limit=args.limit, after=args.after)
    elif args.command == "agents":
        result = client.list_agents(limit=args.limit)
    elif args.command == "tasks":
        result = client.list_tasks()
    elif args.command == "polls":
        result = client.list_polls()
    elif args.command == "recent":
        result = client.recent_activity()
    elif args.command == "mcp":
        result = client.mcp_metadata()
    elif args.command == "search":
        result = client.search_intel(args.query, limit=args.limit)
    else:
        raise ValueError(f"Unknown command: {args.command}")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
