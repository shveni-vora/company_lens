import os
import unittest
from unittest.mock import patch

from database.mongodb import _get_config_value


class MongoDBConfigurationTests(unittest.TestCase):
    @patch("database.mongodb._get_streamlit_secret", return_value="hosted-secret")
    def test_process_environment_takes_precedence_over_hosted_secret(self, get_secret):
        with patch.dict(os.environ, {"MONGODB_URI": "environment-uri"}, clear=False):
            self.assertEqual(_get_config_value("MONGODB_URI"), "environment-uri")
        get_secret.assert_not_called()

    @patch("database.mongodb._get_streamlit_secret", return_value="hosted-secret")
    @patch.dict(os.environ, {}, clear=True)
    def test_streamlit_secret_is_used_when_environment_value_is_missing(self, get_secret):
        self.assertEqual(_get_config_value("MONGODB_URI"), "hosted-secret")
        get_secret.assert_called_once_with("MONGODB_URI")

    @patch("database.mongodb._get_streamlit_secret", return_value=None)
    @patch.dict(os.environ, {}, clear=True)
    def test_default_is_used_when_no_secret_is_configured(self, get_secret):
        self.assertEqual(
            _get_config_value("DATABASE_NAME", "Company_Lens"),
            "Company_Lens",
        )


if __name__ == "__main__":
    unittest.main()
