"""Detector e handler de propagandas no jogo."""

import cv2
import numpy as np
import time
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class AdState:
    """Estado da propaganda detectada."""
    is_ad: bool = False
    close_button: Optional[Tuple[int, int]] = None
    ad_type: str = "unknown"
    countdown_remaining: int = 0
    confidence: float = 0.0


class AdHandler:
    """Detecta e fecha propagandas automaticamente."""

    def __init__(self, capture):
        self.capture = capture
        self.ad_start_time = None
        self.last_game_screen = None
        self.ad_count = 0
        self.max_ad_wait = 45
        self.check_interval = 1.0

    def detect_ad(self, img) -> AdState:
        """Detecta se a tela atual e uma propaganda."""
        if img is None:
            return AdState()

        state = AdState()
        h, w = img.shape[:2]

        is_game = self._is_game_screen(img)
        if is_game:
            self.last_game_screen = img.copy()
            return AdState(is_ad=False)

        close_btn = self._find_close_button(img)
        skip_btn = self._find_skip_button(img)
        has_ad_indicators = self._has_ad_indicators(img)

        if close_btn or skip_btn or has_ad_indicators:
            state.is_ad = True
            state.close_button = close_btn or skip_btn
            state.confidence = 0.9 if (close_btn or skip_btn) else 0.6

            if close_btn:
                state.ad_type = "closeable"
            elif skip_btn:
                state.ad_type = "skippable"
            else:
                state.ad_type = "waiting"

        return state

    def _is_game_screen(self, img) -> bool:
        """Verifica se e a tela do jogo (nao propaganda)."""
        h, w = img.shape[:2]

        top_region = img[0:int(h*0.12), :, :]
        hsv = cv2.cvtColor(top_region, cv2.COLOR_BGR2HSV)

        brown_lower = np.array([8, 30, 60])
        brown_upper = np.array([25, 180, 180])
        brown_mask = cv2.inRange(hsv, brown_lower, brown_upper)
        brown_pct = cv2.countNonZero(brown_mask) / (top_region.shape[0] * top_region.shape[1])

        gray = cv2.cvtColor(top_region, cv2.COLOR_BGR2GRAY)
        nivel_match = False
        for template_text in ["NIVEL", "NÍVEL", "LEVEL"]:
            pass

        if brown_pct > 0.15:
            return True

        play_region = img[int(h*0.25):int(h*0.80), int(w*0.1):int(w*0.9), :]
        play_hsv = cv2.cvtColor(play_region, cv2.COLOR_BGR2HSV)
        sat = play_hsv[:, :, 1]
        high_sat = np.sum(sat > 80) / sat.size
        if high_sat > 0.15 and brown_pct > 0.05:
            return True

        return False

    def _find_close_button(self, img) -> Optional[Tuple[int, int]]:
        """Procura o botao X para fechar a propaganda."""
        h, w = img.shape[:2]

        regions = [
            (int(w*0.85), 0, w, int(h*0.12)),
            (0, 0, int(w*0.15), int(h*0.12)),
            (int(w*0.80), 0, w, int(h*0.15)),
            (0, 0, int(w*0.20), int(h*0.15)),
            (int(w*0.85), int(h*0.88), w, h),
            (0, int(h*0.88), int(w*0.15), h),
        ]

        for rx1, ry1, rx2, ry2 in regions:
            roi = img[ry1:ry2, rx1:rx2]
            if roi.size == 0:
                continue

            result = self._detect_x_in_region(roi)
            if result:
                local_x, local_y = result
                return (rx1 + local_x, ry1 + local_y)

        return None

    def _detect_x_in_region(self, roi) -> Optional[Tuple[int, int]]:
        """Detecta um X (botao fechar) numa regiao."""
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape

        _, thresh_white = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)
        _, thresh_dark = cv2.threshold(gray, 80, 255, cv2.THRESH_BINARY_INV)

        for thresh in [thresh_white, thresh_dark]:
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in contours:
                area = cv2.contourArea(c)
                if area < 100 or area > 5000:
                    continue

                x, y, cw, ch = cv2.boundingRect(c)
                aspect = cw / max(ch, 1)
                if not (0.6 < aspect < 1.6):
                    continue

                roi_contour = thresh[y:y+ch, x:x+cw]
                if roi_contour.size == 0:
                    continue

                fill_ratio = cv2.countNonZero(roi_contour) / (cw * ch)
                if 0.1 < fill_ratio < 0.6:
                    center_x = x + cw // 2
                    center_y = y + ch // 2
                    return (center_x, center_y)

        edges = cv2.Canny(gray, 50, 150)
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, 15,
                                minLineLength=10, maxLineGap=5)
        if lines is not None and len(lines) >= 2:
            for i, l1 in enumerate(lines):
                for l2 in lines[i+1:]:
                    x1a, y1a, x2a, y2a = l1[0]
                    x1b, y1b, x2b, y2b = l2[0]

                    angle_a = np.arctan2(y2a-y1a, x2a-x1a) * 180 / np.pi
                    angle_b = np.arctan2(y2b-y1b, x2b-x1b) * 180 / np.pi

                    angle_diff = abs(abs(angle_a - angle_b) - 90)
                    if angle_diff < 25:
                        cx = (x1a + x2a + x1b + x2b) // 4
                        cy = (y1a + y2a + y1b + y2b) // 4
                        return (cx, cy)

        return None

    def _find_skip_button(self, img) -> Optional[Tuple[int, int]]:
        """Procura botoes 'Pular', 'Skip', 'Fechar'."""
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        regions = [
            (int(w*0.60), int(h*0.85), w, h),
            (int(w*0.70), 0, w, int(h*0.15)),
            (0, int(h*0.85), int(w*0.40), h),
            (int(w*0.30), int(h*0.85), int(w*0.70), h),
        ]

        for rx1, ry1, rx2, ry2 in regions:
            roi = img[ry1:ry2, rx1:rx2]
            if roi.size == 0:
                continue

            roi_gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(roi_gray, 200, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            for c in contours:
                x, y, cw, ch = cv2.boundingRect(c)
                aspect = cw / max(ch, 1)
                area = cw * ch
                if area > 500 and 1.5 < aspect < 6 and ch > 15:
                    center_x = rx1 + x + cw // 2
                    center_y = ry1 + y + ch // 2
                    return (center_x, center_y)

        return None

    def _has_ad_indicators(self, img) -> bool:
        """Detecta indicadores gerais de propaganda."""
        h, w = img.shape[:2]

        if self.last_game_screen is not None:
            last_small = cv2.resize(self.last_game_screen, (160, 90))
            curr_small = cv2.resize(img, (160, 90))
            diff = cv2.absdiff(last_small, curr_small)
            mean_diff = np.mean(diff)
            if mean_diff > 80:
                return True

        corners = [
            img[0:30, 0:30],
            img[0:30, w-30:w],
            img[h-30:h, 0:30],
            img[h-30:h, w-30:w],
        ]
        for corner in corners:
            if corner.size > 0:
                std = np.std(corner)
                if std < 5:
                    pass

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        white_pct = np.sum(gray > 240) / gray.size
        black_pct = np.sum(gray < 15) / gray.size
        if white_pct > 0.70 or black_pct > 0.70:
            return True

        return False

    def handle_ad(self, verbose=True):
        """Loop completo para lidar com propaganda. Retorna quando o jogo voltar."""
        if verbose:
            print("\n[AD] Propaganda detectada! Aguardando...")

        self.ad_start_time = time.time()
        self.ad_count += 1
        attempts = 0
        max_attempts = 60

        while attempts < max_attempts:
            elapsed = time.time() - self.ad_start_time
            if elapsed > self.max_ad_wait:
                if verbose:
                    print(f"[AD] Tempo limite ({self.max_ad_wait}s). Tentando fechar...")
                self._try_force_close()
                time.sleep(1)

            img = self.capture.screenshot()
            if img is None:
                time.sleep(1)
                attempts += 1
                continue

            if self._is_game_screen(img):
                if verbose:
                    print(f"[AD] Jogo voltou! (propaganda #{self.ad_count}, "
                          f"durou {elapsed:.0f}s)")
                self.last_game_screen = img.copy()
                time.sleep(0.5)
                return True

            ad_state = self.detect_ad(img)

            if ad_state.close_button:
                cx, cy = ad_state.close_button
                if verbose:
                    print(f"[AD] Botao fechar encontrado em ({cx}, {cy}). Tocando...")
                self.capture.tap(cx, cy)
                time.sleep(1.5)

                img2 = self.capture.screenshot()
                if img2 is not None and self._is_game_screen(img2):
                    if verbose:
                        print(f"[AD] Propaganda fechada! (durou {elapsed:.0f}s)")
                    self.last_game_screen = img2.copy()
                    return True
            else:
                if verbose and attempts % 5 == 0:
                    remaining = max(0, 30 - elapsed)
                    print(f"[AD] Aguardando propaganda... "
                          f"({elapsed:.0f}s, ~{remaining:.0f}s restantes)")

            time.sleep(self.check_interval)
            attempts += 1

        if verbose:
            print("[AD] Nao conseguiu fechar a propaganda automaticamente.")
            print("[AD] Tentando toque no centro da tela...")

        self._try_force_close()
        time.sleep(2)
        return False

    def _try_force_close(self):
        """Tenta fechar a propaganda com toques em posicoes comuns de X."""
        img = self.capture.screenshot()
        if img is None:
            return
        h, w = img.shape[:2]

        positions = [
            (w - 40, 50),
            (40, 50),
            (w - 40, 80),
            (40, 80),
            (w - 50, h - 50),
            (w // 2, h - 60),
            (w - 30, 30),
            (30, 30),
        ]

        for x, y in positions:
            self.capture.tap(x, y)
            time.sleep(0.5)

            img2 = self.capture.screenshot()
            if img2 is not None and self._is_game_screen(img2):
                return

    def is_reward_ad_prompt(self, img) -> Optional[Tuple[int, int]]:
        """Detecta prompt 'Assistir ad para ganhar recompensa' e retorna
        posicao do botao 'Nao, obrigado' / 'No thanks'."""
        if img is None:
            return None

        h, w = img.shape[:2]

        center_region = img[int(h*0.3):int(h*0.7), int(w*0.1):int(w*0.9)]
        gray = cv2.cvtColor(center_region, cv2.COLOR_BGR2GRAY)

        dark_pct = np.sum(gray < 60) / gray.size
        if dark_pct > 0.3:
            bottom_half = center_region[center_region.shape[0]//2:, :]
            gray_bottom = cv2.cvtColor(bottom_half, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(gray_bottom, 150, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            buttons = []
            for c in contours:
                x, y, cw, ch = cv2.boundingRect(c)
                if cw > 60 and ch > 20 and cw/ch > 1.5:
                    buttons.append((x, y, cw, ch))

            if len(buttons) >= 2:
                buttons.sort(key=lambda b: b[1], reverse=True)
                bx, by, bw, bh = buttons[0]
                abs_x = int(w*0.1) + bx + bw//2
                abs_y = int(h*0.3) + center_region.shape[0]//2 + by + bh//2
                return (abs_x, abs_y)

        return None
