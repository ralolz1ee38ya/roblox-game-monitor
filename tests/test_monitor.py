import unittest
from urllib.error import HTTPError
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import monitor


class MonitorTests(unittest.TestCase):
    def test_fetch_game_uses_encoded_universe_id(self):
        with patch.object(
            monitor,
            "fetch_json",
            side_effect=[
                {"universeId": 12345},
                {"data": [{"name": "Test Game", "playing": 2}]},
            ],
        ) as fetch_json:
            game = monitor.fetch_game("67890")

        self.assertEqual(fetch_json.call_args_list[0].args[0], "https://apis.roblox.com/universes/v1/places/67890/universe")
        self.assertEqual(
            fetch_json.call_args_list[1].args[0],
            "https://games.roblox.com/v1/games?universeIds=12345",
        )
        self.assertEqual(game["name"], "Test Game")

    def test_discord_request_authenticates_with_bot_token(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"{}"
        with patch.object(monitor, "urlopen", return_value=response) as urlopen:
            monitor.discord_request(
                "https://discord.com/api/v10/channels/123/messages",
                {"embeds": []},
                "POST",
                "bot-token",
            )

        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bot bot-token")

    def test_discord_request_includes_discord_error_message(self):
        response = HTTPError(
            "https://discord.com/api/v10/channels/123/messages",
            403,
            "Forbidden",
            {},
            MagicMock(),
        )
        response.read = MagicMock(
            return_value=b'{"message":"Missing Access","code":50001}'
        )
        with patch.object(monitor, "urlopen", side_effect=response):
            with self.assertRaises(HTTPError) as raised:
                monitor.discord_request(
                    "https://discord.com/api/v10/channels/123/messages",
                    {"embeds": []},
                    "POST",
                    "bot-token",
                )

        self.assertEqual(raised.exception.code, 403)
        self.assertIn("Missing Access", str(raised.exception))

    def test_build_embed_includes_place_links_and_stats(self):
        embed = monitor.build_embed(
            [
                {
                    "place_id": "82339662511706",
                    "name": "Secret Universe Reborn",
                    "status": "Available",
                    "playing": 12,
                    "max_players": 50,
                    "visits": 1234,
                },
                {
                    "place_id": "91874108909712",
                    "name": "Roblox place 91874108909712",
                    "status": "Check failed",
                    "error": "temporarily unavailable",
                },
            ],
            "1588608984884187299",
        )

        payload = embed["embeds"][0]
        self.assertIn("Players: 12/50", payload["fields"][0]["value"])
        self.assertIn("https://www.roblox.com/games/82339662511706", payload["fields"][0]["value"])
        self.assertIn("temporarily unavailable", payload["fields"][1]["value"])
        self.assertEqual(payload["footer"]["text"], "Discord channel ID: 1588608984884187299")
        self.assertEqual(embed["allowed_mentions"], {"parse": []})

    def test_post_message_uses_bot_api_and_returns_id(self):
        seen = {}

        def fake_request(url, payload, method, bot_token):
            seen.update(url=url, payload=payload, method=method, bot_token=bot_token)
            return {"id": "message-123"}

        original = monitor.discord_request
        monitor.discord_request = fake_request
        try:
            message_id = monitor.post_message("bot-token", "123", {"embeds": []})
        finally:
            monitor.discord_request = original

        self.assertEqual(message_id, "message-123")
        self.assertEqual(
            seen["url"], "https://discord.com/api/v10/channels/123/messages"
        )
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["bot_token"], "bot-token")

    def test_publish_edits_saved_message_without_creating_another(self):
        with TemporaryDirectory() as temporary_directory:
            message_id_file = Path(temporary_directory) / "message-id"
            message_id_file.write_text("existing-message", encoding="utf-8")

            with patch.object(monitor, "update_message") as update, patch.object(
                monitor, "post_message"
            ) as post:
                message_id = monitor.publish(
                    "bot-token",
                    "123",
                    message_id_file,
                    {"embeds": []},
                )

        self.assertEqual(message_id, "existing-message")
        update.assert_called_once()
        post.assert_not_called()

    def test_update_message_builds_a_clean_edit_url(self):
        seen = {}

        def fake_request(url, payload, method, bot_token):
            seen.update(url=url, payload=payload, method=method, bot_token=bot_token)

        with patch.object(monitor, "discord_request", side_effect=fake_request):
            monitor.update_message(
                "bot-token",
                "123",
                "message-123",
                {"embeds": []},
            )

        self.assertEqual(
            seen["url"],
            "https://discord.com/api/v10/channels/123/messages/message-123",
        )
        self.assertEqual(seen["method"], "PATCH")
        self.assertEqual(seen["bot_token"], "bot-token")

    def test_publish_replaces_message_when_saved_message_is_forbidden(self):
        with TemporaryDirectory() as temporary_directory:
            message_id_file = Path(temporary_directory) / "message-id"
            message_id_file.write_text("stale-message", encoding="utf-8")

            forbidden = HTTPError(
                "https://discord.com/api/webhooks/1/token/messages/stale-message",
                403,
                "Forbidden",
                {},
                None,
            )
            with patch.object(
                monitor, "update_message", side_effect=forbidden
            ), patch.object(
                monitor, "post_message", return_value="replacement-message"
            ) as post:
                message_id = monitor.publish(
                    "bot-token",
                    "123",
                    message_id_file,
                    {"embeds": []},
                )
            saved_message_id = message_id_file.read_text(encoding="utf-8")

        self.assertEqual(message_id, "replacement-message")
        post.assert_called_once()
        self.assertEqual(saved_message_id, "replacement-message")


if __name__ == "__main__":
    unittest.main()
