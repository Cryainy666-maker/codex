"""Version-gate reporting stays read-only until native evidence exists."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


BASE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("sound_workflow", BASE / "scripts/sound_workflow.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class VersionAdaptationTests(unittest.TestCase):
    def test_unknown_profile_is_read_only(self):
        result = MODULE.adaptation_status({'editor_version': '12.0', 'native_layout_profile': 'unknown'})
        self.assertEqual(result['status'], 'UNVERIFIED_LAYOUT_PROFILE')
        self.assertEqual(result['write_gate'], 'read_only')

    def test_known_profile_still_requires_native_reopen(self):
        result = MODULE.adaptation_status({'editor_version': '11.7.0', 'native_layout_profile': 'jianying_11_7_current4'})
        self.assertEqual(result['status'], 'PROFILE_REGISTERED_NATIVE_REOPEN_REQUIRED')
        self.assertEqual(result['write_gate'], 'native_probe_required')


if __name__ == "__main__":
    unittest.main()
