import os
import ast
import csv
import math
import ntpath
import shutil
import stat
import subprocess
import time
import datetime
import psutil
import uptime
import kubernetes
import prometheus_api_client as prom
import platform

from PIL import Image, ImageDraw, ImageFont, ImageColor

import util

IMAGE_PATH = None

WIDGET_TYPE_TEXT = 10
WIDGET_TYPE_BAR = 20

ORIENTATION_VERTICAL = 10
ORIENTATION_HORIZONTAL = 20

CPU_LAST_POLL = 0
CPU_LAST_VALUE = 0

class Widget:
    def __init__(self, config, tmpdir, logger):
        self.config = config
        self.value = None
        self.node = None
        self.tmpdir = tmpdir
        self.logger = logger
        self.background_file = None
        self.x = 0
        self.y = 0
        self.font_file = None
        self.font_size = 14
        self.font_color = (255, 255, 255)
        self.label = None
        self.text_rotation = int(self.config.get('text_rotation', 0)) % 360
        self.line_length = 0
        self.line_space = 0
        self.bar_direction = None
        self.bar_width = 0
        self.bar_height = 0
        self.bar_scale = 10
        self.bar_fill_color = 'yellow'
        self.bar_outline_color = 'red'
        self.orientation = ORIENTATION_VERTICAL
        self.widget_type = 0
        self.prometheus_url = None
        self.prometheus_url_disable_ssl = True


    def tick(self):
        """ Override this function """
        pass

    def get(self):
        return(self.value)

    def set_image_path(self, path):
        global IMAGE_PATH
        IMAGE_PATH = path

    def set_background(self, background_file = None):
        if background_file is None:
            self.background_file = self.config.get('background')
        else:
            self.background_file = background_file

        if not os.path.exists(self.background_file):
            return(1)

        return(0)

    def set_font(self, font_file = None):
        if font_file is None:
            self.font_file = self.config.get('font_file', None)
        else:
            self.font_file = font_file

        if not os.path.exists(self.font_file):
            return(1)

        return(0)

    def set_font_size(self, font_size = None):
        if font_size is not None:
            self.font_size = font_size
        else:
            self.font_size = self.config.get('font_size')

    def set_font_color(self, font_color = None):
        if font_color is not None:
            self.font_color = font_color
            if type(self.font_color) == str:
                self.font_color = ImageColor.getcolor(self.font_color, "RGB")
                #self.font_color = ast.literal_eval(self.font_color)
        else:
            self.font_color = self.config.get('font_color')
            if type(self.font_color) == str:
                self.font_color = ImageColor.getcolor(self.font_color, "RGB")
                #self.font_color = ast.literal_eval(self.font_color)

    def set_label(self, label = None):
        self.label = label

    def set_line_length(self, line_length = None):
        if line_length is not None:
            self.line_length = line_length
        else:
            self.line_length = self.config.get('line_length')

    def set_line_space(self, line_space = None):
        if line_space is not None:
            self.line_space = line_space
        else:
            self.line_space = self.config.get('line_space')

    def set_x(self, x = None):
        if x is not None:
            self.x = x
        else:
            self.x = 0

    def set_y(self, y = None):
        if y is not None:
            self.y = y 
        else:
            self.y = 0

    def set_bar_width(self, bar_width = 60):
        self.bar_width = bar_width
    
    def set_bar_height(self, bar_height = 20):
        self.bar_height = bar_height
    
    def set_bar_scale(self, bar_scale = 20):
        self.bar_scale = bar_scale

    def set_bar_fill_color(self, bar_fill_color = 'yellow'):
        self.bar_fill_color = bar_fill_color
    
    def set_bar_outline_color(self, bar_outline_color = 'red'):
        self.bar_outline_color = bar_outline_color
    
    def set_type(self, widget_type):
        self.widget_type = widget_type

    def set_orientation(self, orientation):
        self.orientation = orientation

    def set_bar_direction(self, direction):
        self.bar_direction = direction

    def set_prometheus_url(self, url, ssl = False):
        self.prometheus_url = url

    def set_prometheus_url_disable_ssl(self, ssl = True):
        self.prometheus_url_disable_ssl = ssl

    def get_background(self):
        return(self.background_file)

    def get_image_path(self):
        global IMAGE_PATH
        return(IMAGE_PATH)

    def get_x(self):
        return(self.x)
    
    def get_y(self):
        return(self.y)

    def get_location(self):
        return((self.get_x(), self.get_y()))

    def get_font(self):
        return(self.font_file)

    def get_font_size(self):
        return(self.font_size)

    def get_font_color(self):
        return(self.font_color)
    
    def get_line_length(self):
        return(self.line_length)

    def get_line_space(self):
        return(self.line_space)

    def clear(self):
        global IMAGE_PATH
        if IMAGE_PATH is not None and os.path.exists(IMAGE_PATH):
            os.remove(IMAGE_PATH)
            IMAGE_PATH = None

    def _draw_rotated_text(self, image, lines, font):
        if not lines:
            return

        bounds = [font.getbbox(line) for line in lines]
        width = max(1, max(box[2] - box[0] for box in bounds))
        line_positions = []
        cursor_y = 0
        height = 1

        for line, box in zip(lines, bounds):
            left, top, bottom = box[0], box[1], box[3]
            line_positions.append((-left, cursor_y - top))
            height = max(height, cursor_y + bottom - top)
            cursor_y += self.font_size + self.line_space

        text_image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        text_draw = ImageDraw.Draw(text_image)
        for line, position in zip(lines, line_positions):
            text_draw.text(position, line, fill=self.get_font_color(), font=font)

        rotated = text_image.rotate(-self.text_rotation, expand=True)
        image.paste(rotated, self.get_location(), rotated)

    def draw(self):
        self.tick()

        if self.get_image_path() is None and self.get_background() is not None:
            image = Image.open(self.get_background())
            self.set_image_path(os.path.join(self.tmpdir.name, 'screen.jpg'))
        else:
            try:
                image = Image.open(self.get_image_path())
            except Exception as e:
                self.logger.error("failed to open image %s", str(e))
                return(False)

        draw = ImageDraw.Draw(image)

        if self.widget_type == WIDGET_TYPE_TEXT:
            f = ImageFont.truetype(self.get_font(), self.get_font_size())
            values = list(self.value) if isinstance(self.value, (list, tuple)) else [self.value]
            if self.label is not None:
                labels = list(self.label) if isinstance(self.label, (list, tuple)) else [self.label] * len(values)
                if len(labels) != len(values):
                    raise ValueError("the number of text labels must match the number of values")
                values = [f"{label}: {value}" for label, value in zip(labels, values)]
            lines = []
            for value in values:
                text = str(value)
                if self.line_length > 0 and len(text) > self.line_length:
                    text = text[0:self.line_length - 3] + "..."
                lines.append(text)

            if self.text_rotation:
                self._draw_rotated_text(image, lines, f)
            else:
                loc = self.get_location()
                for line in lines:
                    draw.text(loc, line, fill=self.get_font_color(), font=f)
                    loc = (loc[0], int(loc[1]) + int(self.get_font_size()) + int(self.line_space))
        elif self.widget_type == WIDGET_TYPE_BAR:
            # number of bars to display
            bar_step = 100 / self.bar_scale
            # index of current bar to display
            bar_index = 0

            start_xy = False
            stop_xy = False

            if self.value <= 0 or self.value < bar_step:
                value = 1
            else:
                value = math.floor(self.value / bar_step)

            if self.orientation == ORIENTATION_VERTICAL:
                if self.bar_direction == 'up':
                    start_xy = (self.x, self.y)
                elif self.bar_direction == 'down':
                    start_xy = (self.x, self.y)
                else:
                    self.logger.warning("invalid direction for orientation")
                    return(False)
            elif self.orientation == ORIENTATION_HORIZONTAL:
                if self.bar_direction == 'right':
                    start_xy = (self.x, self.y)
                elif self.bar_direction == 'left':
                    start_xy = (self.x - self.bar_height, self.y)
                else:
                    self.logger.warning("invalid direction for orientation")
                    return(False)
            else:
                self.logger.warning("invalid orientation specified")
                return(False)

            if self.orientation == ORIENTATION_VERTICAL:
                if self.bar_direction == 'up':
                    stop_xy = (start_xy[0] + self.bar_width, start_xy[1] + self.bar_height)
                elif self.bar_direction == 'down':
                    stop_xy = (start_xy[0] + self.bar_width, start_xy[1] + self.bar_height)
                else:
                    self.logger.warning("invalid direction for orientation")
                    return(False)
            elif self.orientation == ORIENTATION_HORIZONTAL:
                if self.bar_direction == 'right':
                    stop_xy = (self.x + self.bar_height, self.y + self.bar_width)
                elif self.bar_direction == 'left':
                    stop_xy = (self.x, self.y + self.bar_width)
                else:
                    self.logger.warning("invalid direction for orientation")
                    return(False)
            else:
                self.logger.warning("invalid orientation specified")
                return(False)

            while bar_index < value:
                draw.rectangle([start_xy, stop_xy], fill = self.bar_fill_color, outline = self.bar_outline_color)

                if self.orientation == ORIENTATION_VERTICAL:
                    if self.bar_direction == 'up':
                        start_xy = (start_xy[0], start_xy[1] - self.bar_height)
                        stop_xy = (self.x + self.bar_width, start_xy[1] + self.bar_height)
                    elif self.bar_direction == 'down':
                        start_xy = (start_xy[0], start_xy[1] + self.bar_height)
                        stop_xy = (self.x + self.bar_width, start_xy[1] + self.bar_height)
                    else:
                        self.logger.warning("invalid direction for orientation")
                        return(False)
                elif self.orientation == ORIENTATION_HORIZONTAL:
                    if self.bar_direction == 'right':
                        start_xy = (start_xy[0] + self.bar_height, self.y)
                        stop_xy = (stop_xy[0] + self.bar_height, self.y + self.bar_width)
                    elif self.bar_direction == 'left':
                        start_xy = (start_xy[0] - self.bar_height, self.y)
                        stop_xy = (stop_xy[0] - self.bar_height, self.y + self.bar_width)
                        self.logger.info("start_xy %s\tstop_xy %s", start_xy, stop_xy)
                    else:
                        self.logger.warning("invalid direction for orientation")
                        return(False)
                else:
                    self.logger.warning("invalid orientation specified")
                    return(False)

                bar_index = bar_index + 1

        image.save(self.get_image_path(), "JPEG", progressive = False, quality = 80, optimize = True)
    
    def get_tmpdir(self):
        return(self.tmpdir)

    def cleanup(self):
        if self.tmpdir is not None:
            self.tmpdir.cleanup()
    
    def setup(self):
        pass

    def shutdown(self):
        pass

