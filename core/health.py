import psutil
import time
from typing import Dict, Any, List

class HealthMonitor:
    """Monitors system resources, optimal for strict DisCloud limits."""
    def __init__(self):
        self.start_time = time.time()
        self.registered_modules: List[str] = []

    @property
    def modules(self) -> List[str]:
        return self.registered_modules

    def register_module(self, module_name: str):
        """Allows future modules to hook into the health tracking system."""
        if module_name not in self.registered_modules:
            self.registered_modules.append(module_name)

    def get_uptime(self) -> float:
        return time.time() - self.start_time

    def get_system_metrics(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory()
        return {
            "cpu_usage_percent": psutil.cpu_percent(interval=None),
            "ram_usage_mb": vm.used / (1024 * 1024),
            "ram_total_mb": vm.total / (1024 * 1024),
            "uptime_seconds": self.get_uptime(),
            "loaded_modules": len(self.registered_modules),
            "module_list": self.registered_modules
        }
