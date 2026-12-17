"""Per-user Windows font registration, limited to matching Google OFL specimens."""
import ctypes
import os
from pathlib import Path
import tempfile
from font_catalog import KEY, digest, local, specimen
from font_settings import regular


def broadcast(path, adding):
    gdi = ctypes.WinDLL("gdi32")
    action = gdi.AddFontResourceW if adding else gdi.RemoveFontResourceW
    action.argtypes = [ctypes.c_wchar_p]
    if not action(str(path)):
        print("Restart the session if font changes are not visible.")
    ctypes.WinDLL("user32").SendMessageTimeoutW(0xffff, 0x001d, 0, 0, 2, 500, None)


def update(store, path, value, data, remove, write):
    current = store.get(value)
    if remove:
        if current != str(path) or regular(path) != data:
            raise ValueError("Font registration or data changed. Refusing removal.")
        if write:
            del store[value]
            try:
                broadcast(path, False)
                path.unlink()
            except Exception:
                store[value] = str(path)
                raise
    else:
        if current is not None or path.exists() or path.is_symlink():
            raise ValueError("Font file or registration already exists")
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as file:
                file.write(data)
            try:
                store[value] = str(path)
            except Exception:
                path.unlink()
                raise
            broadcast(path, True)


def manage(folder, info, remove, write):
    if os.name != "nt":
        raise ValueError("Font registration requires Windows")
    import winreg
    if info["source"] != "google":
        raise ValueError("Only downloaded OFL specimens can be managed")
    name = info["family"]
    data = regular(folder/info["file"])
    if digest(data) != info["sha256"]:
        raise ValueError("Specimen changed")
    if not remove:
        if any(f["family"].casefold() == name.casefold() for f in local()[0]):
            raise ValueError("This family is already installed")
        if write:
            with tempfile.TemporaryDirectory() as tmp:
                verified = specimen(name, Path(tmp))
                if (verified["sha256"] != digest(data) or verified["licenseHash"] != info["licenseHash"]
                        or verified["family"] != name):
                    raise ValueError("Specimen differs from the current upstream font")
    tag = digest(data)[:24]
    path = Path(os.environ["LOCALAPPDATA"])/"Microsoft/Windows/Fonts"/f"FontDesigner-{tag}.ttf"
    value = f"{name} (TrueType) [FontDesigner {tag}]"

    class Registry:
        def get(self, label):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
                    return winreg.QueryValueEx(key, label)[0]
            except FileNotFoundError:
                return None

        def __setitem__(self, label, content):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, label, 0, winreg.REG_SZ, content)

        def __delitem__(self, label):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, label)

    update(Registry(), path, value, data, remove, write)
    return f"{'Applied' if write else 'Preview only'} | {'Uninstall' if remove else 'Install'} | {name} | {path}"
