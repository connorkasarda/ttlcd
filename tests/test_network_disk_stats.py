import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch
import ntpath

import widgets


class NetworkStatsTests(unittest.TestCase):
    def test_formats_throughput_units(self):
        self.assertEqual(widgets.NetworkStats._format_rate(512), "512B/s")
        self.assertEqual(widgets.NetworkStats._format_rate(2048), "2.0KB/s")
        self.assertEqual(widgets.NetworkStats._format_rate(2 * 1024 ** 2), "2.0MB/s")

    def test_formats_receive_and_send_rates_from_counter_deltas(self):
        network = widgets.NetworkStats({}, None, Mock())
        counters = [
            SimpleNamespace(bytes_recv=1000, bytes_sent=2000),
            SimpleNamespace(bytes_recv=5096, bytes_sent=1026000),
        ]

        with (
            patch("widgets.psutil.net_io_counters", side_effect=counters),
            patch("widgets.time.monotonic", side_effect=[10.0, 12.0]),
        ):
            network.tick()
            self.assertEqual(network.value, ["0B/s", "0B/s"])

            network.tick()

        self.assertEqual(network.value, ["2.0KB/s", "500.0KB/s"])

    def test_counter_reset_does_not_show_negative_throughput(self):
        network = widgets.NetworkStats({}, None, Mock())
        counters = [
            SimpleNamespace(bytes_recv=10000, bytes_sent=20000),
            SimpleNamespace(bytes_recv=100, bytes_sent=200),
        ]

        with (
            patch("widgets.psutil.net_io_counters", side_effect=counters),
            patch("widgets.time.monotonic", side_effect=[10.0, 11.0]),
        ):
            network.tick()
            network.tick()

        self.assertEqual(network.value, ["0B/s", "0B/s"])

    def test_draws_inline_receive_and_send_labels(self):
        project_root = Path(__file__).resolve().parents[1]
        background = str(project_root / "contrib/background-stats.png")
        config = {
            "background": background,
            "font_file": str(project_root / "fonts/DejaVuSans.ttf"),
            "text_rotation": 90,
            "network_stats_x": 105,
            "network_stats_y": 8,
            "network_stats_font_size": 14,
            "network_stats_line_space": 4,
        }
        temporary_directory = tempfile.TemporaryDirectory()
        draw_rotated_text = Mock()

        with temporary_directory:
            network = widgets.NetworkStats(config, temporary_directory, Mock())
            network.setup(background)
            network.previous_counters = (10.0, 0, 0)
            network._draw_rotated_text = draw_rotated_text
            widgets.IMAGE_PATH = None

            with (
                patch("widgets.psutil.net_io_counters", return_value=SimpleNamespace(
                    bytes_recv=5120,
                    bytes_sent=2048,
                )),
                patch("widgets.time.monotonic", return_value=11.0),
            ):
                network.draw()

            network.clear()

        draw_rotated_text.assert_called_once()
        self.assertEqual(
            draw_rotated_text.call_args.args[1],
            ["DOWN: 5.0KB/s", "UP: 2.0KB/s"],
        )


class DiskStatsTests(unittest.TestCase):
    def test_aggregates_space_on_the_os_drive_without_other_drives_or_duplicates(self):
        disk = widgets.DiskStats({}, None, Mock())
        partitions = [
            SimpleNamespace(device="/dev/nvme1n1p1", mountpoint="/"),
            SimpleNamespace(device="/dev/nvme1n1p2", mountpoint="/boot/efi"),
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/home"),
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/mnt/home-duplicate"),
            SimpleNamespace(device="/dev/nvme0n1p1", mountpoint="/mnt/other-drive"),
        ]
        physical_disks = {
            "/dev/nvme1n1p1": {"nvme1n1"},
            "/dev/nvme1n1p2": {"nvme1n1"},
            "/dev/nvme1n1p3": {"nvme1n1"},
            "/dev/nvme0n1p1": {"nvme0n1"},
        }
        gib = 1024 ** 3
        usages = {
            "/": SimpleNamespace(total=100 * gib, used=40 * gib, free=60 * gib),
            "/boot/efi": SimpleNamespace(total=gib, used=0, free=gib),
            "/home": SimpleNamespace(total=500 * gib, used=100 * gib, free=400 * gib),
            "/mnt/other-drive": SimpleNamespace(total=2000 * gib, used=0, free=2000 * gib),
        }

        with (
            patch.object(widgets.os, "name", "posix"),
            patch("widgets.psutil.disk_partitions", return_value=partitions),
            patch("widgets.psutil.disk_usage", side_effect=usages.get) as disk_usage,
            patch.object(disk, "_physical_disks", side_effect=physical_disks.get),
        ):
            disk.tick()

        self.assertEqual(
            disk_usage.call_args_list,
            [call("/"), call("/boot/efi"), call("/home")],
        )
        self.assertEqual(disk.value, ["23%", "461GB"])

    def test_formats_large_free_capacity_in_terabytes(self):
        disk = widgets.DiskStats({}, None, Mock())
        gib = 1024 ** 3
        partition = SimpleNamespace(device="/dev/nvme0n1p1", mountpoint="/")
        usage = SimpleNamespace(total=2048 * gib, used=512 * gib, free=1536 * gib)

        with (
            patch.object(widgets.os, "name", "posix"),
            patch("widgets.psutil.disk_partitions", return_value=[partition]),
            patch("widgets.psutil.disk_usage", return_value=usage),
            patch.object(disk, "_physical_disks", return_value={"nvme0n1"}),
        ):
            disk.tick()

        self.assertEqual(disk.value, ["25%", "1.5TB"])

    def test_reports_windows_system_drive_usage(self):
        disk = widgets.DiskStats({}, None, Mock())
        gib = 1024 ** 3
        partitions = [
            SimpleNamespace(device="C:\\", mountpoint="C:\\"),
            SimpleNamespace(device="D:\\", mountpoint="D:\\"),
        ]
        usage = SimpleNamespace(total=100 * gib, used=30 * gib, free=70 * gib)

        with (
            patch("widgets.os.name", "nt"),
            patch.dict("widgets.os.environ", {"SystemDrive": "C:"}),
            patch("widgets.psutil.disk_partitions", return_value=partitions),
            patch("widgets.psutil.disk_usage", return_value=usage) as disk_usage,
            patch.object(disk, "_physical_disks", side_effect=lambda device: {"c:"} if str(device).upper().startswith("C:") else {"d:"}),
        ):
            disk.tick()

        self.assertEqual(disk.value, ["30%", "70GB"])
        disk_usage.assert_called_once_with("C:\\")


if __name__ == "__main__":
    unittest.main()
