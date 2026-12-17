from pathlib import Path
from datetime import datetime
from urllib.request import Request, urlopen
import json
import shutil

REPOSITORY = "bombo-eg/juwairia-store"
BRANCH = "website-product-control-integrated"
ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / ".github_version"
RAW_BASE = f"https://raw.githubusercontent.com/{REPOSITORY}/{BRANCH}/"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/commits/{BRANCH}"

# Only these application files can be replaced by the pull operation.
FILES = {
    "admin/app.py": "app.py",
    "admin/updater.py": "updater.py",
    "admin/templates/base.html": "templates/base.html",
    "admin/templates/product_form.html": "templates/product_form.html",
    "admin/templates/products.html": "templates/products.html",
    "admin/templates/updates.html": "templates/updates.html",
    "supabase/website-products.sql": "supabase/website-products.sql",
}

def _read_url(url):
    request = Request(url, headers={"User-Agent": "JUWAIRIA-Local-Updater", "Accept": "application/vnd.github+json"})
    with urlopen(request, timeout=30) as response:
        return response.read()

def get_remote_version():
    payload = json.loads(_read_url(API_URL).decode("utf-8"))
    return payload["sha"]

def get_update_status():
    try:
        remote = get_remote_version()
        local = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else ""
        return {
            "ok": True,
            "local_version": local or "Not linked yet",
            "remote_version": remote,
            "update_available": bool(remote and remote != local),
            "branch": BRANCH,
        }
    except Exception as exc:
        return {
            "ok": False,
            "local_version": VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else "Not linked yet",
            "remote_version": "",
            "update_available": False,
            "branch": BRANCH,
            "error": str(exc),
        }

def pull_updates():
    remote_version = get_remote_version()
    local_version = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else ""
    if remote_version == local_version:
        return {"updated": False, "version": remote_version}

    downloads = {}
    for remote_path, local_path in FILES.items():
        downloads[local_path] = _read_url(RAW_BASE + remote_path)

    backup = ROOT / "backups" / ("github-pull-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    backup.mkdir(parents=True, exist_ok=True)

    for relative in FILES.values():
        existing = ROOT / relative
        if existing.is_file():
            saved = backup / relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(existing, saved)

    staged = []
    try:
        for relative, content in downloads.items():
            destination = ROOT / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".pull.tmp")
            temporary.write_bytes(content)
            staged.append((temporary, destination))
        for temporary, destination in staged:
            temporary.replace(destination)
        version_tmp = VERSION_FILE.with_name(VERSION_FILE.name + ".tmp")
        version_tmp.write_text(remote_version, encoding="utf-8")
        version_tmp.replace(VERSION_FILE)
    except Exception:
        for temporary, destination in staged:
            if temporary.exists():
                temporary.unlink()
        raise

    return {"updated": True, "version": remote_version, "backup": str(backup)}