class Text(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('x'))
        self.set_y(self.config.get('y'))
        self.set_font(self.config.get('font_file'))
        self.set_font_size(self.config.get('font_size'))
        self.set_font_color(self.config.get('font_color'))

    def tick(self):
        self.value = self.config.get('string')

class Date(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('date_x'))
        self.set_y(self.config.get('date_y'))
        self.set_font(self.config.get('date_font_file'))
        self.set_font_size(self.config.get('date_font_size'))
        self.set_font_color(self.config.get('date_font_color'))

    def tick(self):
        self.value = str(datetime.datetime.now()).split(" ")[0]

class Time(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('time_x'))
        self.set_y(self.config.get('time_y'))
        self.set_font(self.config.get('time_font_file'))
        self.set_font_size(self.config.get('time_font_size'))
        self.set_font_color(self.config.get('time_font_color'))

    def tick(self):
        self.value = str(datetime.datetime.now()).split(" ")[1].split(".")[0]

class CpuUtilization(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('cpu_utilization_x'))
        self.set_y(self.config.get('cpu_utilization_y'))
        self.set_font(self.config.get('cpu_utilization_font_file'))
        self.set_font_size(self.config.get('cpu_utilization_font_size'))
        self.set_font_color(self.config.get('cpu_utilization_font_color'))
        self.set_label(self.config.get('cpu_utilization_label'))
        self.set_line_space(self.config.get('cpu_utilization_line_space'))

    def tick(self):
        global CPU_LAST_POLL, CPU_LAST_VALUE

        now = time.time()

        if now - CPU_LAST_POLL >= 1:
            CPU_LAST_VALUE = psutil.cpu_percent()
            CPU_LAST_POLL = now
        if self.label is not None:
            self.value = f"{CPU_LAST_VALUE:.1f}%"
        else:
            self.value = str(CPU_LAST_VALUE).rjust(5, ' ')

