"""One-command start for Margadarsi One.

    python start.py            → set up the database (if needed) and start the app on http://127.0.0.1:8000
                                 (a new database starts with the Admin, Chairman, Director, Headmaster and
                                  Transport Manager accounts — password Margadarsi@2026, change it after signing in)
    python start.py --dev      → start the API with auto-reload and the Vite dev server (needs Node.js)
    python start.py --test     → run the backend and frontend automated tests

Works on Windows, macOS and Linux. In PyCharm: open this folder, set the interpreter to backend/.venv
(or let PyCharm create one), install backend/requirements.txt, then run start.py.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def run(cmd, cwd, env=None, check=True):
    print("›", " ".join(cmd))
    return subprocess.run(cmd, cwd=cwd, env=env or os.environ.copy(), check=check, shell=False)


def ensure_env():
    env_file = BACKEND / ".env"
    if not env_file.exists():
        import secrets
        text = (BACKEND / ".env.example").read_text(encoding="utf-8")
        text = text.replace("SECRET_KEY=change-me-in-.env-use-a-long-random-string", f"SECRET_KEY={secrets.token_urlsafe(48)}")
        env_file.write_text(text, encoding="utf-8")
        print("Created backend/.env with a fresh secret key (SQLite database).")


def ensure_deps():
    try:
        import fastapi, sqlalchemy, uvicorn  # noqa: F401
    except ImportError:
        run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], BACKEND)


def database_url() -> str:
    for line in (BACKEND / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("DATABASE_URL="):
            return line.split("=", 1)[1].strip()
    return "sqlite:///./margadarsi.db"


def main():
    args = set(sys.argv[1:])
    ensure_env()
    ensure_deps()
    if "--test" in args:
        env = os.environ.copy()
        env["DATABASE_URL"] = "sqlite:///./test_run.db"
        r1 = run([sys.executable, "-m", "pytest", "-q"], BACKEND, env, check=False).returncode
        r2 = 0
        npm = "npm.cmd" if os.name == "nt" else "npm"
        if shutil.which(npm) and (FRONTEND / "node_modules").exists():
            r2 = run([npm, "test"], FRONTEND, check=False).returncode
        sys.exit(r1 or r2)

    if database_url().startswith("sqlite"):
        run([sys.executable, "-m", "app.cli", "init"], BACKEND)
    else:
        run([sys.executable, "-m", "alembic", "upgrade", "head"], BACKEND)
        run([sys.executable, "-m", "app.cli", "init"], BACKEND)

    if "--dev" in args:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        if not (FRONTEND / "node_modules").exists():
            run([npm, "install"], FRONTEND)
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--reload", "--port", "8000"], cwd=BACKEND)
        try:
            run([npm, "run", "dev"], FRONTEND, check=False)
        finally:
            api.terminate()
        return

    if not (FRONTEND / "dist" / "index.html").exists():
        npm = "npm.cmd" if os.name == "nt" else "npm"
        if shutil.which(npm):
            run([npm, "install"], FRONTEND)
            run([npm, "run", "build"], FRONTEND)
        else:
            sys.exit("frontend/dist is missing and Node.js is not installed. Install Node.js 20+ or use the ZIP that includes the built frontend.")
    print("\n  Margadarsi One is running →  http://127.0.0.1:8000   (API docs: http://127.0.0.1:8000/docs)\n"
          "  On a phone on the same Wi-Fi, open http://<this-computer's-IP>:8000\n")
    run([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"], BACKEND, check=False)


if __name__ == "__main__":
    main()
