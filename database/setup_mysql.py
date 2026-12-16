"""Initialize or start the dedicated local A2 MySQL 8.0 instance (replaces setup-mysql.ps1)."""
from __future__ import annotations

import argparse
import os
import re
import secrets
import socket
import subprocess
import time
import uuid
from pathlib import Path

from mysql_ctl import ADMIN_CONFIG, CLIENT_CONFIG, INSTANCE_DIR, MY_INI, _exe, _prepend_path, resolve_mysql_bin, start_instance
from permissions import restrict_directory_acl


def _new_password() -> str:
    return "A2!a" + secrets.token_hex(32).upper()


def _write_client_config(path: Path, account: str, secret: str) -> None:
    port = _current_port(path)
    quoted = secret.replace("\\", "\\\\").replace('"', '\\"')
    path.write_text(
        f'[client]\nprotocol=TCP\nhost=127.0.0.1\nport={port}\nuser={account}\npassword="{quoted}"\n',
        encoding="utf-8",
    )


_PORT_HOLDER: dict[str, int] = {}


def _current_port(path: Path) -> int:
    return _PORT_HOLDER[str(path.parent)]


def _choose_free_port() -> int:
    for candidate in range(3307, 3318):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind(("127.0.0.1", candidate))
            except OSError:
                continue
            return candidate
    raise RuntimeError("No free loopback port in 3307-3317 for the A2 MySQL instance.")


def _invoke_client(client_exe: Path, config_path: Path, sql: str, allow_expired: bool = False) -> bool:
    cmd = [str(client_exe), f"--defaults-file={config_path}", "--connect-timeout=2", "--batch"]
    if allow_expired:
        cmd.append("--connect-expired-password")
    result = subprocess.run(cmd, input=sql.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


def setup(mysql_bin: str | None = None) -> None:
    bin_dir = resolve_mysql_bin(mysql_bin)
    _prepend_path(bin_dir)
    if CLIENT_CONFIG.is_file():
        start_instance(str(bin_dir))
        return

    server_exe = bin_dir / _exe("mysqld")
    client_exe = bin_dir / _exe("mysql")
    if not server_exe.is_file():
        raise FileNotFoundError("First-time setup needs mysqld. Pass --mysql-bin pointing to MySQL Server 8.0 bin.")
    ver = subprocess.run([str(server_exe), "--no-defaults", "--version"], capture_output=True, text=True)
    if ver.returncode != 0 or not re.search(r"\bVer 8\.0\.", ver.stdout):
        raise RuntimeError("First-time setup requires MySQL Server 8.0.")

    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    if INSTANCE_DIR.is_symlink() or not INSTANCE_DIR.is_dir():
        raise RuntimeError(f"The A2 MySQL directory must be a normal directory: {INSTANCE_DIR}")
    if any(INSTANCE_DIR.iterdir()):
        raise RuntimeError(
            f"No client.cnf was found, but {INSTANCE_DIR} is not empty. Existing files were preserved. See database/README.md."
        )
    restrict_directory_acl(INSTANCE_DIR)

    port = _choose_free_port()
    _PORT_HOLDER[str(INSTANCE_DIR)] = port
    data_dir = str(INSTANCE_DIR / "data").replace("\\", "/")
    server_log = str(INSTANCE_DIR / "mysql-error.log").replace("\\", "/")
    initial_log = INSTANCE_DIR / "initialize.log"
    MY_INI.write_text(
        f'[mysqld]\ndatadir="{data_dir}"\nlog-error="{server_log}"\nbind-address=127.0.0.1\nport={port}\nmysqlx=OFF\n',
        encoding="utf-8",
    )

    print(f"Preparing a dedicated A2 MySQL instance on 127.0.0.1:{port} ...", flush=True)
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    init_res = subprocess.run(
        [str(server_exe), f"--defaults-file={MY_INI}", "--initialize", f"--log-error={str(initial_log).replace(os.sep, '/')}"],
        creationflags=creationflags,
    )
    if init_res.returncode != 0:
        raise RuntimeError(f"MySQL initialization failed in {INSTANCE_DIR}. The existing files were preserved.")

    match = re.search(
        r"temporary password is generated for root@localhost: ([^\r\n]+)",
        initial_log.read_text(encoding="utf-8", errors="replace"),
    )
    if not match:
        raise RuntimeError(f"MySQL did not report a temporary root password in {INSTANCE_DIR}.")

    temporary_config = INSTANCE_DIR / "bootstrap.cnf"
    pending_client = INSTANCE_DIR / "client.pending.cnf"
    root_password = _new_password()
    course_password = _new_password()
    _write_client_config(temporary_config, "root", match.group(1))
    _write_client_config(ADMIN_CONFIG, "root", root_password)
    _write_client_config(pending_client, "a2_course", course_password)

    detach_flags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if os.name == "nt" else 0
    server = subprocess.Popen(
        [str(server_exe), f"--defaults-file={MY_INI}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=detach_flags,
    )

    created = False
    previous_login_file = os.environ.get("MYSQL_TEST_LOGIN_FILE")
    os.environ["MYSQL_TEST_LOGIN_FILE"] = str(INSTANCE_DIR / f"{uuid.uuid4().hex}.cnf")
    try:
        root_ready = False
        for _ in range(30):
            if server.poll() is not None:
                break
            if _invoke_client(client_exe, temporary_config, f"ALTER USER USER() IDENTIFIED BY '{root_password}';", allow_expired=True):
                root_ready = True
                break
            if _invoke_client(client_exe, ADMIN_CONFIG, "SELECT 1;"):
                root_ready = True
                break
            time.sleep(0.5)
        if not root_ready:
            raise RuntimeError(f"Could not finish root setup. See {server_log}.")

        setup_sql = (
            "CREATE DATABASE a2_re CHARACTER SET utf8mb4;\n"
            f"CREATE USER 'a2_course'@'127.0.0.1' IDENTIFIED BY '{course_password}';\n"
            "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, CREATE TEMPORARY TABLES "
            "ON a2_re.* TO 'a2_course'@'127.0.0.1';\n"
        )
        if not _invoke_client(client_exe, ADMIN_CONFIG, setup_sql):
            raise RuntimeError(f"Could not create the A2 database or course account. See {server_log}.")
        if not _invoke_client(client_exe, pending_client, "USE a2_re; SELECT 1;"):
            raise RuntimeError("Could not verify the new course account.")
        pending_client.replace(CLIENT_CONFIG)
        created = True
        print(f"A2 MySQL is ready: 127.0.0.1:{port} / a2_re (user: a2_course).", flush=True)
    finally:
        if not created and server.poll() is None:
            admin_exe = bin_dir / _exe("mysqladmin")
            if admin_exe.is_file():
                subprocess.run(
                    [str(admin_exe), f"--defaults-file={ADMIN_CONFIG}", "--connect-timeout=2", "shutdown"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.terminate()
        for sensitive in (temporary_config, initial_log):
            sensitive.unlink(missing_ok=True)
        if previous_login_file is None:
            os.environ.pop("MYSQL_TEST_LOGIN_FILE", None)
        else:
            os.environ["MYSQL_TEST_LOGIN_FILE"] = previous_login_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Initialize or start the dedicated A2 MySQL 8.0 instance.")
    parser.add_argument("--mysql-bin", default=None, help="Path to MySQL Server 8.0 bin directory.")
    args = parser.parse_args(argv)
    setup(args.mysql_bin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