class CpuUtilizationBar(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_BAR)

        if self.config.get('cpu_utilization_bar_orientation', 'vertical') == 'vertical':
            self.set_orientation(ORIENTATION_VERTICAL)
        elif self.config.get('cpu_utilization_bar_orientation', 'horizontal') == 'horizontal':
            self.set_orientation(ORIENTATION_HORIZONTAL)

        self.set_background(background)

        if self.config.get('cpu_utilization_bar_orientation', 'vertical') == 'vertical':
            self.set_bar_direction(self.config.get('cpu_utilization_bar_direction', 'up'))
        elif self.config.get('cpu_utilization_bar_orientation', 'horizontal') == 'horizontal':
            self.set_bar_direction(self.config.get('cpu_utilization_bar_direction', 'right'))

        self.set_x(self.config.get('cpu_utilization_bar_x'))
        self.set_y(self.config.get('cpu_utilization_bar_y'))
        self.set_bar_width(self.config.get('cpu_utilization_bar_width'))
        self.set_bar_height(self.config.get('cpu_utilization_bar_height'))
        self.set_bar_scale(self.config.get('cpu_utilization_bar_scale'))
        self.set_bar_fill_color(self.config.get('cpu_utilization_bar_fill_color', 'yellow'))
        self.set_bar_outline_color(self.config.get('cpu_utilization_bar_outline_color', 'red'))

    def tick(self):
        global CPU_LAST_POLL, CPU_LAST_VALUE

        now = time.time()

        if now - CPU_LAST_POLL >= 1:
            self.value = psutil.cpu_percent()
            CPU_LAST_POLL = now
            CPU_LAST_VALUE = self.value
        else:
            self.value = CPU_LAST_VALUE

class RamAvailable(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('ram_available_x'))
        self.set_y(self.config.get('ram_available_y'))
        self.set_font(self.config.get('ram_available_font_file'))
        self.set_font_size(self.config.get('ram_available_font_size'))
        self.set_font_color(self.config.get('ram_available_font_color'))

    def tick(self):
        mem = psutil.virtual_memory()
        self.value = "{}%".format(str(round(mem.available / mem.total * 100, 1)).rjust(3, ' '))

