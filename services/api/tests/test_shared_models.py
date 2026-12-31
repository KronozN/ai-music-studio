import subprocess
import sys

CHECK = """
import sys
import ams_db.models
loaded = {name.split(".")[0] for name in sys.modules}
print(sorted(loaded & {"app", "fastapi", "starlette", "pydantic_settings"}))
"""


def test_the_shared_models_load_without_the_api():
    """The worker uses these models, so they must never pull in the web layer (ADR-0021)."""
    result = subprocess.run(
        [sys.executable, "-c", CHECK], capture_output=True, text=True, check=True, timeout=30
    )
    assert result.stdout.strip() == "[]"
