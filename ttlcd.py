import usb.core
import usb.util
import usb.backend.libusb1
import sys
import signal
import struct
import yaml
import time
import math
import io
import logging
import argparse
import threading
import os

from PIL import Image

import util
import layouts

if sys.platform == "win32":
	try:
		import libusb_package
	except ImportError:
		libusb_package = None

GLOBAL_INIT_LOCK = 0
MAX_GLOBAL_INIT = 13

GLOBAL_STAT = False
GLOBAL_RUNNING = False

CLASS_WRITE = "write"
CLASS_READ = "read"
CLASS_MAIN = "main"
CLASS_TRIGGER = "trigger"

IMAGE_PACKET_SIZE = 1020
IMAGE_CMD_SIZE = 4
IMAGE_PACKET_LENGTH = IMAGE_PACKET_SIZE + IMAGE_CMD_SIZE

DESIRED_CONFIG = 1
USB_DESCRIPTOR_TIMEOUT = 5000
USB_INIT_READ_TIMEOUT = 1000

class USBControl:
	def __init__(self, dev, logger, endpoint = None):
		self.device = dev
		self.logger = logger
		self.endpoint = endpoint
		self.lock = threading.Lock()
	
	def read(self, buflen = -1, timeout = 10000):
		try:
			with self.lock:
				if buflen >= 0:
					buf = usb.util.create_buffer(buflen)
				else:
					buf = 0
				self.endpoint.read(buf, timeout)
				return(buf)
		except usb.core.USBTimeoutError:
			self.logger.debug("Timed out reading endpoint %s", self.endpoint)
			return(None)
		except usb.core.USBError as e:
			self.logger.warning("USB read failed for endpoint %s: %s", self.endpoint, e)
			return(None)

	def write(self, data = ""):
		try:
			with self.lock:
				written = self.endpoint.write(data)
			if written != len(data):
				# libusb on Windows reports one byte too many for interrupt OUT
				# transfers whose size is an exact endpoint maximum packet size.
				if not (sys.platform == "win32" and written == len(data) + 1):
					self.logger.warning("Short USB write for endpoint %s: %d of %d bytes", self.endpoint, written, len(data))
					return(False)
			return(True)
		except usb.core.USBError as e:
			self.logger.warning("USB write failed for endpoint %s: %s", self.endpoint, e)
			return(False)

	def control(self, bmRquestType, bmRequest, wValue, wIndex, buf = False, buflen = -1):
		try:
			with self.lock:
				if buf != False:
					assert self.device.ctrl_transfer(bmRquestType, bmRequest, wValue, wIndex, buf) == len(buf)
				elif buflen >= 0:
					ret = self.device.ctrl_transfer(bmRquestType, bmRequest, wValue, wIndex, buflen)
					return(''.join([chr(x) for x in ret]))
				else:
					assert self.device.ctrl_transfer(bmRquestType, bmRequest, wValue, wIndex, 0) == 0
		except usb.core.USBError as e:
			self.logger.warning("USB control transfer failed: %s", e)

	def descriptor(self, index, language):
		default_timeout = self.device.default_timeout
		try:
			self.device.default_timeout = USB_DESCRIPTOR_TIMEOUT
			return(usb.util.get_string(self.device, index, language))
		finally:
			self.device.default_timeout = default_timeout

	def build(self, padding_len, *args):
		if padding_len > 0:
			padding = bytes("\x00" * padding_len, 'utf-8')
		
		packstr = "B" * len(args)

		if padding_len > 0:
			packstr = packstr + r'%ds'
			data = struct.pack(packstr % (len(padding),), *args, padding)
		else:
			data = struct.pack(packstr, *args)

		return(data)
	
	def raw_build(self, left_padding_len, right_padding_len, *args):
		packstr = "B" * len(args)
		right_padding = []
		left_padding = []

		if left_padding_len > 0:
			left_padding = bytes("\x00" * left_padding_len, 'utf-8')
			packstr = r'%ds' + packstr
		if right_padding_len > 0:
			right_padding = bytes("\x00" * right_padding_len, 'utf-8')
			packstr = packstr + r'%ds'
		
		if left_padding_len > 0 and right_padding_len > 0:
			data = struct.pack(packstr % (left_padding_len, right_padding_len,), left_padding, *args, right_padding)
		elif right_padding_len > 0:
			data = struct.pack(packstr % (right_padding_len,), *args, right_padding)
		elif left_padding_len > 0:
			data = struct.pack(packstr % (left_padding_len,), left_padding, *args)
		else:
			data = struct.pack(packstr, *args)

		return(data)