class RamUtilization(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('ram_utilization_x'))
        self.set_y(self.config.get('ram_utilization_y'))
        self.set_font(self.config.get('ram_utilization_font_file'))
        self.set_font_size(self.config.get('ram_utilization_font_size'))
        self.set_font_color(self.config.get('ram_utilization_font_color'))
        self.set_label(self.config.get('ram_utilization_label'))
        self.set_line_space(self.config.get('ram_utilization_line_space'))

    def tick(self):
        mem = psutil.virtual_memory()
        utilization = "{}%".format(str(round(mem.used / mem.total * 100, 1)).rjust(3, ' '))
        if self.label is not None:
            used_gb = mem.used / (1024 ** 3)
            total_gb = mem.total / (1024 ** 3)
            self.value = [utilization, f"{used_gb:.0f}/{total_gb:.0f}GB"]
        else:
            self.value = utilization

class GpuStats(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)
        self.nvidia_smi = shutil.which("nvidia-smi")
        self.unavailable_logged = False

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('gpu_stats_x'))
        self.set_y(self.config.get('gpu_stats_y'))
        self.set_font(self.config.get('gpu_stats_font_file'))
        self.set_font_size(self.config.get('gpu_stats_font_size', self.config.get('font_size')))
        self.set_font_color(self.config.get('gpu_stats_font_color', self.config.get('font_color')))
        self.set_line_space(self.config.get('gpu_stats_line_space', 0))
        self.set_label(["GPU", "VRAM", "TEMP"])

    def _set_unavailable(self, reason):
        if not self.unavailable_logged:
            self.logger.error("GPU stats unavailable: %s", reason)
            self.unavailable_logged = True
        self.value = ["N/A", "N/A", "N/A"]

    def tick(self):
        if self.nvidia_smi is None:
            self._set_unavailable("nvidia-smi was not found on PATH")
            return

        try:
            result = subprocess.run(
                [
                    self.nvidia_smi,
                    "--id=0",
                    "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=2,
            )
        except FileNotFoundError as error:
            self.nvidia_smi = None
            self._set_unavailable(str(error))
            return
        except subprocess.CalledProcessError as error:
            details = (error.stderr or "").strip()
            self._set_unavailable(details or f"nvidia-smi exited with status {error.returncode}")
            return
        except subprocess.TimeoutExpired:
            self._set_unavailable("nvidia-smi timed out")
            return
        except OSError as error:
            self._set_unavailable(str(error))
            return

        rows = [row for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True) if row]
        if len(rows) != 1 or len(rows[0]) != 4:
            self._set_unavailable(f"unexpected nvidia-smi output: {result.stdout.strip()!r}")
            return

        try:
            utilization, memory_used, memory_total, temperature = (
                float(value.strip()) for value in rows[0]
            )
        except ValueError:
            self._set_unavailable(f"non-numeric nvidia-smi output: {rows[0]!r}")
            return

        if not all(math.isfinite(value) for value in (utilization, memory_used, memory_total, temperature)) or memory_total <= 0:
            self._set_unavailable(f"invalid nvidia-smi readings: {rows[0]!r}")
            return

        self.unavailable_logged = False
        self.value = [
            f"{utilization:.0f}%",
            f"{memory_used / 1024:.0f}/{memory_total / 1024:.0f}GB",
            f"{temperature:.0f}C",
        ]

class NetworkStats(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)
        self.previous_counters = None

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('network_stats_x'))
        self.set_y(self.config.get('network_stats_y'))
        self.set_font(self.config.get('network_stats_font_file', self.config.get('font_file')))
        self.set_font_size(self.config.get('network_stats_font_size', self.config.get('font_size')))
        self.set_font_color(self.config.get('network_stats_font_color', self.config.get('font_color')))
        self.set_line_space(self.config.get('network_stats_line_space', 0))
        self.set_label(self.config.get('network_stats_label', ["DOWN", "UP"]))

    @staticmethod
    def _format_rate(bytes_per_second):
        if bytes_per_second < 1024:
            return f"{bytes_per_second:.0f}B/s"
        if bytes_per_second < 1024 ** 2:
            return f"{bytes_per_second / 1024:.1f}KB/s"
        return f"{bytes_per_second / (1024 ** 2):.1f}MB/s"

    def tick(self):
        now = time.monotonic()
        counters = psutil.net_io_counters()
        rates = (0, 0)

        if self.previous_counters is not None:
            previous_time, previous_recv, previous_sent = self.previous_counters
            elapsed = now - previous_time
            if elapsed > 0:
                rates = (
                    max(0, counters.bytes_recv - previous_recv) / elapsed,
                    max(0, counters.bytes_sent - previous_sent) / elapsed,
                )

        self.previous_counters = (now, counters.bytes_recv, counters.bytes_sent)
        self.value = [self._format_rate(rate) for rate in rates]

