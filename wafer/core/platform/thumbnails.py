# pyright: reportMissingImports=false
import os
import sys
import threading
from contextlib import contextmanager

from PIL import Image

from ..logs import AppLogger

_IShellItemImageFactory = None
_shell_init_lock = threading.Lock()


def _get_shell_item_factory_class():
    global _IShellItemImageFactory
    if _IShellItemImageFactory is not None:
        return _IShellItemImageFactory
    with _shell_init_lock:
        if _IShellItemImageFactory is not None:
            return _IShellItemImageFactory
        from ctypes import POINTER, c_long, c_void_p, c_wchar_p, windll
        from ctypes.wintypes import HANDLE, SIZE, UINT
        from comtypes import COMMETHOD, GUID, IUnknown

        HRESULT = c_long

        class IShellItemImageFactory(IUnknown):
            _iid_ = GUID("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")
            _methods_ = [COMMETHOD([], HRESULT, "GetImage", (["in"], SIZE, "size"), (["in"], UINT, "flags"), (["out"], POINTER(HANDLE), "phbm"))]

        shell32 = windll.shell32
        shell32.SHCreateItemFromParsingName.argtypes = [c_wchar_p, c_void_p, POINTER(GUID), POINTER(c_void_p)]
        shell32.SHCreateItemFromParsingName.restype = HRESULT
        _IShellItemImageFactory = IShellItemImageFactory
    return _IShellItemImageFactory


@contextmanager
def _shell_bitmap(abs_path: str, size: int):
    from ctypes import POINTER, byref, c_void_p, cast, windll
    from ctypes.wintypes import SIZE

    import win32ui

    factory_cls = _get_shell_item_factory_class()
    handle = c_void_p()
    if windll.shell32.SHCreateItemFromParsingName(abs_path, None, byref(factory_cls._iid_), byref(handle)) != 0:
        yield None
        return
    factory = cast(handle, POINTER(factory_cls))
    try:
        hbitmap = factory.GetImage(SIZE(size, size), 0)
        if not hbitmap:
            yield None
            return
        try:
            yield win32ui.CreateBitmapFromHandle(int(hbitmap))
        finally:
            windll.gdi32.DeleteObject(c_void_p(int(hbitmap)))
    finally:
        del factory


_GPS_BESTEFFORT = 0x40
_DIMENSION_KEYS = None


def _get_dimension_keys():
    global _DIMENSION_KEYS
    if _DIMENSION_KEYS is None:
        from win32com.propsys import pscon

        _DIMENSION_KEYS = [
            (pscon.PKEY_Image_HorizontalSize, pscon.PKEY_Image_VerticalSize),
            (pscon.PKEY_Video_FrameWidth, pscon.PKEY_Video_FrameHeight),
        ]
    return _DIMENSION_KEYS


def _get_dimensions_from_property_store(abs_path: str) -> tuple[int, int] | None:
    from win32com.propsys import propsys

    try:
        store = propsys.SHGetPropertyStoreFromParsingName(abs_path, None, _GPS_BESTEFFORT, propsys.IID_IPropertyStore)
    except Exception as e:
        AppLogger.debug(f"PropertyStore open failed: {abs_path} ({e})")
        return None
    for w_key, h_key in _get_dimension_keys():
        try:
            w = store.GetValue(w_key).GetValue()
            h = store.GetValue(h_key).GetValue()
            if w and h and isinstance(w, int) and isinstance(h, int):
                return (w, h)
        except (AttributeError, TypeError):
            continue
    return None


def _get_thumbnail_aspect_ratio(abs_path: str, size: int = 96) -> float | None:
    with _shell_bitmap(abs_path, size) as bmp:
        if bmp is None:
            return None
        info = bmp.GetInfo()
        w, h = info["bmWidth"], info["bmHeight"]
        return w / h if w > 0 and h > 0 else None


@contextmanager
def _com_initialized():
    import pythoncom

    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


class FileThumbnailer:
    @staticmethod
    def get_aspect_ratios(paths: list[str]) -> dict[str, float]:
        if not paths or sys.platform != "win32":
            return {}
        result = {}
        with _com_initialized():
            for p in paths:
                abs_path = os.path.abspath(p)
                dims = _get_dimensions_from_property_store(abs_path)
                if dims:
                    w, h = dims
                    if h > 0:
                        result[p] = w / h
                    continue
                ratio = _get_thumbnail_aspect_ratio(abs_path)
                if ratio:
                    result[p] = ratio
        return result

    @staticmethod
    def get_thumbnail(file_path, size=256):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        if sys.platform != "win32":
            raise NotImplementedError("Shell thumbnails are only available on Windows")
        with _com_initialized(), _shell_bitmap(os.path.abspath(file_path), size) as bmp:
            if bmp is None:
                AppLogger.warning(f"Shell thumbnail failed: {file_path}")
                return None
            info = bmp.GetInfo()
            data = bmp.GetBitmapBits(True)
            return Image.frombuffer("RGBA", (info["bmWidth"], info["bmHeight"]), data, "raw", "BGRA", 0, 1).copy()
