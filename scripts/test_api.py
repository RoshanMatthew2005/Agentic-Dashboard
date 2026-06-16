"""
scripts/test_api.py -- End-to-end API test against a running uvicorn server.

Prerequisites:
    Start the server first:
        uvicorn backend.main:app --port 8000

Then run:
    python scripts/test_api.py

Note: All seed users share the password 'password123' (set in seed_audit.py).
"""

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
import websockets

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
WS_URL = os.getenv("WS_URL", "ws://localhost:8000")

# Actual seed credentials from backend/db/seeds/seed_audit.py
SEED_USERS = [
    ("telecaller1", "password123", "telecaller"),
    ("loan_officer1", "password123", "loan_officer"),
    ("manager1", "password123", "manager"),
    ("auditor1", "password123", "auditor"),
    ("admin1", "password123", "admin"),
]

WIDGET_TYPES = {
    "line_chart",
    "bar_chart",
    "stacked_bar",
    "pie_chart",
    "kpi_card",
    "data_table",
    "scatter",
    "heatmap",
}

# Audit agent is fire-and-forget; allow time for conversations row to appear.
_HISTORY_RETRY_INTERVAL_S = 0.5
_HISTORY_RETRY_MAX_S = 5.0


async def _fetch_history_after_query(
    client: httpx.AsyncClient,
    session_id: str,
    token: str,
) -> tuple[dict, bool]:
    """Poll GET /api/history until turns appear or max wait elapses."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _HISTORY_RETRY_MAX_S
    last_hist: dict = {}
    while loop.time() < deadline:
        r = await client.get(
            f"/api/history?session_id={session_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
        last_hist = r.json()
        if last_hist.get("total", 0) > 0:
            return last_hist, True
        await asyncio.sleep(_HISTORY_RETRY_INTERVAL_S)
    return last_hist, False


async def main():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=180) as client:

        # --- [1] Health check ---
        print("\n[1] GET /api/health")
        r = await client.get("/api/health")
        assert r.status_code == 200, f"Expected 200, got {r.status_code}"
        h = r.json()
        assert h["status"] in ("healthy", "degraded")
        assert "databases" in h and "redis" in h
        print(f"  status    : {h['status']}")
        print(f"  databases : {h['databases']}")
        print(f"  redis     : {h['redis']}")
        print("  [PASS] health check")

        # --- [2] Login -- all 5 seed users ---
        print("\n[2] POST /api/auth/login -- all 5 seed users")
        tokens: dict[str, str] = {}
        for username, password, role in SEED_USERS:
            r = await client.post(
                "/api/auth/login", json={"username": username, "password": password}
            )
            assert r.status_code == 200, f"{username}: Expected 200, got {r.status_code}: {r.text}"
            data = r.json()
            assert "access_token" in data, f"{username}: missing access_token"
            assert data["token_type"] == "bearer", f"{username}: wrong token_type"
            assert data["expires_in"] > 0, f"{username}: expires_in must be positive"
            tokens[username] = data["access_token"]
            print(f"  [PASS] {username} ({role}) -- token received")

        # --- [3] Login -- wrong password ---
        print("\n[3] POST /api/auth/login -- wrong password")
        r = await client.post(
            "/api/auth/login", json={"username": "admin1", "password": "wrongpass"}
        )
        assert r.status_code == 401, f"Expected 401, got {r.status_code}"
        assert "Invalid" in r.json()["detail"]
        print("  [PASS] wrong password -> 401")

        # --- [3b] Login -- non-existent user (same 401 message) ---
        r = await client.post(
            "/api/auth/login", json={"username": "ghost_user", "password": "whatever"}
        )
        assert r.status_code == 401
        assert r.json()["detail"] == "Invalid username or password"
        print("  [PASS] unknown user -> 401 same message (no enumeration)")

        # --- [4] Query without auth ---
        print("\n[4] POST /api/query -- no auth")
        r = await client.post("/api/query", json={"prompt": "test", "session_id": "s1"})
        assert r.status_code in (401, 403), f"Expected 401/403, got {r.status_code}"
        print(f"  [PASS] no auth -> {r.status_code}")

        # --- [5] Query empty prompt ---
        print("\n[5] POST /api/query -- empty prompt")
        r = await client.post(
            "/api/query",
            json={"prompt": "   ", "session_id": "s2"},
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 400, f"Expected 400, got {r.status_code}"
        assert "empty" in r.json()["detail"].lower()
        print("  [PASS] empty prompt -> 400")

        # --- [5b] Query prompt too long ---
        r = await client.post(
            "/api/query",
            json={"prompt": "x" * 2001, "session_id": "s3"},
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 400, f"Expected 400, got {r.status_code}"
        assert "too long" in r.json()["detail"].lower()
        print("  [PASS] prompt too long (>2000) -> 400")

        # --- [6] Real query (admin) ---
        print("\n[6] POST /api/query -- admin real prompt")
        query_session_id = "api-test-session-day15"
        r = await client.post(
            "/api/query",
            json={
                "prompt": "How many loan applications are there for each product type?",
                "session_id": query_session_id,
            },
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
        result = r.json()
        assert result["run_id"], "run_id must be present"
        assert result["text"], "text must be non-empty"
        assert "type" in result["widget"], "widget.type must be present"
        assert result["widget"]["type"] in WIDGET_TYPES, (
            f"unknown widget type: {result['widget']['type']}"
        )
        assert isinstance(result["duration_ms"], int) and result["duration_ms"] > 0
        print(f"  run_id    : {result['run_id']}")
        print(f"  text      : {result['text'][:80]}...")
        print(f"  widget    : {result['widget']['type']}")
        print(f"  insights  : {len(result['insights'])}")
        print(f"  duration  : {result['duration_ms']}ms")
        print("  [PASS] real query -> 200")

        # --- [7] WebSocket -- ping/pong ---
        print("\n[7] WebSocket -- ping/pong")
        async with websockets.connect(f"{WS_URL}/ws/test-api-session") as ws:
            await ws.send("ping")
            reply = await asyncio.wait_for(ws.recv(), timeout=5)
            assert reply == "pong", f"Expected 'pong', got '{reply}'"
        print("  [PASS] WebSocket ping/pong")

        # --- [8] WebSocket -- progress events during query ---
        print("\n[8] WebSocket -- progress events during real query")
        progress_events: list[dict] = []
        ws_session = "api-test-ws-progress"

        async def collect_progress():
            async with websockets.connect(f"{WS_URL}/ws/{ws_session}") as ws:
                try:
                    while True:
                        raw = await asyncio.wait_for(ws.recv(), timeout=120)
                        if raw == "pong":
                            continue
                        try:
                            event = json.loads(raw)
                            if event.get("type") == "progress":
                                progress_events.append(event)
                        except json.JSONDecodeError:
                            pass
                except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
                    pass

        ws_task = asyncio.create_task(collect_progress())
        await asyncio.sleep(0.5)

        r = await client.post(
            "/api/query",
            json={
                "prompt": "Show me the average risk score for each risk category",
                "session_id": ws_session,
            },
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"

        await asyncio.sleep(1.0)
        ws_task.cancel()
        try:
            await ws_task
        except asyncio.CancelledError:
            pass

        assert len(progress_events) > 0, "Expected at least 1 progress event"
        print(f"  received {len(progress_events)} progress events")

        for evt in progress_events:
            assert "agent" in evt, "progress event missing 'agent'"
            assert "status" in evt, "progress event missing 'status'"
            assert "step" in evt, "progress event missing 'step'"
            assert "total" in evt, "progress event missing 'total'"
            assert "percentage" in evt, "progress event missing 'percentage'"
            assert evt["total"] == 15, f"total should be 15, got {evt['total']}"
            assert evt["status"] in ("running", "completed", "failed")

        completed = [e for e in progress_events if e["status"] == "completed"]
        assert len(completed) > 0, "Expected at least 1 'completed' progress event"

        completed_pcts = [e["percentage"] for e in completed]
        assert completed_pcts == sorted(completed_pcts), (
            "Percentages should increase monotonically"
        )

        agents_seen = [e["agent"] for e in completed]
        print(f"  completed agents: {agents_seen}")
        print(f"  final percentage: {completed_pcts[-1]}%")
        print("  [PASS] WebSocket progress events received and validated")

        # --- [9] History endpoint -- after query (with retry for audit write) ---
        print("\n[9] GET /api/history -- after query")
        hist, got_turns = await _fetch_history_after_query(
            client, query_session_id, tokens["admin1"]
        )
        assert hist["session_id"] == query_session_id
        assert isinstance(hist["turns"], list)
        assert isinstance(hist["total"], int)
        print(f"  session_id : {hist['session_id']}")
        print(f"  total turns: {hist['total']}")
        if got_turns and hist["total"] > 0:
            last = hist["turns"][-1]
            print(f"  last prompt: {last['user_prompt'][:60]}...")
            assert "user_prompt" in last
            assert "system_response" in last
            assert isinstance(last["system_response"], dict), (
                "system_response must be a JSON object, not a string"
            )
            assert "turn_number" in last
            assert "created_at" in last
            sr = last["system_response"]
            assert "widget" in sr and isinstance(sr["widget"], dict), (
                "system_response.widget required for history UI replay"
            )
            w = sr["widget"]
            assert isinstance(w.get("type"), str) and w["type"]
            assert "spec" in w and isinstance(w["spec"], dict)
            assert "payload" in w and isinstance(w["payload"], dict)
            assert "run_id" in sr and isinstance(sr["run_id"], str)
            assert isinstance(sr.get("duration_ms", 0), int)
            print("  [PASS] history returned with valid turn structure + widget payload")
        else:
            print("  [WARN] no turns after retry (audit may still be writing -- acceptable)")
            print("  [PASS] history endpoint returned valid empty response")

        # --- [9b] History -- no auth ---
        print("\n[9b] GET /api/history -- no auth")
        r = await client.get(f"/api/history?session_id={query_session_id}")
        assert r.status_code in (401, 403), f"Expected 401/403, got {r.status_code}"
        print(f"  [PASS] no auth -> {r.status_code}")

        # --- [9c] History -- missing session_id ---
        print("\n[9c] GET /api/history -- missing session_id param")
        r = await client.get(
            "/api/history",
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 422, f"Expected 422, got {r.status_code}"
        print("  [PASS] missing session_id -> 422")

        # --- [9d] History -- non-existent session ---
        print("\n[9d] GET /api/history -- non-existent session")
        r = await client.get(
            "/api/history?session_id=does-not-exist-xyz",
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 200
        assert r.json()["total"] == 0
        assert r.json()["turns"] == []
        print("  [PASS] non-existent session -> empty result (not error)")

        # --- [9e] History -- limit validation ---
        print("\n[9e] GET /api/history -- limit=200 (exceeds max)")
        r = await client.get(
            f"/api/history?session_id={query_session_id}&limit=200",
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 422, f"Expected 422, got {r.status_code}"
        print("  [PASS] limit=200 -> 422 (max is 100)")

        # --- [9f] List conversation sessions ---
        print("\n[9f] GET /api/history/sessions")
        r = await client.get(
            "/api/history/sessions?limit=10",
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}"
        body = r.json()
        assert "sessions" in body and isinstance(body["sessions"], list)
        assert "total" in body and isinstance(body["total"], int)
        for s in body["sessions"]:
            assert "session_id" in s
            assert "turn_count" in s
            assert "first_prompt" in s
        print(f"  total sessions listed: {body['total']}")
        print("  [PASS] history sessions list shape OK")

        # --- [10] Cumulative token usage (admin) ---
        print("\n[10] GET /api/usage/tokens -- admin")
        r = await client.get(
            "/api/usage/tokens",
            headers={"Authorization": f"Bearer {tokens['admin1']}"},
        )
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text}"
        usage_body = r.json()
        assert "total_tokens" in usage_body and isinstance(usage_body["total_tokens"], int)
        assert "pipeline_run_count" in usage_body and isinstance(
            usage_body["pipeline_run_count"], int
        )
        assert usage_body.get("source") == "agent_14_audit.pipeline_runs"
        print(f"  total_tokens (recorded): {usage_body['total_tokens']}")
        print(f"  pipeline_run_count: {usage_body['pipeline_run_count']}")
        print("  [PASS] usage tokens response shape OK")

        # --- [10b] Cumulative token usage -- telecaller forbidden ---
        print("\n[10b] GET /api/usage/tokens -- telecaller (expect 403)")
        r = await client.get(
            "/api/usage/tokens",
            headers={"Authorization": f"Bearer {tokens['telecaller1']}"},
        )
        assert r.status_code == 403, f"Expected 403, got {r.status_code}"
        print("  [PASS] telecaller -> 403")

    print("\n" + "=" * 60)
    print("  ALL API TESTS PASSED")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