class DiskStats(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)
        self.unavailable_logged = False

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('disk_stats_x'))
        self.set_y(self.config.get('disk_stats_y'))
        self.set_font(self.config.get('disk_stats_font_file', self.config.get('font_file')))
        self.set_font_size(self.config.get('disk_stats_font_size', self.config.get('font_size')))
        self.set_font_color(self.config.get('disk_stats_font_color', self.config.get('font_color')))
        self.set_line_space(self.config.get('disk_stats_line_space', 0))
        self.set_label(self.config.get('disk_stats_label', ["DISK", "FREE"]))

    @staticmethod
    def _physical_disks_from_sysfs(block_path):
        slaves_path = os.path.join(block_path, "slaves")
        try:
            slaves = os.listdir(slaves_path)
        except FileNotFoundError:
            slaves = []

        if slaves:
            disks = set()
            for slave in slaves:
                slave_path = os.path.realpath(os.path.join(slaves_path, slave))
                disks.update(DiskStats._physical_disks_from_sysfs(slave_path))
            return disks

        if os.path.exists(os.path.join(block_path, "partition")):
            return {os.path.basename(os.path.dirname(block_path))}
        return {os.path.basename(block_path)}

    @staticmethod
    def _physical_disks(device):
        if os.name == "nt":
            return {ntpath.normcase(ntpath.normpath(device))}

        try:
            device_stat = os.stat(device)
        except OSError:
            return set()
        if not stat.S_ISBLK(device_stat.st_mode):
            return set()

        sysfs_link = f"/sys/dev/block/{os.major(device_stat.st_rdev)}:{os.minor(device_stat.st_rdev)}"
        if not os.path.exists(sysfs_link):
            return set()
        block_path = os.path.realpath(sysfs_link)
        return DiskStats._physical_disks_from_sysfs(block_path)

    def _set_unavailable(self, reason):
        if not self.unavailable_logged:
            self.logger.error("Disk stats unavailable: %s", reason)
            self.unavailable_logged = True
        self.value = ["N/A", "N/A"]

    def tick(self):
        partitions = psutil.disk_partitions(all=False)
        if os.name == "nt":
            system_drive = os.environ.get("SystemDrive", "")
            system_root = ntpath.normcase(ntpath.normpath(system_drive + os.sep))
            root_partition = next(
                (
                    partition for partition in partitions
                    if ntpath.normcase(ntpath.normpath(partition.mountpoint)) == system_root
                ),
                None,
            )
        else:
            root_partition = next(
                (partition for partition in partitions if partition.mountpoint == os.path.abspath(os.sep) or partition.mountpoint == "/"),
                None,
            )
        if root_partition is None:
            self._set_unavailable("could not identify the system drive filesystem")
            return

        root_disks = self._physical_disks(root_partition.device)
        if not root_disks:
            self._set_unavailable("could not identify the physical disk backing the root filesystem")
            return

        total_size = 0
        total_used = 0
        total_free = 0
        seen_devices = set()
        for partition in partitions:
            device_path = os.path.realpath(partition.device)
            if device_path in seen_devices:
                continue
            physical_disks = self._physical_disks(partition.device)
            if not root_disks.intersection(physical_disks):
                continue

            seen_devices.add(device_path)
            usage = psutil.disk_usage(partition.mountpoint)
            total_size += usage.total
            total_used += usage.used
            total_free += usage.free

        if total_size <= 0:
            self._set_unavailable("no mounted filesystems found on the root filesystem's physical disk")
            return

        self.unavailable_logged = False
        free_gib = total_free / (1024 ** 3)
        if free_gib >= 1024:
            free_space = f"{free_gib / 1024:.1f}TB"
        else:
            free_space = f"{free_gib:.0f}GB"
        self.value = [f"{total_used / total_size * 100:.0f}%", free_space]

class RamUtilizationBar(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_BAR)

        if self.config.get('ram_utilization_bar_orientation', 'vertical') == 'vertical':
            self.set_orientation(ORIENTATION_VERTICAL)
        elif self.config.get('ram_utilization_bar_orientation', 'horizontal') == 'horizontal':
            self.set_orientation(ORIENTATION_HORIZONTAL)

        self.set_background(background)

        if self.config.get('ram_utilization_bar_orientation', 'vertical') == 'vertical':
            self.set_bar_direction(self.config.get('ram_utilization_bar_direction', 'up'))
        elif self.config.get('ram_utilization_bar_orientation', 'horizontal') == 'horizontal':
            self.set_bar_direction(self.config.get('ram_utilization_bar_direction', 'right'))
        
        self.set_x(self.config.get('ram_utilization_bar_x'))
        self.set_y(self.config.get('ram_utilization_bar_y'))
        self.set_bar_width(self.config.get('ram_utilization_bar_width'))
        self.set_bar_height(self.config.get('ram_utilization_bar_height'))
        self.set_bar_scale(self.config.get('ram_utilization_bar_scale'))
        self.set_bar_fill_color(self.config.get('ram_utilization_bar_fill_color', 'yellow'))
        self.set_bar_outline_color(self.config.get('ram_utilization_bar_outline_color', 'red'))

    def tick(self):
        self.value = psutil.virtual_memory().percent

class LoadAverage(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('loadavg_x'))
        self.set_y(self.config.get('loadavg_y'))
        self.set_font(self.config.get('loadavg_font_file'))
        self.set_font_size(self.config.get('loadavg_font_size'))
        self.set_font_color(self.config.get('loadavg_font_color'))

    def tick(self):
        self.value = psutil.getloadavg()
        self.value = str(round(self.value[0], 2)).rjust(5, ' ')

