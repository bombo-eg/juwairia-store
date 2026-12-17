from pathlib import Path
from datetime import datetime
from urllib.request import Request, urlopen
import base64
import json
import shutil
import subprocess

REPOSITORY = "bombo-eg/juwairia-store"
BRANCH = "website-product-control-integrated"
ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / ".github_version"
API_BASE = f"https://api.github.com/repos/{REPOSITORY}"

FILES = {
    "admin/app.py": "app.py",
    "admin/updater.py": "updater.py",
    "admin/templates/base.html": "templates/base.html",
    "admin/templates/product_form.html": "templates/product_form.html",
    "admin/templates/products.html": "templates/products.html",
    "admin/templates/updates.html": "templates/updates.html",
    "supabase/website-products.sql": "supabase/website-products.sql",
}

def _github_token():
    # Reuse the user's existing GitHub CLI or Git Credential Manager login.
    try:
        result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except Exception:
        pass
    try:
        result = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                if line.startswith("password="):
                    return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return ""

def _api_get(url):
    headers = {
        "User-Agent": "JUWAIRIA-Local-Updater",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = _github_token()
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(url, headers=headers)
    with urlopen(req, timeout=40) as response:
        return response.read()

def get_remote_version():
    payload = json.loads(_api_get(API_BASE + "/commits/" + BRANCH).decode("utf-8"))
    return payload["sha"]

def _download_repo_file(path, ref):
    url = API_BASE + "/contents/" + path + "?ref=" + ref
    payload = json.loads(_api_get(url).decode("utf-8"))
    if payload.get("encoding") != "base64" or not payload.get("content"):
        raise RuntimeError("GitHub did not return file content for " + path)
    return base64.b64decode(payload["content"])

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
        downloads[local_path] = _download_repo_file(remote_path, remote_version)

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
