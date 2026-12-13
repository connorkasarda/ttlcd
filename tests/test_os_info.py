import unittest
from unittest.mock import Mock, patch

import widgets


class OsInfoTests(unittest.TestCase):
    def test_setup_populates_values_for_configured_labels(self):
        config = {
            "background": "contrib/background-stats.png",
            "font_file": "fonts/DejaVuSans.ttf",
            "font_size": 12,
            "font_color": "#ffffff",
            "os_info_x": 0,
            "os_info_y": 0,
            "os_info_label": ["OS", "VER"],
        }
        widget = widgets.OsInfo(config, None, Mock())

        with patch.object(widgets.OsInfo, "_get_os_info", return_value=("Ubuntu", "24.04")):
            widget.setup(config["background"])

        self.assertEqual(widget.value, ("Ubuntu", "24.04"))

    def test_formats_windows_11_build(self):
        with (
            patch("widgets.platform.system", return_value="Windows"),
            patch("widgets.platform.win32_ver", return_value=("10", "10.0.26100", "", "")),
        ):
            name, version = widgets.OsInfo._get_os_info()

        self.assertEqual(name, "Windows 11")
        self.assertEqual(version, "26100")

    def test_formats_linux_distribution(self):
        os_release = 'NAME="Ubuntu"\nVERSION_ID="24.04"\n'
        with (
            patch("widgets.platform.system", return_value="Linux"),
            patch("builtins.open", unittest.mock.mock_open(read_data=os_release)),
        ):
            name, version = widgets.OsInfo._get_os_info()

        self.assertEqual(name, "Ubuntu")
        self.assertEqual(version, "24.04")
