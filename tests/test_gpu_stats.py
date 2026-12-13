import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import widgets


class GpuStatsTests(unittest.TestCase):
    def make_widget(self, nvidia_smi):
        with patch("widgets.shutil.which", return_value=nvidia_smi):
            return widgets.GpuStats({}, None, Mock())

    def test_formats_nvidia_smi_readings(self):
        gpu = self.make_widget("/usr/bin/nvidia-smi")
        result = subprocess.CompletedProcess(
            args=["nvidia-smi"],
            returncode=0,
            stdout="42, 4096, 8192, 55\n",
            stderr="",
        )

        with patch("widgets.subprocess.run", return_value=result) as run:
            gpu.tick()

        self.assertEqual(
            gpu.value,
            ["42%", "4/8GB", "55C"],
        )
        self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_missing_nvidia_smi_logs_and_reports_unavailable_readings(self):
        gpu = self.make_widget(None)
        gpu.logger = Mock()

        gpu.tick()
        gpu.tick()

        self.assertEqual(gpu.value, ["N/A", "N/A", "N/A"])
        gpu.logger.error.assert_called_once()

    def test_command_failure_without_stderr_is_reported(self):
        gpu = self.make_widget("/usr/bin/nvidia-smi")
        failure = subprocess.CalledProcessError(1, "nvidia-smi")

        with patch("widgets.subprocess.run", side_effect=failure):
            gpu.tick()

        self.assertEqual(gpu.value, ["N/A", "N/A", "N/A"])
        gpu.logger.error.assert_called_once()

    def test_label_is_inline_and_does_not_duplicate_percent(self):
        project_root = Path(__file__).resolve().parents[1]
        config = {
            "background": str(project_root / "contrib/background-stats.png"),
            "font_file": str(project_root / "fonts/DejaVuSans.ttf"),
            "text_rotation": 90,
        }
        draw_rotated_text = Mock()

        temporary_directory = tempfile.TemporaryDirectory()
        with temporary_directory:
            widget = widgets.Widget(config, temporary_directory, Mock())
            widget.set_type(widgets.WIDGET_TYPE_TEXT)
            widget.set_background()
            widget.set_font()
            widget.set_font_size(14)
            widget.set_label("GPU")
            widget.value = "47%"
            widget._draw_rotated_text = draw_rotated_text
            widgets.IMAGE_PATH = None

            widget.draw()

        widgets.IMAGE_PATH = None
        draw_rotated_text.assert_called_once()
        self.assertEqual(draw_rotated_text.call_args.args[1], ["GPU: 47%"])


if __name__ == "__main__":
    unittest.main()
