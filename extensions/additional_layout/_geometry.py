from PySide6 import QtCore


def edges(count, length, spacing):
    pitch = (length + spacing) / count
    return [round(i * pitch) for i in range(count)] + [length + spacing]


def orient(cells, hz, reverse, container, total_primary):
    rects = []
    for sec, prim, sec_size, prim_size in cells:
        if hz:
            x = container - sec - sec_size if reverse else sec
            rects.append(QtCore.QRect(x, prim, sec_size, prim_size))
        else:
            x = total_primary - prim - prim_size if reverse else prim
            rects.append(QtCore.QRect(x, sec, prim_size, sec_size))
    return rects
