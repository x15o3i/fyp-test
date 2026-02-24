import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# NOTE: The environment lacks heavy dependencies like fastapi, cv2, and numpy.
# We mock them in sys.modules to allow importing the logic from backend/main.py
# without requiring these binary packages to be installed.

mock_fastapi = MagicMock()

class HTTPException(Exception):
    """Mock HTTPException for testing purposes when fastapi is not installed."""
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail
    def __str__(self):
        return f"HTTPException(status_code={self.status_code}, detail={self.detail})"

mock_fastapi.HTTPException = HTTPException

# Mock the FastAPI app and its decorators
def mock_decorator(*args, **kwargs):
    def wrapper(f):
        return f
    return wrapper

app_mock = MagicMock()
app_mock.post = mock_decorator
app_mock.get = mock_decorator
app_mock.middleware = mock_decorator
mock_fastapi.FastAPI.return_value = app_mock

sys.modules["fastapi"] = mock_fastapi
sys.modules["fastapi.middleware.cors"] = MagicMock()
sys.modules["skimage"] = MagicMock()
sys.modules["skimage.metrics"] = MagicMock()
sys.modules["numpy"] = MagicMock()
sys.modules["cv2"] = MagicMock()

# Now import the function to test
# Ensure the backend directory is in the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main import save_roi_config, ROI_CONFIGS

class TestSaveConfig(unittest.IsolatedAsyncioTestCase):
    """Test suite for the save-config endpoint logic."""

    def setUp(self):
        # Safety: Mock open to prevent any accidental file modification
        # Although current implementation only updates in-memory dict,
        # the docstring warns about file modification.
        self.patcher = patch("builtins.open", MagicMock())
        self.mock_open = self.patcher.start()

    def tearDown(self):
        self.patcher.stop()

    async def test_save_roi_config_success(self):
        """Test that a valid ROI configuration is saved correctly."""
        bank_id = "test_bank_success"
        roi_config = {
            "header": {"y1": 0.0, "y2": 0.1, "x1": 0.0, "x2": 1.0},
            "amount": {"y1": 0.2, "y2": 0.3, "x1": 0.3, "x2": 0.7}
        }

        response = await save_roi_config(bank_id, roi_config)

        self.assertEqual(response["bank_id"], bank_id)
        self.assertEqual(ROI_CONFIGS[bank_id], roi_config)
        self.assertIn(f"successfully for '{bank_id}'", response["message"])
        self.assertEqual(response["config"], roi_config)

    async def test_save_roi_config_missing_header(self):
        """Test that missing 'header' key raises 422 error."""
        bank_id = "test_bank_no_header"
        roi_config = {
            "amount": {"y1": 0.2, "y2": 0.3, "x1": 0.3, "x2": 0.7}
        }

        with self.assertRaises(HTTPException) as cm:
            await save_roi_config(bank_id, roi_config)

        self.assertEqual(cm.exception.status_code, 422)
        self.assertIn("ROI config must have keys", cm.exception.detail)

    async def test_save_roi_config_missing_amount(self):
        """Test that missing 'amount' key raises 422 error."""
        bank_id = "test_bank_no_amount"
        roi_config = {
            "header": {"y1": 0.0, "y2": 0.1, "x1": 0.0, "x2": 1.0}
        }

        with self.assertRaises(HTTPException) as cm:
            await save_roi_config(bank_id, roi_config)

        self.assertEqual(cm.exception.status_code, 422)
        self.assertIn("ROI config must have keys", cm.exception.detail)

    async def test_save_roi_config_missing_coords(self):
        """Test that missing coordinates within a region raise 422 error."""
        bank_id = "test_bank_missing_coords"
        # Missing 'x2' in amount
        roi_config = {
            "header": {"y1": 0.0, "y2": 0.1, "x1": 0.0, "x2": 1.0},
            "amount": {"y1": 0.2, "y2": 0.3, "x1": 0.3}
        }

        with self.assertRaises(HTTPException) as cm:
            await save_roi_config(bank_id, roi_config)

        self.assertEqual(cm.exception.status_code, 422)
        self.assertIn("Region 'amount' must have coordinates", cm.exception.detail)

if __name__ == "__main__":
    unittest.main()
