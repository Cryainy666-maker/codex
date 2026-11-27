"""Expose the bundled localization tests to root discovery without package writes."""
import importlib.util
import sys
from pathlib import Path

parent=Path(__file__).resolve().parents[1]/'references/localization/scripts'
sys.path.insert(0,str(parent))
spec=importlib.util.spec_from_file_location('bundled_localization_tests',parent/'test_localization.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def load_tests(loader,tests,pattern):
    return loader.loadTestsFromModule(module)
