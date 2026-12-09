"""Device diagnostics and download safeguards use no remote services."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from practice_local.device import available_disk_bytes, device_info, model_directory
from practice_local.runtime import ManagedOllama, InvalidRequest, SetupRuntime, RuntimeUnavailable


class DeviceTests(unittest.TestCase):
    def test_storage_override_and_missing_ancestor(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"OLLAMA_MODELS": str(Path(directory)/"future"/"models")}):
                self.assertEqual(model_directory(), Path(directory).resolve()/"future"/"models")
                self.assertGreaterEqual(available_disk_bytes(model_directory()), 0)
                self.assertTrue(device_info()["custom_model_store"])

    def test_device_info_has_only_expected_fields(self):
        d = device_info()
        self.assertEqual(set(d), {"platform", "os", "os_version", "python", "memory_bytes", "free_bytes", "custom_model_store"})
        self.assertIn(d["platform"], ("mac", "win", "other"))

    def test_setup_never_generates(self):
        setup = SetupRuntime()
        self.assertFalse(setup.status()["ready"])
        with self.assertRaises(RuntimeUnavailable):
            setup.chat("qwen3:1.7b", [])

    def test_existing_weights_skip_download_even_low_disk(self):
        m = ManagedOllama()
        with patch.object(m, "assert_ready"), patch.object(m.client, "models", return_value=["qwen3:1.7b"]), patch("practice_local.runtime.subprocess.run") as run:
            self.assertFalse(m.pull("qwen3:1.7b"))
            run.assert_not_called()

    def test_low_disk_stops_new_download(self):
        m = ManagedOllama()
        with patch.object(m, "assert_ready"), patch.object(m.client, "models", return_value=[]), patch("practice_local.runtime.available_disk_bytes", return_value=500_000_000), patch("practice_local.runtime.subprocess.run") as run:
            with self.assertRaises(InvalidRequest):
                m.pull("qwen3:1.7b")
            run.assert_not_called()
