"""Captura de tela via ADB ou arquivo de imagem."""

import subprocess
import numpy as np
import cv2
import time
import os


class ADBCapture:
    """Captura screenshots e envia toques via ADB."""

    def __init__(self, device_serial=None):
        self.device_serial = device_serial
        self._adb_cmd = ["adb"]
        if device_serial:
            self._adb_cmd += ["-s", device_serial]

    def _run(self, args, capture_output=True):
        cmd = self._adb_cmd + args
        result = subprocess.run(cmd, capture_output=capture_output, timeout=10)
        return result

    def check_connection(self):
        """Verifica se o dispositivo esta conectado."""
        try:
            result = self._run(["devices"])
            output = result.stdout.decode()
            lines = [l for l in output.strip().split("\n")[1:] if l.strip()]
            devices = [l.split("\t") for l in lines if "\t" in l]
            connected = [d for d in devices if d[1].strip() == "device"]
            if not connected:
                print("Nenhum dispositivo Android encontrado.")
                print("Conecte o celular via USB e ative a depuracao USB.")
                return False
            if self.device_serial is None and len(connected) > 0:
                self.device_serial = connected[0][0]
                self._adb_cmd = ["adb", "-s", self.device_serial]
            print(f"Dispositivo conectado: {self.device_serial}")
            return True
        except FileNotFoundError:
            print("ADB nao encontrado. Instale o Android SDK Platform Tools.")
            return False
        except Exception as e:
            print(f"Erro ao verificar conexao: {e}")
            return False

    def screenshot(self):
        """Captura screenshot do dispositivo e retorna como numpy array (BGR)."""
        try:
            result = self._run(["exec-out", "screencap", "-p"])
            if result.returncode != 0:
                return None
            img_array = np.frombuffer(result.stdout, dtype=np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            return img
        except Exception as e:
            print(f"Erro ao capturar tela: {e}")
            return None

    def tap(self, x, y):
        """Envia toque na posicao (x, y)."""
        try:
            self._run(["shell", "input", "tap", str(int(x)), str(int(y))])
            return True
        except Exception as e:
            print(f"Erro ao enviar toque: {e}")
            return False

    def swipe(self, x1, y1, x2, y2, duration_ms=300):
        """Envia gesto de swipe."""
        try:
            self._run(["shell", "input", "swipe",
                       str(int(x1)), str(int(y1)),
                       str(int(x2)), str(int(y2)),
                       str(duration_ms)])
            return True
        except Exception as e:
            print(f"Erro ao enviar swipe: {e}")
            return False

    def get_screen_size(self):
        """Retorna o tamanho da tela (largura, altura)."""
        try:
            result = self._run(["shell", "wm", "size"])
            output = result.stdout.decode().strip()
            size_str = output.split(":")[-1].strip()
            w, h = size_str.split("x")
            return int(w), int(h)
        except Exception:
            return None


class FileCapture:
    """Captura de imagem a partir de arquivo (para testes)."""

    def __init__(self, image_path):
        self.image_path = image_path
        self.img = cv2.imread(image_path)
        if self.img is None:
            raise ValueError(f"Nao foi possivel carregar: {image_path}")
        self.screen_w = self.img.shape[1]
        self.screen_h = self.img.shape[0]

    def check_connection(self):
        return self.img is not None

    def screenshot(self):
        return self.img.copy()

    def tap(self, x, y):
        print(f"[SIMULADO] Toque em ({x}, {y})")
        return True

    def get_screen_size(self):
        return self.screen_w, self.screen_h
