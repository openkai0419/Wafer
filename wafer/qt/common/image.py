import os

import numpy as np
from PySide6 import QtGui

from PIL import Image


def load_image_plugins() -> None:
    """Load Qt's image format plugins; call it on the main thread right after the QApplication.

    Qt makes the plugin loader on first use, and the loader moves itself to the main thread, which
    takes Qt's signal-slot locks. Made by a QImageReader call on a worker, that is the deadlock
    described in suffix_reader.
    """
    QtGui.QImageReader.supportedImageFormats()


def suffix_reader(path: str) -> QtGui.QImageReader:
    """A reader that reads the file only with the Qt plugin of its suffix.

    Use it for size(), imageCount() and other header queries on worker threads. PySide keeps the
    GIL in every QImageReader call but read(). When the content does not match the suffix, a
    detecting reader tries every plugin, and the SVG plugin's check makes a Qt connection, which
    takes Qt's signal-slot locks: with the GIL held, that deadlocks against the main thread, which
    holds such a lock while it destroys a QObject and waits for the GIL. Here a broken or
    mislabeled file has no size, and a suffix with no Qt plugin gives UnsupportedFormatError.
    """
    reader = QtGui.QImageReader(path, os.path.splitext(path)[1][1:].lower().encode())
    reader.setAutoDetectImageFormat(False)
    return reader


def numpy_to_qimage(arr: np.ndarray) -> QtGui.QImage:
    if arr.dtype == np.uint16:
        arr = (arr >> 8).astype(np.uint8)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = np.ascontiguousarray(arr)
    if arr.ndim == 2:
        h, w = arr.shape
        q = QtGui.QImage(arr.data, w, h, arr.strides[0], QtGui.QImage.Format_Grayscale8)
    elif arr.ndim == 3:
        h, w, c = arr.shape
        if c == 3:
            q = QtGui.QImage(arr.data, w, h, arr.strides[0], QtGui.QImage.Format_RGB888)
        elif c == 4:
            q = QtGui.QImage(arr.data, w, h, arr.strides[0], QtGui.QImage.Format_RGBA8888)
        else:
            raise ValueError(f"Unsupported channel count: {c}")
    else:
        raise ValueError(f"Unsupported array ndim: {arr.ndim}")
    q._buf = arr
    return q


_PIL_MODE_FORMAT = {
    "RGB": QtGui.QImage.Format_RGB888,
    "RGBA": QtGui.QImage.Format_RGBA8888,
    "L": QtGui.QImage.Format_Grayscale8,
}


def pil_to_qimage(img: Image.Image) -> QtGui.QImage:
    qt_fmt = _PIL_MODE_FORMAT.get(img.mode)
    if qt_fmt is None:
        img = img.convert("RGBA")
        qt_fmt = QtGui.QImage.Format_RGBA8888
    arr = np.asarray(img)
    if not arr.flags["C_CONTIGUOUS"]:
        arr = np.ascontiguousarray(arr)
    h, w = arr.shape[:2]
    q = QtGui.QImage(arr.data, w, h, arr.strides[0], qt_fmt)
    q._buf = (arr, img)
    return q
