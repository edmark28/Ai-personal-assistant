"""Live PC health: CPU, RAM, disk, battery, temperatures, GPU, network, top processes."""
import platform
import shutil
import subprocess
import time

import psutil

_last_net = {"t": time.time(), "io": psutil.net_io_counters()}
psutil.cpu_percent(None)  # prime the counter


def _gpu() -> dict | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
        ).stdout.strip().splitlines()[0]
        name, util, temp, used, total = [x.strip() for x in out.split(",")]
        return {"name": name, "util": float(util), "temp": float(temp),
                "mem_pct": round(100 * float(used) / float(total), 1)}
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return None


def _cpu_temp() -> float | None:
    try:
        temps = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return None  # not available on Windows/macOS without extra tools
    for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
        if temps.get(key):
            return max(t.current for t in temps[key])
    return None


def status(include_processes: bool = False) -> dict:
    now, io = time.time(), psutil.net_io_counters()
    dt = max(now - _last_net["t"], 0.001)
    down = (io.bytes_recv - _last_net["io"].bytes_recv) / dt
    up = (io.bytes_sent - _last_net["io"].bytes_sent) / dt
    _last_net.update(t=now, io=io)

    vm = psutil.virtual_memory()
    disk_root = "C:\\" if platform.system() == "Windows" else "/"
    du = psutil.disk_usage(disk_root)
    batt = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    data = {
        "host": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu": psutil.cpu_percent(None),
        "cpu_temp": _cpu_temp(),
        "ram": vm.percent,
        "ram_used_gb": round(vm.used / 1e9, 1),
        "ram_total_gb": round(vm.total / 1e9, 1),
        "disk": du.percent,
        "disk_free_gb": round(du.free / 1e9, 1),
        "battery": round(batt.percent) if batt else None,
        "plugged": batt.power_plugged if batt else None,
        "uptime_h": round((now - psutil.boot_time()) / 3600, 1),
        "net_down_kbps": round(down / 1024, 1),
        "net_up_kbps": round(up / 1024, 1),
        "gpu": _gpu(),
    }
    if include_processes:
        procs = []
        for p in psutil.process_iter(["name", "cpu_percent", "memory_percent"]):
            procs.append(p.info)
        procs.sort(key=lambda p: (p["memory_percent"] or 0), reverse=True)
        data["top_processes"] = [
            {"name": p["name"], "mem_pct": round(p["memory_percent"] or 0, 1)} for p in procs[:8]
        ]
    return data


def alerts() -> list[str]:
    s, out = status(), []
    if s["disk"] >= 95:
        out.append(f"Your main drive is {s['disk']}% full, only {s['disk_free_gb']} GB left.")
    if s["battery"] is not None and s["battery"] <= 15 and not s["plugged"]:
        out.append(f"Laptop battery is at {s['battery']}% and not charging.")
    if s["cpu_temp"] and s["cpu_temp"] >= 90:
        out.append(f"CPU temperature is {s['cpu_temp']:.0f}°C, which is very hot.")
    if s["gpu"] and s["gpu"]["temp"] >= 88:
        out.append(f"GPU temperature is {s['gpu']['temp']:.0f}°C.")
    return out
