#!/usr/bin/env python3
"""Poll Roblox game statistics and edit one Discord webhook message in place."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

TIMEOUT_SECONDS = 20
ROBLOX_PLACE_IDS = ("91874108909712", "82339662511706")
GAME_URL = "https://www.roblox.com/games/{place_id}"


def fetch_json(url: str) -> dict:
    request = Request(url, headers={"User-Agent": "roblox-game-monitor/1.0"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.load(response)


def fetch_game(place_id: str) -> dict:
    universe = fetch_json(
        f"https://apis.roblox.com/universes/v1/places/{place_id}/universe"
    )
    universe_id = universe.get("universeId")
    if not universe_id:
        raise ValueError(f"Roblox did not return a universe ID for place {place_id}")

    response = fetch_json(
        "https://games.roblox.com/v1/games?"
        + urlencode({"universeIds": str(universe_id)})
    )
    games = response.get("data")
    if not isinstance(games, list) or not games:
        raise ValueError(f"Roblox returned no game data for place {place_id}")

    game = games[0]
    return {
        "place_id": place_id,
        "name": str(game.get("name") or f"Roblox place {place_id}"),
        "playing": game.get("playing"),
        "max_players": game.get("maxPlayers"),
        "visits": game.get("visits"),
        "status": "Available",
    }


def read_games(place_ids: list[str]) -> list[dict]:
    games = []
    for place_id in place_ids:
        try:
            games.append(fetch_game(place_id))
        except (HTTPError, OSError, TimeoutError, ValueError, json.JSONDecodeError) as error:
            games.append(
                {
                    "place_id": place_id,
                    "name": f"Roblox place {place_id}",
                    "status": "Check failed",
                    "error": str(error)[:300],
                }
            )
    return games


def build_embed(games: list[dict], channel_id: str) -> dict:
    fields = []
    for game in games:
        if game["status"] == "Available":
            value = (
                f"Players: {game['playing'] if game['playing'] is not None else 'unknown'}"
                f"/{game['max_players'] if game['max_players'] is not None else 'unknown'}\n"
                f"Visits: {game['visits'] if game['visits'] is not None else 'unknown'}"
            )
        else:
            value = f"{game['error']}"
        value += f"\n[Open game]({GAME_URL.format(place_id=game['place_id'])})"
        fields.append(
            {
                "name": f"{game['status']}: {game['name']}"[:256],
                "value": value[:1024],
                "inline": False,
            }
        )

    return {
        "embeds": [
            {
                "title": "Roblox game monitor",
                "description": "This message is edited in place when the monitor runs.",
                "color": 0x5865F2,
                "fields": fields,
                "footer": {"text": f"Discord channel ID: {channel_id}"},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ],
        "allowed_mentions": {"parse": []},
    }


def discord_request(url: str, payload: dict, method: str) -> dict:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = response.read()
    return json.loads(body) if body else {}


def post_message(webhook_url: str, payload: dict) -> str:
    parts = urlsplit(webhook_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["wait"] = "true"
    url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
    message = discord_request(url, payload, "POST")
    message_id = message.get("id")
    if not message_id:
        raise RuntimeError("Discord created the message but did not return its ID")
    return str(message_id)


def update_message(webhook_url: str, message_id: str, payload: dict) -> None:
    parts = urlsplit(webhook_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.pop("wait", None)
    query.pop("with_response", None)
    url = urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            f"{parts.path.rstrip('/')}/messages/{message_id}",
            urlencode(query),
            "",
        )
    )
    discord_request(url, payload, "PATCH")


def publish(webhook_url: str, message_id_file: Path, payload: dict) -> str:
    message_id = (
        message_id_file.read_text(encoding="utf-8").strip()
        if message_id_file.exists()
        else ""
    )
    if message_id:
        try:
            update_message(webhook_url, message_id, payload)
            return message_id
        except HTTPError as error:
            if error.code not in (403, 404):
                raise
            if error.code == 403:
                print("Saved Discord message could not be edited; creating a replacement.")
            else:
                print("Saved Discord message no longer exists; creating a replacement.")

    message_id = post_message(webhook_url, payload)
    message_id_file.parent.mkdir(parents=True, exist_ok=True)
    message_id_file.write_text(message_id, encoding="utf-8")
    return message_id


def main() -> int:
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print(
            "Missing DISCORD_WEBHOOK_URL. Add the complete Discord webhook URL "
            "as a GitHub Actions secret.",
            file=sys.stderr,
        )
        return 2

    place_ids = [
        item.strip()
        for item in os.environ.get(
            "ROBLOX_PLACE_IDS", ",".join(ROBLOX_PLACE_IDS)
        ).split(",")
        if item.strip()
    ]
    if not place_ids or any(not item.isdigit() for item in place_ids):
        print(
            "ROBLOX_PLACE_IDS must be a comma-separated list of numeric place IDs.",
            file=sys.stderr,
        )
        return 2

    channel_id = os.environ.get("DISCORD_CHANNEL_ID", "").strip() or "not configured"
    message_id_file = Path(os.environ.get("MESSAGE_ID_FILE", ".monitor-state/message-id"))
    games = read_games(place_ids)
    try:
        message_id = publish(webhook_url, message_id_file, build_embed(games, channel_id))
    except (HTTPError, OSError, TimeoutError, RuntimeError, ValueError) as error:
        print(f"Could not update the Discord webhook message: {error}", file=sys.stderr)
        return 1

    failures = sum(game["status"] != "Available" for game in games)
    print(
        f"Updated Discord monitor message {message_id}; "
        f"{len(games) - failures}/{len(games)} games available."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
