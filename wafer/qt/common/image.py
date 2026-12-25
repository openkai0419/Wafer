import os

import numpy as np
from PySide6 import QtCore, QtGui

from PIL import Image

from ...core.logs import AppLogger


def load_image_plugins() -> None:
    """Load Qt's image format plugins; call it on the main thread right after the QApplication.

    Qt makes the plugin loader on first use, and the loader moves itself to the main thread, which
    takes Qt's signal-slot locks. Made by a QImageReader call on a worker, that is the deadlock
    described in suffix_reader.
    """
    QtGui.QImageReader.supportedImageFormats()


CACHE_CHUNK = 1 << 20


class _OpenFile:
    """A file Python opened, as a Qt device; closed when the reader that holds it goes away."""

    def __init__(self, file):
        self.file = file
        self.device = QtCore.QFile()
        self.device.open(file.fileno(), QtCore.QIODevice.ReadOnly, QtCore.QFileDevice.DontCloseHandle)

    def __del__(self):
        self.file.close()  # the device leaves the handle to the file


def suffix_reader(path: str) -> QtGui.QImageReader:
    """A reader that reads the file only with the Qt plugin of its suffix.

    Use it for size(), imageCount() and other header queries on worker threads. PySide keeps the
    GIL in every QImageReader call but read(). When the content does not match the suffix, a
    detecting reader tries every plugin, and the SVG plugin's check makes a Qt connection, which
    takes Qt's signal-slot locks: with the GIL held, that deadlocks against the main thread, which
    holds such a lock while it destroys a QObject and waits for the GIL. Here a broken or
    mislabeled file has no size, and a suffix with no Qt plugin gives UnsupportedFormatError.

    Python opens the file and reads it through before Qt gets it, so the queries neither open it
    nor read the disk: they do both with the GIL held, and while another thread's query holds Qt's
    image-handler mutex, they wait for it with the GIL held too, so a slow disk would stop every
    Python thread, the main one included. Python's own open and reads release the GIL. Every caller
    reads the whole file next anyway.
    """
    suffix = os.path.splitext(path)[1][1:].lower().encode()
    try:
        source = _OpenFile(open(path, "rb", buffering=0))
        while source.file.read(CACHE_CHUNK):
            pass
        source.file.seek(0)
    except OSError as e:
        AppLogger.debug(f"[image] could not read ahead {path}: {e}")
        reader = QtGui.QImageReader(path, suffix)
    else:
        reader = QtGui.QImageReader(source.device, suffix)
        reader._source = source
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