class Write(threading.Thread):
	def __init__(self, dev, endpoint, config, logger):
		self.device = dev
		self.endpoint = endpoint
		self.config = config
		self.logger = logger
		self.classes = {}
		self.running = False
		self.logger.info("Loaded Write Driver")
		threading.Thread.__init__(self)
	
	def set_class(self, class_index, cls):
		self.classes[class_index] = cls

	def run(self):
		global GLOBAL_INIT_LOCK, MAX_GLOBAL_INIT, GLOBAL_RUNNING
		self.control = USBControl(self.device, self.logger, self.endpoint)

		self.logger.info("Write Started")

		self.init()

		while self.running:
			if GLOBAL_INIT_LOCK >= 13 and GLOBAL_INIT_LOCK < 14 and GLOBAL_RUNNING:
				time.sleep(2)
				pkt = self.control.build(436, 0x82, 0x01, 0x00, 0x80)
				self.control.write(pkt)
			else:
				time.sleep(0.1)

		self.logger.info("Shutdown Write")
	
	def shutdown(self):
		self.running = False

	def init(self):
		global GLOBAL_INIT_LOCK, MAX_GLOBAL_INIT

		while self.running and GLOBAL_INIT_LOCK < MAX_GLOBAL_INIT:
			if GLOBAL_INIT_LOCK >= 1 and GLOBAL_INIT_LOCK < 2:
				written = self.control.write(self.control.build(436, 0x85, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x85 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")
			if GLOBAL_INIT_LOCK >= 3 and GLOBAL_INIT_LOCK < 4:
				written = self.control.write(self.control.build(436, 0x87, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x87 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")
			if GLOBAL_INIT_LOCK >= 5 and GLOBAL_INIT_LOCK < 6:
				written = self.control.write(self.control.build(436, 0x85, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x85 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")
			if GLOBAL_INIT_LOCK >= 7 and GLOBAL_INIT_LOCK < 8:
				written = self.control.write(self.control.build(436, 0x87, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x87 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")
			if GLOBAL_INIT_LOCK >= 9 and GLOBAL_INIT_LOCK < 10:
				written = self.control.write(self.control.build(436, 0x84, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x84 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")
			if GLOBAL_INIT_LOCK >= 11 and GLOBAL_INIT_LOCK < 12:
				written = self.control.write(self.control.build(436, 0x81, 0x01, 0x00, 0x80))
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step %d: command 0x81 %s", GLOBAL_INIT_LOCK - 1, "sent" if written else "failed")

			time.sleep(0.1)
		
	def write(self, packet):
		self.control.write(packet)

class Read(threading.Thread):
	def __init__(self, dev, endpoint, config, logger):
		self.device = dev
		self.endpoint = endpoint
		self.config = config
		self.logger = logger
		self.running = False
		self.logger.info("Loaded Read Driver")
		threading.Thread.__init__(self)
	
	def run(self):
		global GLOBAL_INIT_LOCK, MAX_GLOBAL_INIT, GLOBAL_RUNNING
		self.control = USBControl(self.device, self.logger, self.endpoint)

		self.logger.info("Read Started")

		self.init()

		while self.running:
			if GLOBAL_INIT_LOCK >= 15 and GLOBAL_INIT_LOCK < 16 and GLOBAL_RUNNING:
				time.sleep(2)
				data = self.control.read(440, 2000)
			else:
				time.sleep(0.1)

		self.logger.info("Shutdown Read")

	def shutdown(self):
		self.running = False

	def init(self):
		global GLOBAL_INIT_LOCK, MAX_GLOBAL_INIT

		while self.running and GLOBAL_INIT_LOCK < MAX_GLOBAL_INIT:
			if GLOBAL_INIT_LOCK >= 2 and GLOBAL_INIT_LOCK < 3:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 2: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 2: response read %s", "completed" if data is not None else "timed out")
			if GLOBAL_INIT_LOCK >= 4 and GLOBAL_INIT_LOCK < 5:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 4: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 4: response read %s", "completed" if data is not None else "timed out")
			if GLOBAL_INIT_LOCK >= 6 and GLOBAL_INIT_LOCK < 7:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 6: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 6: response read %s", "completed" if data is not None else "timed out")
			if GLOBAL_INIT_LOCK >= 8 and GLOBAL_INIT_LOCK < 9:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 8: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 8: response read %s", "completed" if data is not None else "timed out")
			if GLOBAL_INIT_LOCK >= 10 and GLOBAL_INIT_LOCK < 11:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 10: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 10: response read %s", "completed" if data is not None else "timed out")
			if GLOBAL_INIT_LOCK >= 12 and GLOBAL_INIT_LOCK < 13:
				data = self.control.read(440, USB_INIT_READ_TIMEOUT)
				if data is None:
					self.logger.warning("USB initialization step 12: timed out reading endpoint %s", self.endpoint)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB initialization step 12: response read %s", "completed" if data is not None else "timed out")
			
			time.sleep(0.1)

class Main(threading.Thread):
	def __init__(self, dev, endpoint, config, write_endpoint, logger):
		self.device = dev
		self.endpoint = endpoint
		self.config = config
		self.write_endpoint = write_endpoint
		self.logger = logger
		self.running = False
		self.block = False
		self.orientate_image = 0
		self.shutdown_frame_data = None
		self.logger.info("Loaded Main Driver")
		threading.Thread.__init__(self)
	
	def _pause(self):
		self.block = True
	
	def _continue(self):
		self.block = False

	def orientate(self, mode):
		self.orientate_image = mode

	def _frame_packets(self, image_data):
		iterations = math.ceil(len(image_data) / IMAGE_PACKET_SIZE)
		for index in range(iterations):
			start = index * IMAGE_PACKET_SIZE
			chunk = image_data[start:start + IMAGE_PACKET_SIZE]
			if index == 0:
				command = bytes((0x08, iterations, 0x00, 0x80))
			else:
				command = bytes((0x08, index, 0x00, 0x00))
			yield (command + chunk).ljust(IMAGE_PACKET_LENGTH, b"\x00")

	def _send_frame(self, image_data):
		packets = list(self._frame_packets(image_data))
		sent_packets = 0
		for packet in packets:
			while self.block:
				time.sleep(0.25)
			if self.control.write(packet):
				sent_packets += 1
		return sent_packets, len(packets)

	def _wait_for_frame_acknowledgement(self):
		global GLOBAL_STAT

		deadline = time.monotonic() + 3
		while GLOBAL_STAT and time.monotonic() < deadline:
			time.sleep(0.05)
		return not GLOBAL_STAT

	def _create_shutdown_frame_data(self):
		shutdown_screen = self.config.get("shutdown_screen", "black")
		if shutdown_screen is None or (
			isinstance(shutdown_screen, str) and shutdown_screen.lower() == "black"
		):
			image = Image.new("RGB", (480, 128), (0, 0, 0))
		elif isinstance(shutdown_screen, str):
			with Image.open(shutdown_screen) as source:
				image = source.convert("RGB").resize((480, 128))
		else:
			raise ValueError("shutdown_screen must be 'black' or an image file path")

		if self.orientate_image > 0:
			image = image.rotate(self.orientate_image)

		image_buffer = io.BytesIO()
		image.save(
			image_buffer,
			"JPEG",
			quality=80,
			optimize=True,
			progressive=False,
			dpi=util.IMAGE_DEFAULT_DPI,
		)
		return image_buffer.getvalue()

	def _blank_display(self):
		global GLOBAL_STAT

		if not GLOBAL_RUNNING or GLOBAL_INIT_LOCK != 13:
			return

		if not self._wait_for_frame_acknowledgement():
			self.logger.warning("Timed out waiting for previous LCD frame acknowledgement; attempting shutdown frame")

		self.logger.info("Sending LCD shutdown screen")
		if self.shutdown_frame_data is None:
			self.shutdown_frame_data = self._create_shutdown_frame_data()
		sent_packets, total_packets = self._send_frame(self.shutdown_frame_data)
		if sent_packets != total_packets:
			self.logger.warning(
				"LCD shutdown frame transfer: %d/%d packets sent",
				sent_packets,
				total_packets,
			)
			return

		GLOBAL_STAT = True
		if not self._wait_for_frame_acknowledgement():
			self.logger.warning("Timed out waiting for LCD shutdown frame acknowledgement")

	def run(self):
		global GLOBAL_INIT_LOCK, GLOBAL_STAT
		self.control = USBControl(self.device, self.logger, self.endpoint)

		first = 0
		self.init()

		self.logger.info("Main Started")

		layout = False
		if self.config.get('use', False):
			if str(self.config.get('use', '')).upper() == "NODE":
				layout = layouts.Node(self.config, self.logger)
			elif str(self.config.get('use', '')).upper() == "KUBERNETES":
				layout = layouts.Kubernetes(self.config, self.logger)
			else:
				self.logger.critical("no such layout")	
		else:
			self.logger.critical("missing use selector")
		
		if layout:
			if not layout.setup():
				self.logger.info("Layout initialized; waiting for USB initialization")
				while self.running:
					if GLOBAL_INIT_LOCK >= 13 and GLOBAL_INIT_LOCK < 14 and not GLOBAL_STAT:
						if first == 0:
							self.write_endpoint.write(self.control.build(435, 0x12, 0x01, 0x00, 0x80, 0x64))
							if first >= 1:
								first = 2
							else:
								first = 1

						image_path = layout.display(self.orientate_image)

						if self.orientate_image > 0:
							image = Image.open(image_path)
							rotated_image = image.rotate(self.orientate_image)
							rotated_image.save(image_path, "JPEG", quality = 80, optimize = True, progressive = False)

						with open(image_path, "rb") as rd:
							image_data = rd.read()
							iterations = math.ceil(len(image_data) / IMAGE_PACKET_SIZE)
							if first == 1:
								self.logger.info("Sending initial display frame in %d packets", iterations)
							sent_packets, total_packets = self._send_frame(image_data)

						if first == 1:
							self.logger.info("Initial display frame transfer: %d/%d packets sent", sent_packets, total_packets)
						GLOBAL_STAT = True
					else:
						time.sleep(0.1)

				self._blank_display()
				layout.cleanup()
				layout.shutdown()

				self.logger.info("Shutdown Main")
				GLOBAL_STAT = True
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1

	def shutdown(self):
		self.running = False

	def init(self):
		pass

class Trigger(threading.Thread):
	def __init__(self, dev, endpoint, config, logger):
		self.device = dev
		self.endpoint = endpoint
		self.config = config
		self.logger = logger
		self.running = False
		self.logger.info("Loaded Trigger Driver")
		threading.Thread.__init__(self)
	
	def run(self):
		global GLOBAL_INIT_LOCK, GLOBAL_STAT, GLOBAL_RUNNING

		self.logger.info("Trigger Started")

		self.control = USBControl(self.device, self.logger, self.endpoint)

		self.init()

		while self.running:
			if GLOBAL_INIT_LOCK >= 13 and GLOBAL_INIT_LOCK < 14 and GLOBAL_STAT:
				self.control.read(16, 2000)
				GLOBAL_STAT = False
				GLOBAL_RUNNING = True
			time.sleep(0.1)
		
		# Break out of main loop and perform confirmation read to try and avoid device lockup
		while self.running and not GLOBAL_STAT:
			time.sleep(0.1)

		if GLOBAL_INIT_LOCK >= 13 and GLOBAL_INIT_LOCK < 14 and GLOBAL_STAT:
			self.control.read(16, 1000)
			GLOBAL_STAT = False

		self.logger.info("Shutdown Trigger")

	def shutdown(self):
		self.running = False

	def init(self):
		pass

class Control(threading.Thread):
	def __init__(self, dev, config, logger):
		self.device = dev
		self.config = config
		self.logger = logger
		self.running = False
		self.initialization_error = None
		self.logger.info("Loaded Control Driver")
		threading.Thread.__init__(self)
	
	def run(self):
		self.control = USBControl(self.device, self.logger)

		try:
			self.init()
		except usb.core.USBTimeoutError as e:
			self.initialization_error = e
			self.logger.error("USBTimeoutError during device initialization: %s", e)
		except usb.core.USBError as e:
			self.initialization_error = e
			self.logger.error("USBError during device initialization: %s", e)

	def shutdown(self):
		self.running = False

	def init(self):
		global GLOBAL_INIT_LOCK, MAX_GLOBAL_INIT

		while self.running and GLOBAL_INIT_LOCK < MAX_GLOBAL_INIT:
			if GLOBAL_INIT_LOCK >= 0 and GLOBAL_INIT_LOCK < 1:
				for index in [0x02, 0x03, 0x02, 0x03, 0x02, 0x02, 0x02, 0x02, 0x02, 0x02, 0x02, 0x02]:
					for attempt in range(3):
						try:
							self.control.descriptor(index, 0x0409)	# 0x0409 == English (United States)
							break
						except usb.core.USBTimeoutError:
							if attempt == 2:
								raise
							self.logger.warning("USB string descriptor %d timed out; retrying (%d/3)", index, attempt + 1)
							time.sleep(0.1)
				GLOBAL_INIT_LOCK = GLOBAL_INIT_LOCK + 1
				self.logger.info("USB string descriptor preflight completed")
			time.sleep(0.1)

class LcdController:
	def __init__(self, config, logger):
		self.config = config
		self.logger = logger
		self._shutdown = False
		backend = None
		if sys.platform == "win32" and libusb_package is not None:
			backend = usb.backend.libusb1.get_backend(
				find_library=lambda _: libusb_package.get_library_path()
			)
		self.dev = usb.core.find(
			backend=backend,
			idVendor=self.config.get('idVendor'),
			idProduct=self.config.get('idProduct')
		)
		if self.dev is None:
			raise ValueError('Device not found')
		
		self.logger.info("Loaded LcdController")

	def setup(self):
		try:
			self.configuration = self.dev.get_active_configuration()
		except usb.core.USBError:
			self.configuration = None
		
		if self.configuration is None or self.configuration.bConfigurationValue != DESIRED_CONFIG:
			self.dev.set_configuration(DESIRED_CONFIG)

		if os.name != "nt":
			if self.dev.is_kernel_driver_active(0):
				try:
					self.dev.detach_kernel_driver(0)
				except usb.core.USBError as e:
					self.logger.error("Could not detatch kernel driver from interface: %s", str(e))
					sys.exit(1)

			if self.dev.is_kernel_driver_active(1):
				try:
					self.dev.detach_kernel_driver(1)
				except usb.core.USBError as e:
					self.logger.error("Could not detatch kernel driver from interface: %s", str(e))
					sys.exit(2)

		self.interfaces = []
		self.interfaces.append(self.configuration[(0, 0)])
		self.interfaces.append(self.configuration[(1, 0)])

		self.endpoints = []
		self.endpoints.append(self.interfaces[0][0])
		self.endpoints.append(self.interfaces[0][1])
		self.endpoints.append(self.interfaces[1][0])
		self.endpoints.append(self.interfaces[1][1])

		self.init()

	def init(self):
		orientation = self.config.get('orientation', '').upper()

		if orientation == "BOTTOM":
			self.orientation = util.ROTATE_BOTTOM
		elif orientation == "LEFT":
			self.orientation = util.ROTATE_LEFT
		elif orientation == "RIGHT":
			self.orientation = util.ROTATE_RIGHT
		else:
			self.orientation = util.ROTATE_TOP

	def run(self):
		global GLOBAL_RUNNING

		self.control = Control(self.dev, self.config, self.logger)
		self.write = Write(self.dev, self.endpoints[0], self.config, self.logger)
		self.read = Read(self.dev, self.endpoints[1], self.config, self.logger)
		self.main = Main(self.dev, self.endpoints[2], self.config, self.write, self.logger)
		self.trigger = Trigger(self.dev, self.endpoints[3], self.config, self.logger)

		self.write.set_class(CLASS_READ, self.read)
		self.write.set_class(CLASS_MAIN, self.main)
		self.write.set_class(CLASS_TRIGGER, self.trigger)

		self.main.orientate(self.orientation)
		self.main.shutdown_frame_data = self.main._create_shutdown_frame_data()

		if threading.current_thread() is threading.main_thread():
			signal.signal(signal.SIGTERM, signal.default_int_handler)
			if hasattr(signal, "SIGBREAK"):
				signal.signal(signal.SIGBREAK, signal.default_int_handler)

		for thread in (self.control, self.write, self.read, self.main, self.trigger):
			thread.running = True

		self.control.start()
		self.write.start()
		self.read.start()
		self.main.start()
		self.trigger.start()

		while not GLOBAL_RUNNING:
			if self.control.initialization_error is not None:
				error = self.control.initialization_error
				self.shutdown()
				raise RuntimeError("USB device initialization failed") from error
			time.sleep(0.1)

		self.logger.info("ttlcd is running")

		# Wait for Main to exit
		self.main.join()

		# Cleanup
		self.shutdown()

	def shutdown(self):
		if self._shutdown:
			return
		self._shutdown = True

		self.write.shutdown()
		self.read.shutdown()
		self.main.shutdown()
		self.control.shutdown()

		for thread in (self.control, self.write, self.read, self.main):
			if thread.ident is not None:
				while thread.is_alive():
					try:
						thread.join(timeout = 0.25)
					except KeyboardInterrupt:
						self.logger.info("Continuing shutdown...")

		self.trigger.shutdown()
		if self.trigger.ident is not None:
			while self.trigger.is_alive():
				try:
					self.trigger.join(timeout = 0.25)
				except KeyboardInterrupt:
					self.logger.info("Continuing shutdown...")

		usb.util.dispose_resources(self.dev)

def setup_logger(log_file = False, daemon = False):
	logger = logging.getLogger('ttlcd')
	logger.setLevel(logging.INFO)

	if (daemon and log_file) or log_file:
		print(daemon, log_file)
		print("Streaming to log file")
		fh = logging.FileHandler(log_file)
	else:
		print("Streaming to stdout")
		fh = logging.StreamHandler(sys.stdout)

	fh.setLevel(logging.INFO)

	formatstr = '%(asctime)s %(levelname)s %(message)s'
	formatter = logging.Formatter(formatstr)

	fh.setFormatter(formatter)

	logger.addHandler(fh)
	return(logger)

if __name__ == "__main__":
	parser = argparse.ArgumentParser(
		prog = "ttlcd",
		description = 'Controller for the Thermaltake LCD Panel Kit (Tower 200 Mini Chassis Model)',
		epilog = 'Donations are greatly appreciated and can be made at: https://buymeacoffee.com/bekindpleaserewind'
	)

	parser.add_argument('-c', '--config', action = 'store', dest = 'config', help = 'Configuration file for ttlcd', required = True)
	parser.add_argument('-l', '--log-file', action = 'store', dest = 'logfile', help = 'Log file for ttlcd', required = False)
	parser.add_argument('-d', '--daemon', action = 'store_true', dest = 'daemon', help = 'Run as a system daemon', required = False)
	args = parser.parse_args()

	if not args.config or not os.path.exists(args.config):
		print("ttlcd: no such configuration file '%s'", args.config)
		sys.exit(1)

	config = None
	with open(args.config, "r") as fd:
		config = yaml.safe_load(fd.read())

	log_file = False
	if args.logfile:
		log_file =  args.logfile
	else:
		if config.get('log_file', False):
			log_file = config.get('log_file')

	if config.get('daemon', False) or args.daemon:
		if os.name == "nt":
			parser.error("daemon mode is only supported on Unix; set daemon: false and omit --daemon")
		import daemon

		with daemon.DaemonContext(umask = 0o077, ):
			logger = setup_logger(log_file, config.get('daemon', False))
			lcd = LcdController(config, logger)
			lcd.setup()
			lcd.run()
			lcd.shutdown()
	else:
		logger = setup_logger(config.get('log_file', False), config.get('daemon', False))
		try:
			lcd = LcdController(config, logger)
			lcd.setup()
			lcd.run()
			lcd.shutdown()
		except KeyboardInterrupt:
			logger.info("Shutting down...")
			lcd.shutdown()
		
	sys.exit(0)