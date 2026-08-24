import os
import socket
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from eval_core.providers.deepseek import DeepSeekProvider, _extract_content
from eval_core.providers.errors import LLMProviderError, LLMProviderTransientError


class RaisingResponse:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        del exc_type, exc_value, traceback

    def read(self) -> bytes:
        raise self.error


class DeepSeekProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.provider = DeepSeekProvider(
            api_key="super-secret-api-key",
            base_url="https://api.deepseek.com",
            model="deepseek-v4-flash",
        )

    def test_provider_uses_deepseek_flash_defaults_from_environment(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DEEPSEEK_API_KEY": "test-key",
                "OPENROUTER_MAX_TOKENS": "1000",
            },
            clear=True,
        ):
            provider = DeepSeekProvider.from_environment()

        self.assertEqual(provider.base_url, "https://api.deepseek.com")
        self.assertEqual(provider.model, "deepseek-v4-flash")
        self.assertEqual(provider.timeout_seconds, 30.0)

    def test_extracts_json_content_from_openai_compatible_response(self) -> None:
        content = _extract_content(
            {"choices": [{"message": {"content": '{"message":"Где мой заказ?"}'}}]}
        )

        self.assertEqual(content, '{"message":"Где мой заказ?"}')

    def test_rejects_response_without_message_content(self) -> None:
        with self.assertRaises(LLMProviderError):
            _extract_content({"choices": [{"message": {"content": ""}}]})

    def test_read_timeout_becomes_transient_provider_error(self) -> None:
        with patch(
            "eval_core.providers.deepseek.urlopen",
            return_value=RaisingResponse(TimeoutError("raw timeout detail")),
        ):
            with self.assertRaisesRegex(
                LLMProviderTransientError,
                "DeepSeek request timed out",
            ):
                self.provider.generate_structured(prompt="test", schema={})

    def test_socket_timeout_becomes_transient_provider_error(self) -> None:
        with patch(
            "eval_core.providers.deepseek.urlopen",
            return_value=RaisingResponse(socket.timeout("socket detail")),
        ):
            with self.assertRaises(LLMProviderTransientError):
                self.provider.generate_structured(prompt="test", schema={})

    def test_connection_failure_becomes_transient_provider_error(self) -> None:
        for error in (
            ConnectionResetError("reset detail"),
            ConnectionRefusedError("refused detail"),
            URLError(OSError("temporary DNS detail")),
        ):
            with self.subTest(error=type(error).__name__):
                with patch(
                    "eval_core.providers.deepseek.urlopen",
                    side_effect=error,
                ):
                    with self.assertRaises(LLMProviderTransientError):
                        self.provider.generate_structured(prompt="test", schema={})

    def test_http_5xx_becomes_transient_provider_error(self) -> None:
        error = HTTPError(
            "https://api.deepseek.com/chat/completions",
            503,
            "Service Unavailable",
            None,
            None,
        )
        with patch("eval_core.providers.deepseek.urlopen", side_effect=error):
            with self.assertRaisesRegex(LLMProviderTransientError, "HTTP 503") as raised:
                self.provider.generate_structured(prompt="test", schema={})
        cause = raised.exception.__cause__
        if isinstance(cause, HTTPError):
            cause.close()

    def test_permanent_http_error_does_not_leak_api_key_or_authorization(self) -> None:
        error = HTTPError(
            "https://api.deepseek.com/chat/completions",
            401,
            "Unauthorized",
            None,
            None,
        )
        with patch("eval_core.providers.deepseek.urlopen", side_effect=error):
            with self.assertRaises(LLMProviderError) as raised:
                self.provider.generate_structured(prompt="private request", schema={})

        message = str(raised.exception)
        self.assertNotIsInstance(raised.exception, LLMProviderTransientError)
        self.assertNotIn(self.provider.api_key, message)
        self.assertNotIn("Authorization", message)
        self.assertNotIn("private request", message)
        cause = raised.exception.__cause__
        if isinstance(cause, HTTPError):
            cause.close()


if __name__ == "__main__":
    unittest.main()
