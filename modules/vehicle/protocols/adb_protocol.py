"""
ADB协议适配器
负责与车辆设备通过ADB协议进行通信，包括命令发送、响应解析、连接管理等。
"""
import subprocess
import threading
import time

class ADBProtocolAdapter:
    """
    ADB协议适配器，提供连接、断开、命令发送与响应解析等接口。
    """
    def __init__(self, device_id=None, timeout=10):
        self.device_id = device_id
        self.timeout = timeout
        self.connected = False
        self.lock = threading.Lock()
        
    def check_process_running(self, process_name):
        """
        检查指定进程是否正在运行
        :param process_name: 进程名（如 'com.android.shell' 或具体命令名）
        :return: bool 是否存在
        """
        if not self.connected:
            raise RuntimeError("ADB未连接")
        # 优先使用pidof，若不支持则用ps
        try:
            pid = self.shell(f"pidof {process_name}")
            if pid and pid.strip():
                return True
        except Exception:
            pass
        # 使用ps查找
        try:
            ps_output = self.shell("ps")
            for line in ps_output.splitlines():
                if process_name in line:
                    return True
        except Exception:
            pass
        return False
   

    def connect(self):
        """连接到ADB设备，支持自动检测设备"""
        with self.lock:
            try:
                cmd = ["adb", "devices"]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
                lines = result.stdout.strip().splitlines()
                device_list = []
                for line in lines[1:]:  # 跳过第一行 'List of devices attached'
                    parts = line.split()
                    if len(parts) >= 2 and parts[1] == "device":
                        device_list.append(parts[0])
                if not device_list:
                    self.connected = False
                    raise RuntimeError("未检测到任何ADB设备，请检查连接")
                if not self.device_id:
                    self.device_id = device_list[0]
                elif self.device_id not in device_list:
                    self.connected = False
                    raise RuntimeError(f"设备 {self.device_id} 未连接")
                self.connected = True
                return True
            except Exception as e:
                self.connected = False
                raise RuntimeError(f"ADB连接失败: {e}")

    def disconnect(self):
        """断开ADB连接（实际ADB无需断开，标记状态）"""
        with self.lock:
            self.connected = False

    def send_command(self, command):
        """发送ADB命令并返回响应"""
        if not self.connected:
            raise RuntimeError("ADB未连接")
        cmd = ["adb"]
        if self.device_id:
            cmd += ["-s", self.device_id]
        cmd += command.split()

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)
            return result.stdout.strip()
        except Exception as e:
            raise RuntimeError(f"命令执行失败: {e}")

    def shell(self, shell_cmd):
        """通过adb shell执行命令"""
        return self.send_command(f"shell {shell_cmd}")

    def is_connected(self):
        """检查连接状态"""
        return self.connected

# 示例用法
if __name__ == "__main__":
    adapter = ADBProtocolAdapter(device_id="emulator-5554")
    try:
        adapter.connect()
        # shell命令示例
        print(adapter.shell("echo Hello ADB"))
        # send_command用法示例：获取设备属性
        output = adapter.send_command("shell getprop ro.product.model")
        print(f"设备型号: {output}")
    except Exception as e:
        print(f"错误: {e}")
    finally:
        adapter.disconnect()
