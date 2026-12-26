#!/usr/bin/python3 -Bsu

## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

## AI-Assisted

"""
Shared PyQt6 parts for dialogs that show message text.

Needs python3-pyqt6, which helper-scripts does not depend on: import this only
from a package that depends on it.
"""

from PyQt6 import QtCore, QtGui, QtWidgets


class SafeTextBrowser(QtWidgets.QTextBrowser):
    """
    QTextBrowser that loads no resource, so a message can never read a local
    file or contact a server (for example through an <img> tag), even if an
    unsanitized value reaches it. Text and links are unaffected.
    """

    # pylint: disable=invalid-name,unused-argument
    def loadResource(
        self, resource_type: int, url: QtCore.QUrl
    ) -> QtCore.QByteArray | QtGui.QImage:
        """
        Refuse every resource. An image request needs a valid image as answer:
        on None or empty data Qt opens the named file itself.
        """
        if (
            resource_type
            == QtGui.QTextDocument.ResourceType.ImageResource.value
        ):
            blank = QtGui.QImage(1, 1, QtGui.QImage.Format.Format_ARGB32)
            blank.fill(QtCore.Qt.GlobalColor.transparent)
            return blank
        return QtCore.QByteArray()


def available_geometry() -> QtCore.QRect:
    """
    Usable area of the primary screen. Empty when no screen is active (Wayland
    hotplug, headless compositor, all outputs off): callers must then leave
    size and position to Qt.
    """
    screen = QtWidgets.QApplication.primaryScreen()
    if screen is None:
        return QtCore.QRect()
    return screen.availableGeometry()
