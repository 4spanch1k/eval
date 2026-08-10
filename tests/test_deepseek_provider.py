import os
import unittest
from unittest.mock import patch

from eval_core.providers.deepseek import DeepSeekProvider, LLMProviderError, _extract_content


class DeepSeekProviderTests(unittest.TestCase):
    def test_provider_uses_deepseek_flash_defaults_from_environment(self) -> None:
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test-key"}, clear=True):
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


if __name__ == "__main__":
    unittest.main()
