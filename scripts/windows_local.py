"""Start and stop this checkout's Windows processes without taking over active services."""

import ctypes
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.parse import unquote, urlsplit
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4
import webbrowser

from dotenv import dotenv_values
import pymysql
from redis import Redis

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
DATA = ROOT / ".data" / "windows"
STATE = Path(os.getenv("NEXUS_RUN_DIR", DATA / "launcher")).resolve()
ORDER = ("mysql", "redis", "qdrant", "ollama", "worker", "api", "frontend")
HTTP = build_opener(ProxyHandler({}))
PROJECT = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()[:16]


def report(message):
    print(f"[NexusAI] {message}", flush=True)


def save(path, data):
    staged = path.with_suffix(".new")
    staged.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    staged.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def started_at(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        creation, exit_at, kernel_time, user_time = (ctypes.c_uint64() for _ in range(4))
        if kernel.GetProcessTimes(ctypes.c_void_p(handle), ctypes.byref(creation), ctypes.byref(exit_at),
                                  ctypes.byref(kernel_time), ctypes.byref(user_time)) and not exit_at.value:
            return creation.value
        return None
    finally:
        kernel.CloseHandle(handle)


def owned(record):
    pid = record.get("pid")
    timestamp = record.get("created")
    return bool(pid and timestamp and started_at(pid) == timestamp)


def record_path(name):
    return STATE / f"{name}.json"


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


def get(url, parse=True):
    with HTTP.open(url, timeout=1.5) as response:
        body = response.read()
        return json.loads(body) if parse else body.decode("utf-8", errors="replace")


def binary(variable, name, *fallbacks):
    explicit = os.getenv(variable)
    path = explicit or shutil.which(name)
    options = [path] if explicit else [path, *fallbacks]
    for item in options:
        if item and Path(item).is_file():
            return str(Path(item).resolve())
    raise RuntimeError(f"缺少 {name}。请设置 {variable} 指向现有程序。")


class Local:
    def __init__(self):
        self.values = {**dotenv_values(BACKEND / ".env", encoding="utf-8"), **os.environ}
        self.db = self.endpoint("DATABASE_URL")
        self.redis = self.endpoint("REDIS_URL", "redis://127.0.0.1:6379/0")
        self.qdrant = self.endpoint("QDRANT_URL", "http://127.0.0.1:6333")
        self.ollama = self.endpoint("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        self.frontend_dist = Path(os.getenv("NEXUS_FRONTEND_DIST", FRONTEND / "dist")).resolve()
        if ROOT not in self.frontend_dist.parents:
            raise RuntimeError("前端构建目录必须在 NexusAI 项目中。")
        self.ports = {
            "mysql": self.db.port or 3306, "redis": self.redis.port or 6379,
            "qdrant": self.qdrant.port or 6333, "ollama": self.ollama.port or 11434,
            "api": int(os.getenv("NEXUS_API_PORT", "8000")),
            "frontend": int(os.getenv("NEXUS_WEB_PORT", "5173")),
        }
        if len(set(self.ports.values())) != len(self.ports) or not all(1024 <= p <= 65535 for p in self.ports.values()):
            raise RuntimeError("服务端口必须独立且在 1024–65535 范围内。")

    def endpoint(self, key, default=""):
        url = urlsplit(self.values.get(key) or default)
        if url.hostname not in {"127.0.0.1", "localhost"}:
            raise RuntimeError(f"Windows 脚本要求 {key} 指向 IPv4 本机服务。")
        return url

    def url(self, name):
        return f"http://127.0.0.1:{self.ports[name]}"

    def healthy(self, name):
        try:
            if name == "mysql":
                with pymysql.connect(host="127.0.0.1", port=self.ports[name], user=unquote(self.db.username or ""),
                                     password=unquote(self.db.password or ""), database=unquote(self.db.path.lstrip("/")),
                                     connect_timeout=1, read_timeout=1, write_timeout=1) as db:
                    with db.cursor() as cursor:
                        cursor.execute("SELECT 1")
                        return cursor.fetchone()[0] == 1
            if name == "redis":
                with Redis.from_url(self.redis.geturl(), socket_connect_timeout=1, socket_timeout=1) as client:
                    return client.ping() is True
            if name == "qdrant":
                return "ready" in get(self.url(name) + "/readyz", parse=False).lower()
            if name == "ollama":
                return bool(get(self.url(name) + "/api/version").get("version"))
            if name == "worker":
                record = read(record_path(name))
                log = STATE / f"{name}.log"
                if not owned(record) or not log.is_file():
                    return False
                with log.open(encoding="utf-8", errors="replace") as file:
                    return "Document worker started" in file.read(4096)
            if name == "api":
                body = get(self.url(name) + "/api/v1/health")
                return body.get("data", {}).get("instance") == PROJECT
            if name == "frontend":
                url = self.url(name)
                body = get(url + "/api/v1/health")
                return body.get("data", {}).get("instance") == PROJECT and "NexusAI" in get(url, parse=False)
        except Exception:
            # Actual startup failures are available in each process log.
            return False
        return False

    def spec(self, name):
        port = self.ports.get(name)
        args, directory, env, admin = [], ROOT, {}, None
        if name == "mysql":
            exe = binary("NEXUS_MYSQL_EXE", "mysqld.exe")
            data = Path(os.getenv("NEXUS_MYSQL_DATA", ROOT / ".data" / "integration-mysql")).resolve()
            password = Path(os.getenv("NEXUS_MYSQL_ADMIN_FILE", ROOT / ".data" / "integration-mysql-root.txt")).resolve()
            if not (data / "mysql").is_dir() or not password.is_file():
                raise RuntimeError("MySQL 独立数据目录或本地管理员密码文件缺失。")
            admin = {"exe": str(Path(exe).with_name("mysqladmin.exe")), "password_file": str(password), "data": str(data)}
            args = [exe, "--no-defaults", "--console", f"--datadir={data}", f"--port={port}", "--bind-address=127.0.0.1",
                    "--mysqlx=OFF", "--lower-case-table-names=1", f"--tmpdir={STATE / 'tmp'}"]
        elif name == "redis":
            exe = binary("NEXUS_REDIS_EXE", "redis-server.exe", r"D:\Redis\redis-server.exe")
            directory = Path(os.getenv("NEXUS_REDIS_DATA", DATA / "redis")).resolve()
            directory.mkdir(parents=True, exist_ok=True)
            if self.redis.password or self.redis.username or self.redis.scheme != "redis":
                raise RuntimeError("请手动启动开启认证或 TLS 的 Redis。")
            config = STATE / "redis.conf"
            config.write_text(f'bind 127.0.0.1\nprotected-mode yes\nport {port}\ndir "{directory.as_posix()}"\nappendonly yes\n', encoding="utf-8")
            args = [exe, str(config)]
        elif name == "qdrant":
            exe = binary("NEXUS_QDRANT_EXE", "qdrant.exe", ROOT / ".tools" / "qdrant" / "qdrant.exe")
            directory = Path(os.getenv("NEXUS_QDRANT_DATA", DATA / "qdrant")).resolve()
            directory.mkdir(parents=True, exist_ok=True)
            grpc = int(os.getenv("NEXUS_QDRANT_GRPC_PORT", str(port + 1)))
            if not 1024 <= grpc <= 65535 or port_open(grpc) or grpc in self.ports.values():
                raise RuntimeError(f"Qdrant gRPC 端口 {grpc} 冲突。")
            env = {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(port),
                   "QDRANT__SERVICE__GRPC_PORT": str(grpc), "QDRANT__TELEMETRY_DISABLED": "true"}
            if self.values.get("QDRANT_API_KEY"):
                # A private config file avoids recording the key in launcher state.
                raise RuntimeError("请手动启动受 API Key 保护的 Qdrant。")
            args = [exe]
        elif name == "ollama":
            exe = binary("NEXUS_OLLAMA_EXE", "ollama.exe",
                         Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
                         Path(os.getenv("ProgramFiles", "")) / "Ollama" / "ollama.exe")
            models = Path(os.getenv("OLLAMA_MODELS", r"D:\Ollama\models")).resolve()
            if not models.is_dir():
                raise RuntimeError("找不到 Ollama 模型目录，请检查 OLLAMA_MODELS。")
            env = {"OLLAMA_MODELS": str(models), "OLLAMA_HOST": f"127.0.0.1:{port}"}
            args = [exe, "serve"]
        elif name in {"worker", "api"}:
            directory = BACKEND
            args = [sys.executable, str(Path(__file__)), "python-child"]
            args += ["app.worker"] if name == "worker" else [
                "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port),
                "--no-access-log", "--timeout-graceful-shutdown", "20",
            ]
        elif name == "frontend":
            directory = FRONTEND
            args = [binary("NEXUS_NODE_EXE", "node.exe"), "node_modules/vite/bin/vite.js", "preview",
                    "--host", "127.0.0.1", "--port", str(port), "--strictPort", "--outDir", str(self.frontend_dist)]
            env = {"NEXUS_API_TARGET": self.url("api")}
        return {"name": name, "port": port, "args": args, "directory": str(directory), "env": env, "admin": admin}

    def start(self, browser):
        if not (BACKEND / ".env").is_file() or not (FRONTEND / "node_modules" / "vite").is_dir():
            raise RuntimeError("缺少 backend/.env 或前端依赖。请参照 docs/WINDOWS.md。")
        for name, port in self.ports.items():
            if port_open(port) and not self.healthy(name):
                raise RuntimeError(f"{name} 端口 {port} 已被占用或服务配置不匹配。")
        node = binary("NEXUS_NODE_EXE", "node.exe")
        if not (self.frontend_dist / "index.html").is_file():
            subprocess.run([node, "node_modules/vue-tsc/bin/vue-tsc.js", "--noEmit"], cwd=FRONTEND, check=True)
            subprocess.run([node, "node_modules/vite/bin/vite.js", "build", "--outDir", str(self.frontend_dist)], cwd=FRONTEND, check=True)
        for name in ORDER:
            existing = read(record_path(name))
            if self.healthy(name):
                report(f"{name} 已运行，继续使用")
                continue
            if name == "worker" and STATE == DATA / "launcher":
                previous = DATA / "worker.pid"
                if previous.is_file() and started_at(int(previous.read_text().strip())):
                    raise RuntimeError("发现旧的文档工作进程。请先在原启动窗口安全关闭它，以免重复启动。")
            if owned(existing):
                self.wait_for(name)
                continue
            if name == "worker":
                subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)
            spec = self.spec(name)
            spec["token"] = uuid4().hex
            spec_path = STATE / f"{name}.spec"
            save(spec_path, spec)
            save(record_path(name), {"token": spec["token"], "launching": True})
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            with (STATE / f"{name}.supervisor.log").open("ab") as log:
                subprocess.Popen([sys.executable, str(Path(__file__)), "supervise", str(spec_path)],
                                 cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=startup)
            self.wait_for(name)
            report(f"{name} 已启动")
        if browser:
            webbrowser.open(self.url("frontend"))
        report(self.url("frontend"))

    def wait_for(self, name):
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            if self.healthy(name):
                return
            if read(record_path(name)).get("failed"):
                break
            time.sleep(0.25)
        raise RuntimeError(f"{name} 未就绪，请检查 {STATE / (name + '.log')}")

    @staticmethod
    def stop():
        for name in reversed(ORDER):
            record = read(record_path(name))
            if not owned(record):
                continue
            (STATE / f"{record['token']}.stop").touch()
            deadline = time.monotonic() + (45 if name in {"worker", "api"} else 18)
            while owned(record) and time.monotonic() < deadline:
                time.sleep(0.25)
            if owned(record) or read(record_path(name)).get("failed"):
                raise RuntimeError(f"{name} 正在退出或关闭失败，请检查日志。其余依赖继续运行。")
            report(f"{name} 已关闭")
        report("本项目启动的进程已关闭。")


def supervise(path):
    spec = read(path)
    name, token = spec["name"], spec["token"]
    env = {**os.environ, **spec["env"]}
    record = {"pid": os.getpid(), "created": started_at(os.getpid()), "token": token}
    state = record_path(name)
    save(state, record)
    stop_file = STATE / f"{token}.stop"
    with (STATE / f"{name}.log").open("wb") as log:
        try:
            child = subprocess.Popen(spec["args"], cwd=spec["directory"], env=env,
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                     creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            while child.poll() is None and not stop_file.exists():
                time.sleep(0.25)
            if child.poll() is None:
                port = spec["port"]
                if name == "redis":
                    with Redis(host="127.0.0.1", port=port, socket_timeout=8) as client:
                        if client.info("server").get("process_id") != child.pid:
                            raise RuntimeError("Redis 端口与启动记录不匹配")
                        client.shutdown(save=True)
                elif name == "mysql":
                    admin = spec["admin"]
                    password = Path(admin["password_file"]).read_text(encoding="utf-8").strip()
                    with pymysql.connect(host="127.0.0.1", port=port, user="root", password=password,
                                         connect_timeout=2, read_timeout=2, write_timeout=2) as db:
                        with db.cursor() as cursor:
                            cursor.execute("SELECT @@datadir")
                            if Path(cursor.fetchone()[0]).resolve() != Path(admin["data"]).resolve():
                                raise RuntimeError("MySQL 数据目录与启动记录不匹配")
                    subprocess.run([admin["exe"], "--no-defaults", "--protocol=TCP", "-h", "127.0.0.1",
                                    "-P", str(port), "-u", "root", "shutdown"], check=True, timeout=12,
                                   env={**env, "MYSQL_PWD": password}, stdout=log, stderr=log)
                else:
                    child.send_signal(signal.CTRL_BREAK_EVENT)
                child.wait()
            save(state, {"failed": not stop_file.exists() and child.returncode != 0})
        except Exception as exc:
            report(f"{name} 管理失败 ({type(exc).__name__})")
            if "child" in locals() and child.poll() is None:
                while child.poll() is None:
                    time.sleep(1)
            save(state, {"failed": True})


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "python-child":
        sys.argv = sys.argv[2:]
        sys.path.insert(0, str(BACKEND))
        signal.signal(signal.SIGBREAK, lambda *_: signal.raise_signal(signal.SIGINT))
        runpy.run_module(sys.argv[0], run_name="__main__")
        return
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "tmp").mkdir(exist_ok=True)
    os.environ.update(TEMP=str(STATE / "tmp"), TMP=str(STATE / "tmp"), PYTHONIOENCODING="utf-8", NEXUS_RUN_DIR=str(STATE))
    if action == "supervise":
        supervise(Path(sys.argv[2]))
        return
    with (STATE / "controller.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("另一个 NexusAI 启动或关闭操作正在运行。") from exc
        try:
            if action == "start":
                Local().start("--no-browser" not in sys.argv)
            elif action == "stop":
                Local.stop()
            else:
                raise RuntimeError("请使用 start.bat 或 stop.bat。")
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError) as error:
        report(str(error))
        sys.exit(1)