class IOWait(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)
        self.unavailable_logged = False

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('iowait_x'))
        self.set_y(self.config.get('iowait_y'))
        self.set_font(self.config.get('iowait_font_file'))
        self.set_font_size(self.config.get('iowait_font_size'))
        self.set_font_color(self.config.get('iowait_font_color'))

    def tick(self):
        iowait = getattr(psutil.cpu_times(), 'iowait', None)
        if iowait is None:
            if not self.unavailable_logged:
                self.logger.warning("I/O wait stats are unavailable on this platform")
                self.unavailable_logged = True
            self.value = "N/A"
            return

        self.value = str(round(iowait, 2)).rjust(5, ' ')

class NetworkThroughputSend(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('network_throughput_send_x'))
        self.set_y(self.config.get('network_throughput_send_y'))
        self.set_font(self.config.get('network_throughput_send_font_file'))
        self.set_font_size(self.config.get('network_throughput_send_font_size'))
        self.set_font_color(self.config.get('network_throughput_send_font_color'))

    def tick(self):
        if not self.net_send:
            self.net_send = util.NetworkStatistics(util.NETWORK_THROUGHPUT)
            self.net_send.start()

        tp = self.net_send.poll_throughput()
        if tp is not False:
            if tp['send']['bps'] < 1024:
                self.value = "{} B/s".format("%.2f" % tp['send']['kbps'],)
            elif tp['send']['bps'] >= 1024 and tp['send']['bps'] < 10000:
                self.value = "{} KB/s".format("%.2f" % tp['send']['kbps'],)
            else:
                self.value = "{} MB/s".format("%.2f" % tp['send']['mbps'],)
        else:
            self.value = "0 B/s"

    def shutdown(self):
        if self.net_send:
            self.net_send.shutdown()
        
class NetworkThroughputRecv(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('network_throughput_recv_x'))
        self.set_y(self.config.get('network_throughput_recv_y'))
        self.set_font(self.config.get('network_throughput_recv_font_file'))
        self.set_font_size(self.config.get('network_throughput_recv_font_size'))
        self.set_font_color(self.config.get('network_throughput_recv_font_color'))

    def tick(self):
        if not self.net_send:
            self.net_send = util.NetworkStatistics(util.NETWORK_THROUGHPUT)
            self.net_send.start()

        tp = self.net_send.poll_throughput()

        if tp is not False:
            if tp['recv']['bps'] < 1024:
                self.value = "{0} B/s".format("%.2f" % tp['recv']['kbps'],)
            elif tp['recv']['bps'] >= 1024 and tp['recv']['bps'] < 1024 * 1024:
                self.value = "{} KB/s".format("%.2f" % tp['recv']['kbps'],)
            else:
                self.value = "{} MB/s".format("%.2f" % tp['recv']['mbps'],)
        else:
            self.value = "0 B/s"
    
    def shutdown(self):
        if self.net_send:
            self.net_send.shutdown()

        
class NetworkThroughputRecvTotal(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('network_throughput_recv_total_x'))
        self.set_y(self.config.get('network_throughput_recv_total_y'))
        self.set_font(self.config.get('network_throughput_recv_total_font_file'))
        self.set_font_size(self.config.get('network_throughput_recv_total_font_size'))
        self.set_font_color(self.config.get('network_throughput_recv_total_font_color'))

    def tick(self):
        if not self.net_send:
            self.net_send = util.NetworkStatistics(util.NETWORK_TOTAL)
            self.net_send.start()

        tp = self.net_send.poll_total()

        if tp is not False:
            if tp['recv']['bps'] < 1024:
                self.value = "%.2f B/s" % (tp['recv']['kbps'],)
            elif tp['recv']['bps'] >= 1024 and tp['recv']['bps'] < 1024 * 1024:
                self.value = "%.2f KB/s" % (tp['recv']['kbps'],)
            else:
                self.value = "%.2f MB/s" % (tp['recv']['mbps'],)
        else:
            self.value = "0 B/s"

    def shutdown(self):
        if self.net_send:
            self.net_send.shutdown()

class NetworkThroughputSendTotal(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('network_throughput_send_total_x'))
        self.set_y(self.config.get('network_throughput_send_total_y'))
        self.set_font(self.config.get('network_throughput_send_total_font_file'))
        self.set_font_size(self.config.get('network_throughput_send_total_font_size'))
        self.set_font_color(self.config.get('network_throughput_send_total_font_color'))

    def tick(self):
        if not self.net_send:
            self.net_send = util.NetworkStatistics(util.NETWORK_TOTAL)
            self.net_send.start()

        tp = self.net_send.poll_total()

        if tp is not False:
            if tp['send']['bps'] < 1024:
                self.value = "%d B/s" % (tp['send']['kbps'],)
            elif tp['send']['bps'] >= 1024 and tp['send']['bps'] < 10000:
                self.value = "%d KB/s" % (tp['send']['kbps'],)
            else:
                self.value = "%d MB/s" % (tp['send']['mbps'],)
        else:
            self.value = "0 B/s"

    def shutdown(self):
        if self.net_send:
            self.net_send.shutdown()

