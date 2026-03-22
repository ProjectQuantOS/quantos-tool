from fastapi import FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from pathlib import Path
import subprocess
import sys
import os
import shlex

API_KEY_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_NAME)

BASE_PATH = Path.home() / "quantos" / "repos" / "quantos-core"


def verify_api_key(api_key: str = Security(api_key_header)):
    expected_key = os.environ.get("TOOL_SERVER_KEY")
    if not expected_key or api_key != expected_key:
        raise HTTPException(status_code=403, detail="Invalid API Key")


app = FastAPI(dependencies=[Security(verify_api_key)])


class WriteRequest(BaseModel):
    rel_path: str
    content: str


class ReadRequest(BaseModel):
    rel_path: str


def _safe(path: Path) -> Path:
    p = path.resolve()
    if BASE_PATH not in p.parents and p != BASE_PATH:
        raise ValueError("path outside SAFE zone")
    return p


@app.get("/ping")
def ping():
    return {"pong": "ok"}


@app.post("/fs_read")
def fs_read(req: ReadRequest):
    p = _safe(BASE_PATH / req.rel_path)
    return {"content": p.read_text()}


@app.post("/fs_write")
def fs_write(req: WriteRequest):
    p = _safe(BASE_PATH / req.rel_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(req.content)
    return {"status": "written", "bytes": len(req.content)}


@app.post("/run_tests")
def run_tests(test_file: str = ""):
    target = _safe(BASE_PATH / test_file) if test_file else BASE_PATH
    res = subprocess.run(
        [sys.executable, "-m", "pytest", str(target)],
        cwd=BASE_PATH,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return {
        "code": res.returncode,
        "stdout": res.stdout[-4000:],
        "stderr": res.stderr[-4000:],
    }


@app.get("/health")
def health():
    return {"status": "alive"}


ALLOWED_GIT = {"status", "add", "commit", "push", "pull", "log", "diff"}


@app.get("/echo")
def echo(msg: str):
    return {"echo": msg}


@app.post("/git")
def git_cmd(rel_repo: str, sub_cmd: str):
    repo_path = _safe(BASE_PATH / rel_repo)
    parts = shlex.split(sub_cmd)
    if not parts or parts[0] not in ALLOWED_GIT:
        return {"error": f"git sub-command not allowed: {parts[:1]}"}

    res = subprocess.run(
        ["git", *parts],
        cwd=repo_path,
        capture_output=True,
        text=True,
        timeout=20,
    )
    return {
        "code": res.returncode,
        "stdout": res.stdout[-4000:],
        "stderr": res.stderr[-4000:],
    }
