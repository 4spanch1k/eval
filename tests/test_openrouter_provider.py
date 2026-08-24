import json
import os
import socket
import unittest
from email.message import Message
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from eval_core.interfaces import LLMProvider
from eval_core.providers.errors import (
    LLMConfigurationError,
    LLMProviderError,
    LLMProviderTransientError,
)
from eval_core.providers.openrouter import (
    OpenRouterProvider,
    OpenRouterRateLimitError,
    OpenRouterResponseDiagnostics,
    _extract_content,
)


class FakeResponse:
    def __init__(self, payload: bytes | Exception, status: int = 200) -> None:
        self.payload = payload
        self.status = status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        del exc_type, exc_value, traceback

    def read(self) -> bytes:
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


class OpenRouterProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.provider = OpenRouterProvider(
            api_key="super-secret-openrouter-key",
            base_url="https://openrouter.ai/api/v1",
            model="openrouter/ox-alpha",
        )

    def test_provider_satisfies_llm_provider_protocol(self) -> None:
        self.assertIsInstance(self.provider, LLMProvider)

    def test_environment_requires_api_key_and_model(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(LLMConfigurationError):
                OpenRouterProvider.from_environment()

        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True):
            with self.assertRaisesRegex(LLMConfigurationError, "OPENROUTER_MODEL"):
                OpenRouterProvider.from_environment()

    def test_environment_model_override_and_timeout(self) -> None:
        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "test-key",
                "OPENROUTER_MODEL": "env/model",
                "OPENROUTER_TIMEOUT_SECONDS": "12.5",
            },
            clear=True,
        ):
            provider = OpenRouterProvider.from_environment(model="cli/model")

        self.assertEqual(provider.model, "cli/model")
        self.assertEqual(provider.base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(provider.timeout_seconds, 12.5)
        self.assertEqual(provider.max_tokens, 300)

    def test_builds_openai_compatible_request_and_parses_content(self) -> None:
        requests: list[tuple[object, float | None]] = []

        def fake_urlopen(request: object, timeout: float | None = None) -> FakeResponse:
            requests.append((request, timeout))
            return FakeResponse(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": '{"ok":true}',
                                    "reasoning": "ignored",
                                }
                            }
                        ]
                    }
                ).encode("utf-8")
            )

        with patch("eval_core.providers.openrouter.urlopen", side_effect=fake_urlopen):
            content = self.provider.generate_structured(prompt="hello", schema={})

        self.assertEqual(content, '{"ok":true}')
        self.assertEqual(len(requests), 1)
        request, timeout = requests[0]
        self.assertEqual(timeout, 30.0)
        assert hasattr(request, "get_header")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {self.provider.api_key}")
        self.assertEqual(request.full_url, "https://openrouter.ai/api/v1/chat/completions")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "openrouter/ox-alpha")
        self.assertEqual(payload["messages"][1]["content"], "hello")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["max_tokens"], 300)

    def test_environment_max_tokens_override_is_sent_in_request(self) -> None:
        requests: list[object] = []

        def fake_urlopen(request: object, timeout: float | None = None) -> FakeResponse:
            del timeout
            requests.append(request)
            return FakeResponse(
                b'{"choices":[{"message":{"content":"{\\"ok\\":true}"}}]}'
            )

        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "test-key",
                "OPENROUTER_MODEL": "openrouter/ox-alpha",
                "OPENROUTER_MAX_TOKENS": "1000",
            },
            clear=True,
        ):
            provider = OpenRouterProvider.from_environment()

        with patch("eval_core.providers.openrouter.urlopen", side_effect=fake_urlopen):
            provider.generate_structured(prompt="hello", schema={})

        self.assertEqual(provider.max_tokens, 1000)
        request = requests[0]
        assert hasattr(request, "data")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["max_tokens"], 1000)

    def test_environment_rejects_invalid_max_tokens(self) -> None:
        for value in ("", "not-an-integer", "0", "-1"):
            with self.subTest(value=value), patch.dict(
                os.environ,
                {
                    "OPENROUTER_API_KEY": "test-key",
                    "OPENROUTER_MODEL": "openrouter/ox-alpha",
                    "OPENROUTER_MAX_TOKENS": value,
                },
                clear=True,
            ):
                with self.assertRaisesRegex(
                    LLMConfigurationError,
                    "OPENROUTER_MAX_TOKENS",
                ):
                    OpenRouterProvider.from_environment()

    def test_extract_content_rejects_malformed_response(self) -> None:
        malformed_payloads = (
            "not-json",
            json.dumps({"choices": []}),
            json.dumps({"choices": [{"message": {"content": ""}}]}),
        )
        for raw_payload in malformed_payloads:
            with self.subTest(raw_payload=raw_payload):
                if raw_payload == "not-json":
                    with patch(
                        "eval_core.providers.openrouter.urlopen",
                        return_value=FakeResponse(raw_payload.encode("utf-8")),
                    ):
                        with self.assertRaises(LLMProviderError):
                            self.provider.generate_structured(prompt="test", schema={})
                else:
                        with self.assertRaises(LLMProviderError):
                            _extract_content(json.loads(raw_payload))

    def test_diagnostic_reports_metadata_without_content_or_reasoning(self) -> None:
        payload = {
            "model": "stealth/ox-alpha",
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "reasoning": "PRIVATE REASONING TEXT",
                        "reasoning_details": [{"text": "PRIVATE DETAILS"}],
                        "tool_calls": [{"id": "private-tool-id"}],
                        "refusal": None,
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 123,
                "completion_tokens": 300,
                "total_tokens": 423,
                "completion_tokens_details": {"reasoning_tokens": 290},
            },
        }
        with patch(
            "eval_core.providers.openrouter.urlopen",
            return_value=FakeResponse(json.dumps(payload).encode("utf-8")),
        ):
            diagnostics = self.provider.diagnose_structured(
                prompt="PRIVATE PROMPT TEXT",
                schema={},
            )

        self.assertIsInstance(diagnostics, OpenRouterResponseDiagnostics)
        self.assertEqual(diagnostics.http_status, 200)
        self.assertTrue(diagnostics.response_json_valid)
        self.assertEqual(diagnostics.response_model, "stealth/ox-alpha")
        self.assertEqual(diagnostics.choices_count, 1)
        self.assertEqual(diagnostics.finish_reason, "length")
        self.assertEqual(
            diagnostics.message_keys,
            ("content", "reasoning", "reasoning_details", "refusal", "role", "tool_calls"),
        )
        self.assertEqual(diagnostics.content_status, "null")
        self.assertEqual(diagnostics.content_type, "null")
        self.assertIsNone(diagnostics.content_char_length)
        self.assertTrue(diagnostics.reasoning_present)
        self.assertTrue(diagnostics.reasoning_details_present)
        self.assertTrue(diagnostics.tool_calls_present)
        self.assertTrue(diagnostics.refusal_present)
        self.assertEqual(diagnostics.prompt_tokens, 123)
        self.assertEqual(diagnostics.completion_tokens, 300)
        self.assertEqual(diagnostics.total_tokens, 423)
        self.assertEqual(diagnostics.reasoning_tokens, 290)
        self.assertEqual(diagnostics.request_max_tokens, 300)
        self.assertIsNone(diagnostics.request_max_completion_tokens)
        self.assertFalse(diagnostics.reasoning_config_explicit)
        rendered = repr(diagnostics)
        for secret in (
            self.provider.api_key,
            "PRIVATE PROMPT TEXT",
            "PRIVATE REASONING TEXT",
            "PRIVATE DETAILS",
            "private-tool-id",
        ):
            self.assertNotIn(secret, rendered)

    def test_diagnostic_marks_invalid_json_without_exposing_raw_body(self) -> None:
        with patch(
            "eval_core.providers.openrouter.urlopen",
            return_value=FakeResponse(b"PRIVATE RAW RESPONSE"),
        ):
            diagnostics = self.provider.diagnose_structured(
                prompt="PRIVATE PROMPT TEXT",
                schema={},
            )

        self.assertFalse(diagnostics.response_json_valid)
        self.assertEqual(diagnostics.http_status, 200)
        self.assertEqual(diagnostics.content_status, "unavailable")
        rendered = repr(diagnostics)
        self.assertNotIn("PRIVATE RAW RESPONSE", rendered)
        self.assertNotIn("PRIVATE PROMPT TEXT", rendered)

    def test_http_401_is_permanent_and_does_not_leak_secret(self) -> None:
        error = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            401,
            "Unauthorized",
            None,
            None,
        )
        with patch("eval_core.providers.openrouter.urlopen", side_effect=error):
            with self.assertRaises(LLMProviderError) as raised:
                self.provider.generate_structured(prompt="private prompt", schema={})

        self.assertNotIsInstance(raised.exception, LLMProviderTransientError)
        self.assertNotIn(self.provider.api_key, str(raised.exception))
        self.assertNotIn("private prompt", str(raised.exception))
        cause = raised.exception.__cause__
        if isinstance(cause, HTTPError):
            cause.close()

    def test_http_429_surfaces_safe_rate_limit_headers_without_retry(self) -> None:
        headers = Message()
        headers["Retry-After"] = "42"
        headers["X-RateLimit-Limit"] = "100"
        headers["X-RateLimit-Remaining"] = "0"
        headers["X-RateLimit-Reset"] = "1724515200"
        headers["Authorization"] = f"Bearer {self.provider.api_key}"
        error = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            429,
            "Too Many Requests",
            headers,
            None,
        )
        with patch(
            "eval_core.providers.openrouter.urlopen",
            side_effect=error,
        ) as urlopen_mock:
            with self.assertRaises(OpenRouterRateLimitError) as raised:
                self.provider.generate_structured(prompt="private prompt", schema={})

        self.assertIsInstance(raised.exception, LLMProviderTransientError)
        self.assertEqual(raised.exception.http_status, 429)
        self.assertEqual(raised.exception.metadata.retry_after, "42")
        self.assertEqual(raised.exception.metadata.limit, "100")
        self.assertEqual(raised.exception.metadata.remaining, "0")
        self.assertEqual(raised.exception.metadata.reset, "1724515200")
        self.assertEqual(urlopen_mock.call_count, 1)
        rendered = repr(raised.exception)
        self.assertNotIn(self.provider.api_key, rendered)
        self.assertNotIn("Authorization", rendered)
        self.assertNotIn("private prompt", rendered)
        error.close()

    def test_http_429_handles_absent_rate_limit_headers(self) -> None:
        error = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            429,
            "Too Many Requests",
            None,
            None,
        )
        with patch("eval_core.providers.openrouter.urlopen", side_effect=error):
            with self.assertRaises(OpenRouterRateLimitError) as raised:
                self.provider.generate_structured(prompt="test", schema={})

        self.assertIsNone(raised.exception.metadata.retry_after)
        self.assertIsNone(raised.exception.metadata.limit)
        self.assertIsNone(raised.exception.metadata.remaining)
        self.assertIsNone(raised.exception.metadata.reset)
        error.close()

    def test_equivalent_rate_limit_header_names_are_supported(self) -> None:
        headers = Message()
        headers["RateLimit-Limit"] = "200"
        headers["RateLimit-Remaining"] = "5"
        headers["RateLimit-Reset"] = "60"
        error = HTTPError(
            "https://openrouter.ai/api/v1/chat/completions",
            429,
            "Too Many Requests",
            headers,
            None,
        )
        with patch("eval_core.providers.openrouter.urlopen", side_effect=error):
            with self.assertRaises(OpenRouterRateLimitError) as raised:
                self.provider.generate_structured(prompt="test", schema={})

        self.assertEqual(raised.exception.metadata.limit, "200")
        self.assertEqual(raised.exception.metadata.remaining, "5")
        self.assertEqual(raised.exception.metadata.reset, "60")
        error.close()

    def test_http_5xx_behavior_remains_transient(self) -> None:
        for status in (500, 503):
            with self.subTest(status=status):
                error = HTTPError(
                    "https://openrouter.ai/api/v1/chat/completions",
                    status,
                    "failure",
                    None,
                    None,
                )
                with patch("eval_core.providers.openrouter.urlopen", side_effect=error):
                    with self.assertRaises(LLMProviderTransientError):
                        self.provider.generate_structured(prompt="test", schema={})
                error.close()

    def test_timeout_and_connection_failures_are_transient(self) -> None:
        failures: tuple[Exception, ...] = (
            TimeoutError("timeout detail"),
            socket.timeout("socket timeout detail"),
            ConnectionRefusedError("connection detail"),
            URLError(OSError("dns detail")),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                with patch(
                    "eval_core.providers.openrouter.urlopen",
                    side_effect=failure,
                ):
                    with self.assertRaises(LLMProviderTransientError):
                        self.provider.generate_structured(prompt="test", schema={})

    def test_provider_does_not_retry_internally(self) -> None:
        with patch(
            "eval_core.providers.openrouter.urlopen",
            side_effect=TimeoutError("timeout detail"),
        ) as urlopen_mock:
            with self.assertRaises(LLMProviderTransientError):
                self.provider.generate_structured(prompt="test", schema={})

        self.assertEqual(urlopen_mock.call_count, 1)


if __name__ == "__main__":
    unittest.main()
