from pathlib import Path
import importlib.util
_s = importlib.util.spec_from_file_location("model_tests_check", Path(__file__).resolve().parents[2] / "check.py"); _m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
def check_fix(workdir, original):
    return _m.check_task(workdir, original, Path(__file__).resolve().parent / "hidden_tests" / "test_hidden.py")
