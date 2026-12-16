"""Manage the local A2 MySQL 8.0 instance (replaces mysql.ps1)."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

INSTANCE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "A2-MySQL"
CLIENT_CONFIG = INSTANCE_DIR / "client.cnf"
ADMIN_CONFIG = INSTANCE_DIR / "admin.cnf"
MY_INI = INSTANCE_DIR / "my.ini"


def resolve_mysql_bin(mysql_bin: str | None = None) -> Path:
    if mysql_bin:
        bin_dir = Path(mysql_bin).resolve()
        if not (bin_dir / _exe("mysql")).is_file():
            raise FileNotFoundError(f"mysql executable was not found in --mysql-bin: {bin_dir}")
        return bin_dir
    found = shutil.which("mysql")
    if found:
        return Path(found).resolve().parent
    default_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "MySQL" / "MySQL Server 8.0" / "bin"
    if (default_dir / _exe("mysql")).is_file():
        return default_dir
    raise FileNotFoundError("Install MySQL Server 8.0 or pass --mysql-bin pointing to its bin folder.")


def _exe(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def _prepend_path(bin_dir: Path) -> None:
    current = os.environ.get("PATH", "")
    first = current.split(os.pathsep, 1)[0] if current else ""
    if first != str(bin_dir):
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{current}" if current else str(bin_dir)


def _require_client_config() -> None:
    if not CLIENT_CONFIG.is_file():
        raise FileNotFoundError(
            f"Missing local MySQL configuration: {CLIENT_CONFIG}. Run setup_mysql.py or run.py first."
        )


def test_course_connection(bin_dir: Path | None = None) -> bool:
    if not CLIENT_CONFIG.is_file():
        return False
    mysql_exe = str((bin_dir or resolve_mysql_bin()) / _exe("mysql"))
    result = subprocess.run(
        [mysql_exe, f"--defaults-file={CLIENT_CONFIG}", "--connect-timeout=2", "--database=a2_re", "--execute=SELECT 1"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def start_instance(mysql_bin: str | None = None) -> None:
    _require_client_config()
    bin_dir = resolve_mysql_bin(mysql_bin)
    _prepend_path(bin_dir)
    if test_course_connection(bin_dir):
        print("A2 MySQL is already running.", flush=True)
        return
    if not MY_INI.is_file():
        raise RuntimeError(
            "Cannot connect with client.cnf. Check that the configured MySQL server and a2_re database are available."
        )
    mysqld_exe = bin_dir / _exe("mysqld")
    if not mysqld_exe.is_file():
        raise FileNotFoundError(f"mysqld executable was not found in {bin_dir}")
    creationflags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0
    proc = subprocess.Popen(
        [str(mysqld_exe), f"--defaults-file={MY_INI}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    for _ in range(30):
        time.sleep(0.5)
        if test_course_connection(bin_dir):
            print("A2 MySQL is ready.", flush=True)
            return
        if proc.poll() is not None:
            break
    raise RuntimeError(f"Startup failed. See {INSTANCE_DIR / 'mysql-error.log'}")


def stop_instance(mysql_bin: str | None = None) -> int:
    _require_client_config()
    bin_dir = resolve_mysql_bin(mysql_bin)
    mysqladmin_exe = bin_dir / _exe("mysqladmin")
    result = subprocess.run([str(mysqladmin_exe), f"--defaults-file={ADMIN_CONFIG}", "shutdown"])
    return result.returncode


def status_instance(mysql_bin: str | None = None) -> int:
    _require_client_config()
    bin_dir = resolve_mysql_bin(mysql_bin)
    mysql_exe = bin_dir / _exe("mysql")
    result = subprocess.run([
        str(mysql_exe),
        f"--defaults-file={CLIENT_CONFIG}",
        "--database=a2_re",
        "--execute=SELECT VERSION() AS version, DATABASE() AS db, CURRENT_USER() AS account, @@port AS port;",
    ])
    return result.returncode


def connect_instance(mysql_bin: str | None = None) -> int:
    _require_client_config()
    bin_dir = resolve_mysql_bin(mysql_bin)
    mysql_exe = bin_dir / _exe("mysql")
    result = subprocess.run([str(mysql_exe), f"--defaults-file={CLIENT_CONFIG}", "--database=a2_re"])
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage the local A2 MySQL 8.0 instance.")
    parser.add_argument("action", nargs="?", default="connect", choices=("connect", "start", "stop", "status"))
    parser.add_argument("--mysql-bin", default=None, help="Path to MySQL Server 8.0 bin directory.")
    args = parser.parse_args(argv)
    if args.action == "start":
        start_instance(args.mysql_bin)
        return 0
    if args.action == "stop":
        return stop_instance(args.mysql_bin)
    if args.action == "status":
        return status_instance(args.mysql_bin)
    return connect_instance(args.mysql_bin)


if __name__ == "__main__":
    raise SystemExit(main())
