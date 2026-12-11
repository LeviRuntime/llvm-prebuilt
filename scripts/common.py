"""Shared process, Windows toolchain and SDK profile helpers."""

import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]


def run(*arguments, cwd=ROOT, env=None):
    subprocess.run([str(value) for value in arguments], cwd=cwd, env=env, check=True)


def capture(*arguments, cwd=ROOT, env=None):
    return subprocess.check_output([str(value) for value in arguments], cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace").strip()


def windows_environment():
    if os.name != "nt":
        raise RuntimeError("The host SDK currently requires Windows x64")
    environment = {name.upper(): value for name, value in os.environ.items()}
    if environment.get("VSCMD_ARG_TGT_ARCH") == "x64":
        return environment
    vswhere = pathlib.Path(environment["PROGRAMFILES(X86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    installation = capture(vswhere, "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath")
    setup = pathlib.Path(installation) / "Common7/Tools/VsDevCmd.bat"
    if not installation or not setup.is_file():
        raise RuntimeError("Visual Studio x64 C++ build tools were not found")
    command = f'call "{setup}" -no_logo -arch=x64 -host_arch=x64 >nul && set'
    command_line = f'"{environment["COMSPEC"]}" /u /d /s /c "{command}"'
    values = subprocess.check_output(command_line, encoding="utf-16-le", env=environment)
    for line in values.splitlines():
        name, separator, value = line.partition("=")
        if separator and name:
            environment[name.upper()] = value
    if environment.get("VSCMD_ARG_TGT_ARCH") != "x64":
        raise RuntimeError("Could not initialize the Visual Studio x64 environment")
    return environment


def read_profile(sdk):
    return dict(line.split("=", 1) for line in (sdk / "toolchain.txt").read_text(encoding="utf-8-sig").splitlines() if "=" in line)
