import unittest
from unittest.mock import patch

import app as web_app


class ChatRouteTests(unittest.TestCase):
    def setUp(self):
        web_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = web_app.app.test_client()

    def post_message(self, message, language="auto"):
        return self.client.post(
            "/chat",
            json={"message": message, "language": language},
        )

    def test_home_keeps_chat_controls_and_language_selector(self):
        response = self.client.get("/")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('option value="auto"', html)
        self.assertIn('option value="en"', html)
        self.assertIn('option value="ta"', html)
        self.assertIn('id="chatMessages"', html)
        self.assertIn('id="sendButton"', html)

    def test_every_message_is_sent_unchanged_to_the_local_chat_handler(self):
        messages = (
            "Hi",
            "What is 25 × 4?",
            "Translate hello into Tamil",
            "Show Bharathiyar's wife's photo",
            "I need motivation",
            "bharathiyar Pondicherry-la irundha kaalathula ezhudhina works enna?",
            "Explain recursion with an example",
        )
        with patch.object(
            web_app,
            "generate_chat_response",
            return_value=("A local model answer.", None),
        ) as generate:
            for message in messages:
                response = self.post_message(message)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["answer"], "A local model answer.")

        self.assertEqual(generate.call_count, len(messages))
        for call, message in zip(generate.call_args_list, messages):
            self.assertEqual(call.args[0], message)
            self.assertIsInstance(call.args[2], list)
            self.assertEqual(call.args[3], "auto")

    def test_chat_uses_selected_language_and_returns_plain_json(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            return_value=("பாரதியார் கவிஞர்.", None),
        ) as generate:
            response = self.post_message("Who is Bharathiyar?", "ta")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["answer"], "பாரதியார் கவிஞர்.")
        self.assertEqual(response.json["language"], "ta")
        self.assertEqual(generate.call_args.args[1], "ta")
        self.assertEqual(generate.call_args.args[3], "ta")
        self.assertEqual(set(response.json), {"answer", "intent", "language"})

    def test_prior_user_and_assistant_turns_are_sent_for_follow_ups(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            side_effect=[
                ("Bharathiyar wrote several major poems.", None),
                ("The second work is Panjali Sabatham.", None),
            ],
        ) as generate:
            self.post_message("Which works did Bharathiyar write?")
            response = self.post_message("What about the second one?")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(generate.call_args.args[0], "What about the second one?")
        self.assertEqual(
            generate.call_args.args[2],
            [
                {"role": "user", "content": "Which works did Bharathiyar write?"},
                {"role": "assistant", "content": "Bharathiyar wrote several major poems."},
            ],
        )

    def test_ollama_failure_is_returned_as_a_clear_service_error(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            return_value=(None, "The configured Ollama model is not installed."),
        ):
            response = self.post_message("Hello")

        self.assertEqual(response.status_code, 503)
        self.assertIn("model is not installed", response.json["answer"])

    def test_failed_turn_is_not_added_to_conversation_history(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            side_effect=[
                (None, "Ollama is unavailable."),
                ("It is available now.", None),
            ],
        ) as generate:
            self.post_message("First attempt")
            self.post_message("Retry")

        self.assertEqual(generate.call_args_list[1].args[2], [])

    def test_empty_oversized_and_non_json_messages_are_rejected(self):
        empty = self.post_message("  ")
        oversized = self.post_message("x" * 1201)
        non_json = self.client.post("/chat", data="not json")

        self.assertEqual(empty.status_code, 400)
        self.assertIn("enter a message", empty.json["answer"])
        self.assertEqual(oversized.status_code, 413)
        self.assertEqual(non_json.status_code, 415)

    def test_invalid_language_value_uses_auto_detection(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            return_value=("வணக்கம்.", None),
        ) as generate:
            response = self.client.post(
                "/chat",
                json={"message": "வணக்கம்", "language": ["invalid"]},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["language"], "ta")
        self.assertEqual(generate.call_args.args[3], "auto")

    def test_clear_chat_removes_server_side_conversation_history(self):
        with patch.object(
            web_app,
            "generate_chat_response",
            return_value=("A response.", None),
        ) as generate:
            self.post_message("Before clear")
            response = self.client.post("/clear")
            self.post_message("After clear")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["ok"])
        self.assertEqual(generate.call_args_list[1].args[2], [])

    def test_portrait_endpoint_remains_available(self):
        image = {
            "title": "Subramanya Bharathi.jpg",
            "thumbnail_url": "https://upload.wikimedia.org/example.jpg",
            "original_url": "https://upload.wikimedia.org/example.jpg",
            "source_url": "https://commons.wikimedia.org/wiki/File:Subramanya_Bharathi.jpg",
            "attribution": "Unknown author",
            "license": "Public domain",
        }
        with patch.object(web_app, "get_portrait", return_value=image):
            response = self.client.get("/portrait")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["license"], "Public domain")

    def test_ai_health_endpoint_reports_configured_local_model_status(self):
        status = {
            "ok": True,
            "ollama_running": True,
            "model_available": True,
            "model": "qwen2.5:3b",
            "error": None,
        }
        with patch.object(web_app, "get_ollama_status", return_value=status):
            response = self.client.get("/health/ai")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["model_available"])
        self.assertEqual(response.json["model"], "qwen2.5:3b")


if __name__ == "__main__":
    unittest.main()
