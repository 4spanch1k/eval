from __future__ import annotations

import json
import socket
import unittest
from urllib.error import HTTPError, URLError
from urllib.request import Request

from eval_api.clients import (
    VapiAuthenticationError,
    VapiCallNotFoundError,
    VapiConfigurationError,
    VapiConnectivityError,
    VapiHttpCallClient,
    VapiInvalidCallIdError,
    VapiRateLimitError,
    VapiResponseError,
    VapiUpstreamError,
)


class FakeResponse:
    def __init__(self, body: object, *, status: int = 200) -> None:
        self.status = status
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        del args


class RecordingOpener:
    def __init__(self, outcome: FakeResponse | BaseException) -> None:
        self.outcome = outcome
        self.calls = 0
        self.request: Request | None = None
        self.timeout: float | None = None

    def __call__(self, request: Request, *, timeout: float) -> FakeResponse:
        self.calls += 1
        self.request = request
        self.timeout = timeout
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def http_error(status: int) -> HTTPError:
    return HTTPError(
        url="https://api.vapi.ai/call/redacted",
        code=status,
        msg="upstream detail",
        hdrs=None,
        fp=None,
    )


class VapiHttpCallClientTests(unittest.TestCase):
    def test_get_call_builds_exact_get_path_auth_and_timeout(self) -> None:
        opener = RecordingOpener(FakeResponse({"id": "call-123", "status": "ended"}))
        client = VapiHttpCallClient(
            api_key="private-test-key",
            opener=opener,
            timeout_seconds=7.5,
        )

        result = client.get_call("call-123")

        self.assertEqual(result, {"id": "call-123", "status": "ended"})
        self.assertEqual(opener.calls, 1)
        assert opener.request is not None
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertEqual(opener.request.full_url, "https://api.vapi.ai/call/call-123")
        self.assertEqual(
            opener.request.get_header("Authorization"),
            "Bearer private-test-key",
        )
        self.assertEqual(opener.request.get_header("Accept"), "application/json")
        self.assertEqual(opener.timeout, 7.5)

    def test_call_id_is_path_encoded(self) -> None:
        opener = RecordingOpener(FakeResponse({"id": "call id/part"}))
        client = VapiHttpCallClient(api_key="secret", opener=opener)

        client.get_call("call id/part")

        assert opener.request is not None
        self.assertEqual(
            opener.request.full_url,
            "https://api.vapi.ai/call/call%20id%2Fpart",
        )

    def test_invalid_call_id_fails_before_http(self) -> None:
        opener = RecordingOpener(FakeResponse({"id": "must-not-run"}))
        client = VapiHttpCallClient(api_key="secret", opener=opener)

        with self.assertRaises(VapiInvalidCallIdError):
            client.get_call("   ")

        self.assertEqual(opener.calls, 0)

    def test_authentication_statuses_are_controlled_and_hide_key(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                client = VapiHttpCallClient(
                    api_key="never-expose-this-key",
                    opener=RecordingOpener(http_error(status)),
                )
                with self.assertRaises(VapiAuthenticationError) as context:
                    client.get_call("call-123")
                self.assertNotIn("never-expose-this-key", str(context.exception))
                self.assertNotIn("Authorization", str(context.exception))

    def test_not_found_rate_limit_and_server_errors_are_distinct(self) -> None:
        cases = (
            (404, VapiCallNotFoundError),
            (429, VapiRateLimitError),
            (500, VapiUpstreamError),
            (503, VapiUpstreamError),
        )
        for status, expected_error in cases:
            with self.subTest(status=status):
                client = VapiHttpCallClient(
                    api_key="secret",
                    opener=RecordingOpener(http_error(status)),
                )
                with self.assertRaises(expected_error):
                    client.get_call("call-123")

    def test_timeout_and_connectivity_errors_are_controlled(self) -> None:
        errors = (
            TimeoutError("timeout detail"),
            socket.timeout("socket timeout detail"),
            ConnectionRefusedError("connection detail"),
            URLError("network detail"),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__):
                client = VapiHttpCallClient(
                    api_key="secret",
                    opener=RecordingOpener(error),
                )
                with self.assertRaises(VapiConnectivityError) as context:
                    client.get_call("call-123")
                self.assertNotIn("detail", str(context.exception))

    def test_invalid_and_non_object_json_are_rejected(self) -> None:
        cases = (
            FakeResponse(b"not-json"),
            FakeResponse(["not", "an", "object"]),
        )
        for response in cases:
            with self.subTest(body=response.body):
                client = VapiHttpCallClient(
                    api_key="secret",
                    opener=RecordingOpener(response),
                )
                with self.assertRaises(VapiResponseError):
                    client.get_call("call-123")

    def test_missing_environment_key_fails_before_http(self) -> None:
        opener = RecordingOpener(FakeResponse({"id": "must-not-run"}))

        with self.assertRaises(VapiConfigurationError):
            VapiHttpCallClient.from_environment({}, opener=opener)

        self.assertEqual(opener.calls, 0)

    def test_secret_is_hidden_from_repr_and_configuration_errors(self) -> None:
        secret = "private-vapi-secret"
        client = VapiHttpCallClient(
            api_key=secret,
            opener=RecordingOpener(FakeResponse({"id": "call"})),
        )

        self.assertNotIn(secret, repr(client))
        with self.assertRaises(VapiConfigurationError) as context:
            VapiHttpCallClient(api_key="", opener=client.opener)
        self.assertNotIn(secret, str(context.exception))

    def test_one_fetch_per_operation_has_no_automatic_retry(self) -> None:
        opener = RecordingOpener(http_error(429))
        client = VapiHttpCallClient(api_key="secret", opener=opener)

        with self.assertRaises(VapiRateLimitError):
            client.get_call("call-123")

        self.assertEqual(opener.calls, 1)


if __name__ == "__main__":
    unittest.main()