class CpuFreq(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('cpufreq_x'))
        self.set_y(self.config.get('cpufreq_y'))
        self.set_font(self.config.get('cpufreq_font_file'))
        self.set_font_size(self.config.get('cpufreq_font_size'))
        self.set_font_color(self.config.get('cpufreq_font_color'))

    def tick(self):
        self.value = psutil.cpu_freq().current
        self.value = "{} MHz".format(str(int(self.value)).rjust(5, ' '))

class Uptime(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('uptime_x'))
        self.set_y(self.config.get('uptime_y'))
        self.set_font(self.config.get('uptime_font_file'))
        self.set_font_size(self.config.get('uptime_font_size'))
        self.set_font_color(self.config.get('uptime_font_color'))

    def tick(self):
        ut = uptime.uptime()
        if ut >= 86400:
            self.value = str("{} days".format(int(ut / 86400))).center(10, ' ')
        else:
            self.value = "0 days".center(10, ' ')

class KubernetesPodCount(Widget):
    def __init__(self, config, tmpdir, logger):
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        kubernetes.config.load_kube_config()
        self.client = kubernetes.client.CoreV1Api()
        self.network_client = kubernetes.client.NetworkingV1Api()

        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('kubernetes_pod_count_x'))
        self.set_y(self.config.get('kubernetes_pod_count_y'))
        self.set_font(self.config.get('kubernetes_pod_count_font_file'))
        self.set_font_size(self.config.get('kubernetes_pod_count_font_size'))
        self.set_font_color(self.config.get('kubernetes_pod_count_font_color'))

    def tick(self):
        r = self.client.list_pod_for_all_namespaces(watch=False)
        if len(r.items) < 10:
            self.value = " " + str(len(r.items)).center(3, ' ')
        else:
            self.value = str(len(r.items)).center(3, ' ')

