# ttlcd
Cross-platform controller for the Thermaltake LCD Panel Kit (Tower 200 Mini Chassis Model)

## Overview
Implementation (rough at that) of the Thermaltake LCD Panel API.  Currently there are widgets for Kubernetes, Prometheus and stand alone nodes.

Background images are streamed as fast as they can be processed (a few frames per second usually). Supported resolution is 480x128, and images are sent to the LCD as non-progressive JPEGs via JFIF streams. See contrib/background-stats.png for an example image. Animated GIFs are not supported; only their first frame is used.

## Usage
### Source
General source build instructions.

1. Install the pip modules by running ```pip install -r requirements.txt```. I recommend doing this in a python virtual environment dedicated to ttlcd.
2. If you wish to run as a user other than root, you'll need to provide access to the usb device via udev.  See the section "Permissions and USB Devices".
3. Copy either ```config-picture-starter.yaml``` or ```config-computer-stats-starter.yaml``` to ```config.yaml```. Edit its ```background``` path and any widget settings as desired. Run the command from the repository root so the bundled relative asset paths resolve.
4. Execute ```python ttlcd.py -c config.yaml```.

The computer-stats starter shows CPU, auto-detected NVIDIA GPU, and RAM stats, aggregate network receive/send rates, plus usage and free space across mounted filesystems on the OS drive.

The computer-stats starter begins with an OS column showing the distribution or Windows release and version/build. The remaining CPU, network, GPU, disk, and RAM columns use uniform 80-pixel spacing.

### Windows

1. Install Python and create a virtual environment in the repository directory: `py -m venv .venv`.
2. Install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Install a libusb-compatible WinUSB driver for both LCD interfaces with Zadig. Replacing these drivers may affect other software that uses the LCD.
4. Copy a starter config to `config.yaml`, then run `windows\start.ps1` or `.\venv\Scripts\python.exe .\ttlcd.py --config .\config.yaml`. Stop manual mode with `windows\stop.ps1` or Ctrl+C. Keep `daemon: false`.

To install ttlcd as a boot-time Windows service, run `windows\install-service.ps1` from an elevated/developer shell. The installer prompts for administrator access, validates `daemon: false`, and creates the `ttlcd` Windows service with automatic startup. Start and stop it with `windows\service-start.ps1` and `windows\service-stop.ps1`. Uninstall it with `windows\uninstall-service.ps1`.

The computer-stats layout supports Windows CPU, memory, GPU, and network statistics. Disk statistics report the system drive's volume; I/O wait is unavailable on Windows.

### Manual background run

From the repository directory, run `./linux/start.sh` to launch ttlcd with `config.yaml`, or pass another config file, for example `./linux/start.sh config-computer-stats-starter.yaml`. The script prompts for sudo if needed, writes its PID to `/run/ttlcd.pid`, and logs to `/var/log/ttlcd.log`. Run `./linux/stop.sh` to stop it cleanly. These scripts only manage a manual background run; they do not install or configure a boot-time service.

### Boot-time service

Run `./linux/install-service.sh` from the repository directory to install and enable the systemd service for the next boot. It uses `config.yaml` by default, or accepts another config path. The installer enables boot-time startup but does not start ttlcd immediately. Use `./linux/service-start.sh` and `./linux/service-stop.sh` to start or stop the service now. By default, ttlcd sends a black frame when it stops or the system shuts down. Set `shutdown_screen` to an image path to show a custom 480x128 screen instead, or to `black` to blank it.

## Repository layout

- `ttlcd.py`, `layouts.py`, `widgets.py`, and `util.py` contain the cross-platform application.
- `linux/` contains Linux and systemd entry-point scripts.
- `windows/` contains Windows and NSSM entry-point scripts.

Use the platform folders for discoverability; use the root shortcuts for existing automation.

## Permissions and USB Devices

See https://github.com/pyusb/pyusb/blob/master/docs/faq.rst#how-to-practically-deal-with-permission-issues-on-linux for further information on configuring udev rules for allowing unprivileged access to USB devices.

## Donations

If you are feeling nice today, I would be extremely greatful if you bought me a coffee on https://buymeacoffee.com/bekindpleaserewind
