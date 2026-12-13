# Windows

## Manual startup

From the repository root:

```powershell
.\windows\start.ps1
.\windows\stop.ps1
```

To use another configuration:

```powershell
.\windows\start.ps1 -Config .\config-picture-starter.yaml
```

## Install as a Windows service

```powershell
.\windows\install-service.ps1 -Config .\config.yaml
.\windows\service-start.ps1
.\windows\service-stop.ps1
.\windows\uninstall-service.ps1
```

The installer creates an automatic-start Windows service using NSSM. Administrator access is requested automatically. Both LCD WinUSB interfaces must be configured before startup.
