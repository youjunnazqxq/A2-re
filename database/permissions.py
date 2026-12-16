"""Protect local course data without requiring a PowerShell host."""
import csv
import ctypes
import os
import stat
import subprocess
from pathlib import Path


def restrict_directory_acl(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError(f"Expected a normal directory, not a link or junction: {path}")
    if os.name != "nt":
        path.chmod(0o700)
        return

    # Replace the entire DACL: removing inheritance alone leaves explicit grants intact.
    identity = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"])
    _, sid = next(csv.reader([identity.decode("ascii", errors="replace").strip()]))
    rules = f"D:P(A;OICI;FA;;;{sid})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    descriptor = ctypes.c_void_p()
    if not security.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        rules, 1, ctypes.byref(descriptor), None
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        present, defaulted = ctypes.c_int(), ctypes.c_int()
        dacl = ctypes.c_void_p()
        if not security.GetSecurityDescriptorDacl(
            descriptor, ctypes.byref(present), ctypes.byref(dacl), ctypes.byref(defaulted)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        if not present.value or not dacl:
            raise RuntimeError("Missing access rules for the course directory")
        # SE_FILE_OBJECT, PROTECTED_DACL_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        error = security.SetNamedSecurityInfoW(str(path), 1, 0x80000004, None, None, dacl, None)
        if error:
            raise ctypes.WinError(error)
    finally:
        ctypes.windll.kernel32.LocalFree(descriptor)
