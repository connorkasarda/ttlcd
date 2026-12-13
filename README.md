# ttlcd
Cross-platform controller for the Thermaltake LCD Panel Kit (Tower 200 Mini Chassis Model)

![Thermaltake LCD Panel Kit running ttlcd](https://raw.githubusercontent.com/bekindpleaserewind/ttlcd/main/contrib/ttlcd.jpg)

## Overview
Implementation (rough at that) of the Thermaltake LCD Panel API.  Currently there are widgets for Kubernetes, Prometheus and stand alone nodes.

Background images are streamed as fast as they can be processed (a few frames per second usually). Supported resolution is 480x128, and images are sent to the LCD as non-progressive JPEGs via JFIF streams. See contrib/background.jpg for an example image. Animated GIFs are not supported; only their first frame is used.

## Usage
### Source
General source build instructions.

1. Install the pip modules by running ```pip install -r requirements.txt```. I recommend doing this in a python virtual environment dedicated to ttlcd.
2. If you wish to run as a user other than root, you'll need to provide access to the usb device via udev.  See the section "Permissions and USB Devices".
3. Copy either ```config-picture-starter.yaml``` or ```config-computer-stats-starter.yaml``` to ```config.yaml```. Edit its ```background``` path and any widget settings as desired. Run the command from the repository root so the bundled relative asset paths resolve.
4. Execute ```python ttlcd.py -c config.yaml```.

The computer-stats starter shows CPU, auto-detected NVIDIA GPU, and RAM stats, aggregate network receive/send rates, plus usage and free space across mounted filesystems on the OS drive.

### Windows

1. Install Python and create a virtual environment in the repository directory: `py -m venv .venv`.
2. Install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Install a libusb-compatible driver for the LCD device (for example, WinUSB with Zadig). Replacing a device's USB driver may affect other software that uses it.
4. Copy a starter config to `config.yaml`, then run `.\.venv\Scripts\python.exe .\ttlcd.py --config .\config.yaml` from the repository directory. Stop it with Ctrl+C. Keep `daemon: false`; Unix daemon and service scripts are not used on Windows.

The computer-stats layout supports Windows CPU, memory, GPU, and network statistics. Disk statistics report the system drive's volume; I/O wait is unavailable on Windows.

### Manual background run

From the repository directory, run `./start.sh` to launch ttlcd with `config.yaml`, or pass another config file, for example `./start.sh config-computer-stats-starter.yaml`. The script prompts for sudo if needed, writes its PID to `/run/ttlcd.pid`, and logs to `/var/log/ttlcd.log`. Run `./stop.sh` to stop it cleanly. These scripts only manage a manual background run; they do not install or configure a boot-time service. Keep any other controller for the same LCD stopped while ttlcd runs.

### Boot-time service

Run `./install-service.sh` from the repository directory to install and enable the systemd service for the next boot. It uses `config.yaml` by default, or accepts another config path, and disables the known competing `tt-lcd-rc.service` user unit. The installer enables boot-time startup but does not start ttlcd immediately. Use `./service-start.sh` and `./service-stop.sh` to start or stop the service now; systemd stops it cleanly during shutdown. By default, ttlcd sends a black frame when it stops or the system shuts down. Set `shutdown_screen` to an image path to show a custom 480x128 screen instead, or to `black` to blank it. This updates the displayed image but does not cut LCD power. At the next service startup, the configured display content is sent again. View service logs with `journalctl -u ttlcd.service -f`.

The manual `./start.sh [config.yaml]` and `./stop.sh` scripts remain available when the service is stopped or has failed. To use manual mode while the service is enabled, stop the service first with `./service-stop.sh`; the shared lock prevents both launch paths from accessing the LCD at once. The service runs as root for USB access and requires `daemon: false` in its configuration.

## Permissions and USB Devices

See https://github.com/pyusb/pyusb/blob/master/docs/faq.rst#how-to-practically-deal-with-permission-issues-on-linux for further information on configuring udev rules for allowing unprivileged access to USB devices.

## Donations

If you are feeling nice today, I would be extremely greatful if you bought me a coffee on https://buymeacoffee.com/bekindpleaserewind
