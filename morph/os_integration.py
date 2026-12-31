"""
os_integration.py — Windows context menu integration & shell completion helpers.

Windows context menu registers under HKCU (current user only — no admin needed):
  HKCU\\Software\\Classes\\*\\shell\\morph
so right-clicking any file in Explorer shows "Convert with morph".
"""

from __future__ import annotations

import platform
import shutil
import sys
from pathlib import Path
from typing import Optional

MENU_KEY_PATH = r"Software\Classes\*\shell\morph"
MENU_CMD_PATH = r"Software\Classes\*\shell\morph\command"
MENU_LABEL = "Convert with morph"


def resolve_morph_command() -> str:
    """Resolve the command string to launch morph from Explorer."""
    exe = shutil.which("morph")
    if exe:
        return f'"{exe}" gui "%1"'
    return f'"{sys.executable}" -m morph.cli gui "%1"'


def context_menu_status() -> dict:
    if platform.system() != "Windows":
        return {"supported": False, "installed": False, "command": None, "reason": "Windows only"}
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, MENU_CMD_PATH) as key:
            cmd, _ = winreg.QueryValueEx(key, "")
        return {"supported": True, "installed": True, "command": cmd, "key": f"HKCU\\{MENU_KEY_PATH}"}
    except FileNotFoundError:
        return {"supported": True, "installed": False, "command": None, "key": f"HKCU\\{MENU_KEY_PATH}"}


def install_context_menu(*, command_override: Optional[str] = None) -> dict:
    if platform.system() != "Windows":
        raise RuntimeError("Windows context menu integration is only available on Windows.")
    import winreg

    cmd = command_override or resolve_morph_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, MENU_KEY_PATH) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, MENU_LABEL)
        exe = shutil.which("morph")
        if exe and Path(exe).suffix.lower() == ".exe":
            winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, exe)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, MENU_CMD_PATH) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, cmd)
    return {"installed": True, "command": cmd, "key": f"HKCU\\{MENU_KEY_PATH}"}


def uninstall_context_menu() -> dict:
    if platform.system() != "Windows":
        raise RuntimeError("Windows context menu integration is only available on Windows.")
    import winreg

    removed = False
    for sub in (MENU_CMD_PATH, MENU_KEY_PATH):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            removed = True
        except FileNotFoundError:
            pass
    return {"installed": False, "removed": removed, "key": f"HKCU\\{MENU_KEY_PATH}"}


def completion_instructions(shell: str) -> str:
    """Return copyable shell completion setup instructions."""
    s = shell.lower()
    if s == "powershell":
        return (
            "# PowerShell — run once, then restart your terminal:\n"
            "morph --install-completion powershell\n"
            "# Or add manually to $PROFILE:\n"
            "morph --show-completion powershell | Out-String | Invoke-Expression"
        )
    if s == "bash":
        return (
            "# Bash — run once, then restart your shell:\n"
            "morph --install-completion bash\n"
            "# Or append to ~/.bashrc:\n"
            'eval "$(morph --show-completion bash)"'
        )
    if s == "zsh":
        return (
            "# Zsh — run once, then restart your shell:\n"
            "morph --install-completion zsh\n"
            "# Or append to ~/.zshrc:\n"
            'eval "$(morph --show-completion zsh)"'
        )
    if s == "fish":
        return (
            "# Fish — run once:\n"
            "morph --install-completion fish"
        )
    raise ValueError(f"Unsupported shell: {shell!r}. Choose: bash, zsh, fish, or powershell.")
