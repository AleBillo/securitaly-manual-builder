import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parents[1]
# In the Windows distribution the application and working data are siblings.
RELEASE_ROOT = PROJECT_ROOT.parent if PROJECT_ROOT.name == "app" and (PROJECT_ROOT / "avvio.pyw").is_file() else PROJECT_ROOT
WORKSPACE_DATA_ROOT = RELEASE_ROOT / "data"
GUIDE_PATH = RELEASE_ROOT / "Guida_Manual_Builder.pdf"
USER_DATA_ROOT = Path(
    os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
) / "Securitaly" / "ManualBuilder"
DATA_ROOT = Path(
    os.environ.get(
        "SECURITALY_MANUAL_BUILDER_DATA",
        str(WORKSPACE_DATA_ROOT if WORKSPACE_DATA_ROOT.is_dir() else USER_DATA_ROOT),
    )
).expanduser()
PROJECTS_DIR = DATA_ROOT / "projects"
OUTPUT_DIR = DATA_ROOT / "output"
DEFAULT_TEMPLATE_DIR = PACKAGE_ROOT / "resources" / "templates" / "default"
DEFAULT_THEME_PATH = DEFAULT_TEMPLATE_DIR / "theme.json"