class PrometheusNetworkThroughputRecv(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_network_throughput_recv_x'))
        self.set_y(self.config.get('prometheus_network_throughput_recv_y'))
        self.set_font(self.config.get('prometheus_network_throughput_recv_font_file'))
        self.set_font_size(self.config.get('prometheus_network_throughput_recv_font_size'))
        self.set_font_color(self.config.get('prometheus_network_throughput_recv_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query(query = 'irate(node_network_receive_bytes_total[1m])')
        if metrics:
            total = 0
            for m in metrics:
                total = total + float(m['value'][1])

            if total < 1024:
                self.value = "{} B/s".format("%.2f" % (total,))
            elif total >= 1024 and total < 1024 * 1024:
                self.value = "{} KB/s".format("%.2f" % (total / 1024,))
            else:
                self.value = "{} MB/s".format("%.2f" % (total / 1024 / 1024,))
        else:
            self.value = "0 B/s"
        

class PrometheusNetworkThroughputSend(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_network_throughput_send_x'))
        self.set_y(self.config.get('prometheus_network_throughput_send_y'))
        self.set_font(self.config.get('prometheus_network_throughput_send_font_file'))
        self.set_font_size(self.config.get('prometheus_network_throughput_send_font_size'))
        self.set_font_color(self.config.get('prometheus_network_throughput_send_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query(query = 'irate(node_network_transmit_bytes_total[1m])')
        if metrics:
            total = 0
            for m in metrics:
                total = total + float(m['value'][1])

            if total < 1024:
                self.value = "{} B/s".format("%.2f" % (total,))
            elif total >= 1024 and total < 1024 * 1024:
                self.value = "{} KB/s".format("%.2f" % (total / 1024,))
            else:
                self.value = "{} MB/s".format("%.2f" % (total / 1024 / 1024,))
        else:
            self.value = "0 B/s"
        
class PrometheusOutOfMemory(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_oom_x'))
        self.set_y(self.config.get('prometheus_oom_y'))
        self.set_font(self.config.get('prometheus_oom_font_file'))
        self.set_font_size(self.config.get('prometheus_oom_font_size'))
        self.set_font_color(self.config.get('prometheus_oom_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query(query = 'sum by (namespace, pod) (kube_pod_container_status_restarts_total) * on(namespace, pod) group_left(reason) kube_pod_container_status_last_terminated_reason{reason="OOMKilled"}')
        self.value = 0
        for metric in metrics:
            self.value = self.value + int(metric['value'][1])
        self.value = str(self.value).rjust(4, ' ')[0:4]

class PrometheusFreeNodeMemory(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_free_node_memory_x'))
        self.set_y(self.config.get('prometheus_free_node_memory_y'))
        self.set_font(self.config.get('prometheus_free_node_memory_font_file'))
        self.set_font_size(self.config.get('prometheus_free_node_memory_font_size'))
        self.set_font_color(self.config.get('prometheus_free_node_memory_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query('sum(node_memory_MemFree_bytes)')
        self.value = 0
        for metric in metrics:
            self.value = self.value + int(metric['value'][1])

        self.value = int(self.value)
        if self.value < 1000:
            self.value = "{:d}B".format(int(self.value))
        elif self.value >= 1000 and self.value < 1024000:
            self.value = "{:d}K".format(int(self.value / 1024))
        elif self.value >= 1024000 and self.value < 1048576000:
            self.value = "{:d}M".format(int(self.value / 1024 / 1024))
        else:
            self.value = str("{:d}G".format(int(self.value / 1024 / 1024 / 1024)))[0:3]

        self.value = str(self.value).rjust(4, ' ')

class PrometheusFreeCpuPercent(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_free_cpu_percent_x'))
        self.set_y(self.config.get('prometheus_free_cpu_percent_y'))
        self.set_font(self.config.get('prometheus_free_cpu_percent_font_file'))
        self.set_font_size(self.config.get('prometheus_free_cpu_percent_font_size'))
        self.set_font_color(self.config.get('prometheus_free_cpu_percent_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query(query = 'sum(100 - (100 * avg(1 - rate(node_cpu_seconds_total{mode="idle"}[1m])) by (instance)))/count(100 - (100 * avg(1 - rate(node_cpu_seconds_total{mode="idle"}[1m])) by (instance)))')
        # There is only 1 metric
        for metric in metrics:
            self.value = str("{:d}%".format(int(metric['value'][1].split('.')[0]))).rjust(4, ' ')[0:4]

class PrometheusClusterDiskThroughput(Widget):
    def __init__(self, config, tmpdir, logger):
        self.net_send = False
        Widget.__init__(self, config, tmpdir, logger)

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('prometheus_cluster_disk_throughput_x'))
        self.set_y(self.config.get('prometheus_cluster_disk_throughput_y'))
        self.set_font(self.config.get('prometheus_cluster_disk_throughput_font_file'))
        self.set_font_size(self.config.get('prometheus_cluster_disk_throughput_font_size'))
        self.set_font_color(self.config.get('prometheus_cluster_disk_throughput_font_color'))
        self.set_prometheus_url(self.config.get('prometheus_url'))
        self.set_prometheus_url_disable_ssl(self.config.get('prometheus_url_disable_ssl'))

        self.pclient = prom.PrometheusConnect(url = self.prometheus_url, disable_ssl=self.prometheus_url_disable_ssl)

    def tick(self):
        metrics = self.pclient.custom_query('sum(sum by (device) (rate(container_fs_writes_bytes_total[1m]))) + (sum by (device) (rate(container_fs_reads_bytes_total[1m])))')
        self.value = 0
        for metric in metrics:
            self.value = self.value + int(metric['value'][1].split('.')[0])

        self.value = int(self.value)
        if self.value < 1000:
            self.value = "{:d}B".format(int(self.value))
        elif self.value >= 1000 and self.value < 1024000:
            self.value = "{:d}K".format(int(self.value / 1024))
        elif self.value >= 1024000 and self.value < 1048576000:
            self.value = "{:d}M".format(int(self.value / 1024 / 1024))
        else:
            self.value = str("{:d}G".format(int(self.value / 1024 / 1024 / 1024)))[0:3]

        self.value = str(self.value).rjust(4, ' ')

class OsInfo(Widget):
    def __init__(self, config, tmpdir, logger):
        super().__init__(config, tmpdir, logger)

    @staticmethod
    def _get_os_info():
        system = platform.system()
        if system == "Windows":
            _, release, _, _ = platform.win32_ver()
            try:
                build = int(release.split(".")[-1])
            except (TypeError, ValueError):
                build = None

            if build is not None and build >= 22000:
                name = "Windows 11"
            else:
                name = "Windows 10"

            if build is not None:
                version = str(build)
            elif release:
                version = release
            else:
                version = platform.release() or "Unknown"
            return name, version

        if system == "Linux":
            try:
                with open("/etc/os-release", "r", encoding="utf-8") as os_release:
                    fields = {}
                    for line in os_release:
                        if "=" in line:
                            key, value = line.rstrip("\n").split("=", 1)
                            fields[key] = value.strip('"')
                name = fields.get("NAME") or platform.system()
                version = fields.get("VERSION_ID") or fields.get("VERSION") or platform.release()
                return name, version
            except (FileNotFoundError, OSError):
                return system, platform.release() or "Unknown"

        return system or "Unknown", platform.release() or "Unknown"

    def setup(self, background):
        self.set_type(WIDGET_TYPE_TEXT)
        self.set_background(background)
        self.set_x(self.config.get('os_info_x'))
        self.set_y(self.config.get('os_info_y'))
        self.set_font(self.config.get('os_info_font_file', self.config.get('font_file')))
        self.set_font_size(self.config.get('os_info_font_size', self.config.get('font_size')))
        self.set_font_color(self.config.get('os_info_font_color', self.config.get('font_color')))
        self.set_line_space(self.config.get('os_info_line_space', 0))
        self.set_label(self.config.get('os_info_label', ["OS", "VER"]))
        self.value = self._get_os_info()