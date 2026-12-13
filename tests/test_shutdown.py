import io
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import ttlcd


class LcdShutdownTests(unittest.TestCase):
    def test_frame_packets_use_start_and_continuation_headers(self):
        main = ttlcd.Main.__new__(ttlcd.Main)
        packets = list(main._frame_packets(bytes(range(256)) * 4 + b"x"))

        self.assertEqual(len(packets), 2)
        self.assertEqual(len(packets[0]), 1024)
        self.assertEqual(len(packets[1]), 1024)
        self.assertEqual(packets[0][:4], bytes((0x08, 2, 0x00, 0x80)))
        self.assertEqual(packets[1][:4], bytes((0x08, 1, 0x00, 0x00)))
        self.assertEqual(packets[1][4:9], bytes((252, 253, 254, 255, ord("x"))))
        self.assertEqual(packets[1][9:], bytes(1015))

    def test_shutdown_sends_black_frame_and_waits_for_acknowledgement(self):
        main = ttlcd.Main.__new__(ttlcd.Main)
        main.logger = Mock()
        main.config = {}
        main.orientate_image = 0
        main.shutdown_frame_data = None
        main._send_frame = Mock(return_value=(1, 1))

        def acknowledge_frame(_):
            ttlcd.GLOBAL_STAT = False

        with (
            patch.object(ttlcd, "GLOBAL_RUNNING", True),
            patch.object(ttlcd, "GLOBAL_INIT_LOCK", 13),
            patch.object(ttlcd, "GLOBAL_STAT", False),
            patch("ttlcd.time.sleep", side_effect=acknowledge_frame),
        ):
            main._blank_display()
            image_data = main._send_frame.call_args.args[0]

        with Image.open(io.BytesIO(image_data)) as image:
            self.assertEqual(image.size, (480, 128))
            self.assertEqual(image.convert("RGB").getpixel((240, 64)), (0, 0, 0))

    def test_shutdown_waits_for_previous_frame_ack_before_sending_black_frame(self):
        main = ttlcd.Main.__new__(ttlcd.Main)
        main.logger = Mock()
        main.config = {}
        main.orientate_image = 0
        main.shutdown_frame_data = None
        sent_with_pending_ack = []

        def send_frame(_):
            sent_with_pending_ack.append(ttlcd.GLOBAL_STAT)
            return (1, 1)

        main._send_frame = Mock(side_effect=send_frame)

        def acknowledge_frame(_):
            ttlcd.GLOBAL_STAT = False

        with (
            patch.object(ttlcd, "GLOBAL_RUNNING", True),
            patch.object(ttlcd, "GLOBAL_INIT_LOCK", 13),
            patch.object(ttlcd, "GLOBAL_STAT", True),
            patch("ttlcd.time.sleep", side_effect=acknowledge_frame),
        ):
            main._blank_display()

        self.assertEqual(sent_with_pending_ack, [False])

    def test_shutdown_still_sends_frame_when_previous_ack_times_out(self):
        main = ttlcd.Main.__new__(ttlcd.Main)
        main.logger = Mock()
        main.config = {}
        main.orientate_image = 0
        main.shutdown_frame_data = None
        main._send_frame = Mock(return_value=(1, 1))

        with (
            patch.object(ttlcd, "GLOBAL_RUNNING", True),
            patch.object(ttlcd, "GLOBAL_INIT_LOCK", 13),
            patch.object(ttlcd, "GLOBAL_STAT", True),
            patch.object(main, "_wait_for_frame_acknowledgement", side_effect=[False, False]),
        ):
            main._blank_display()

        main._send_frame.assert_called_once()
        main.logger.warning.assert_any_call(
            "Timed out waiting for previous LCD frame acknowledgement; attempting shutdown frame"
        )

    def test_shutdown_screen_can_load_a_configured_image(self):
        main = ttlcd.Main.__new__(ttlcd.Main)
        main.config = {}
        main.orientate_image = 0

        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = os.path.join(temp_dir, "shutdown.png")
            Image.new("RGB", (24, 12), (200, 30, 40)).save(image_path)
            main.config["shutdown_screen"] = image_path
            image_data = main._create_shutdown_frame_data()

        with Image.open(io.BytesIO(image_data)) as image:
            self.assertEqual(image.size, (480, 128))
            red, green, blue = image.convert("RGB").getpixel((240, 64))
            self.assertGreater(red, 180)
            self.assertLess(green, 50)
            self.assertLess(blue, 60)
