import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lens"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulation"))


class ImportSmokeTests(unittest.TestCase):
    def test_core_modules_import(self):
        import harvest_debt_sim
        import independent_checks
        import planning
        import sector_sim
        import tlsparse
        import pgpparse
        import x509scan
        import cbom


if __name__ == "__main__":
    unittest.main()
