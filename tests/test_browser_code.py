import subprocess
import unittest

from tests.helpers import WEB_TESTS


class BrowserCodeTests(unittest.TestCase):
    def test_fleet_placement_and_decoding(self):
        """Runs tests/web/client.test.mjs (fleet validation lives in the browser)."""
        done = subprocess.run(["node", "--test", str(WEB_TESTS / "client.test.mjs")],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
