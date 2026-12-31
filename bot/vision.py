"""Visao computacional - detecta parafusos, cores e estado do jogo."""

import cv2
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import os
import config


@dataclass
class Screw:
    """Representa um parafuso detectado."""
    x: int
    y: int
    radius: int
    color: str
    color_bgr: Tuple[int, int, int]
    blocked: bool = False
    shape_id: int = -1
    confidence: float = 0.0


@dataclass
class Box:
    """Representa uma caixa coletora no topo."""
    x: int
    y: int
    slots: List[Optional[str]] = field(default_factory=list)
    max_slots: int = 4


@dataclass
class GameState:
    """Estado completo do jogo."""
    screws: List[Screw] = field(default_factory=list)
    boxes: List[Box] = field(default_factory=list)
    queue_colors: List[str] = field(default_factory=list)
    level: int = 0
    screen_w: int = 0
    screen_h: int = 0


class VisionEngine:
    """Motor de visao computacional para analise do jogo."""

    # Cores conhecidas dos parafusos em HSV
    COLOR_RANGES = {
        "rosa":     [np.array([140, 60, 120]), np.array([175, 255, 255])],
        "vermelho": [np.array([0, 80, 120]),   np.array([8, 255, 255])],
        "laranja":  [np.array([8, 80, 120]),    np.array([22, 255, 255])],
        "amarelo":  [np.array([22, 80, 120]),   np.array([35, 255, 255])],
        "verde":    [np.array([35, 60, 100]),   np.array([85, 255, 255])],
        "ciano":    [np.array([85, 60, 100]),   np.array([100, 255, 255])],
        "azul":     [np.array([100, 60, 100]),  np.array([130, 255, 255])],
        "roxo":     [np.array([130, 40, 100]),  np.array([145, 255, 255])],
        "magenta":  [np.array([145, 40, 100]),  np.array([165, 255, 255])],
        "marrom":   [np.array([8, 40, 50]),     np.array([22, 180, 140])],
    }

    # Cores BGR para visualizacao
    COLOR_BGR = {
        "rosa":     (180, 105, 255),
        "vermelho": (0, 0, 255),
        "laranja":  (0, 140, 255),
        "amarelo":  (0, 255, 255),
        "verde":    (0, 200, 0),
        "ciano":    (200, 200, 0),
        "azul":     (255, 100, 0),
        "roxo":     (200, 0, 200),
        "magenta":  (200, 0, 150),
        "marrom":   (40, 80, 120),
        "desconhecido": (128, 128, 128),
    }

    def __init__(self):
        self.prev_state = None
        self.frame_count = 0

    def analyze(self, img):
        """Analisa uma imagem do jogo e retorna o GameState."""
        if img is None:
            return None

        h, w = img.shape[:2]
        state = GameState(screen_w=w, screen_h=h)

        play_top = int(h * config.PLAY_REGION_TOP)
        play_bottom = int(h * config.PLAY_REGION_BOTTOM)
        play_region = img[play_top:play_bottom, :, :]

        screws = self._detect_screws(img, play_top, play_bottom)
        state.screws = screws

        box_top = int(h * config.BOX_REGION_TOP)
        box_bottom = int(h * config.BOX_REGION_BOTTOM)
        state.boxes = self._detect_boxes(img, box_top, box_bottom)

        queue_top = int(h * config.QUEUE_REGION_TOP)
        queue_bottom = int(h * config.QUEUE_REGION_BOTTOM)
        state.queue_colors = self._detect_queue(img, queue_top, queue_bottom)

        self._detect_blocking(state, img)

        self.prev_state = state
        self.frame_count += 1
        return state

    def _detect_screws(self, img, region_top, region_bottom):
        """Detecta parafusos na regiao de jogo."""
        h, w = img.shape[:2]
        region = img[region_top:region_bottom, :, :]

        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (9, 9), 2)

        min_r = max(8, int(w * 0.012))
        max_r = int(w * 0.04)
        min_dist = int(w * 0.025)

        circles = cv2.HoughCircles(
            blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=min_dist,
            param1=60,
            param2=25,
            minRadius=min_r,
            maxRadius=max_r,
        )

        screws = []
        if circles is None:
            return screws

        circles = np.uint16(np.around(circles[0]))
        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)

        for (cx, cy, r) in circles:
            abs_y = cy + region_top

            sample_r = max(3, r // 2)
            y1 = max(0, cy - sample_r)
            y2 = min(region.shape[0], cy + sample_r)
            x1 = max(0, cx - sample_r)
            x2 = min(region.shape[1], cx + sample_r)

            roi_hsv = hsv[y1:y2, x1:x2]
            if roi_hsv.size == 0:
                continue

            color_name, color_bgr = self._classify_color(roi_hsv)

            if color_name == "desconhecido":
                continue

            has_cross = self._has_cross_pattern(gray, cx, cy, r)
            if not has_cross:
                continue

            screw = Screw(
                x=int(cx),
                y=int(abs_y),
                radius=int(r),
                color=color_name,
                color_bgr=color_bgr,
                confidence=0.8 if has_cross else 0.5,
            )
            screws.append(screw)

        screws = self._remove_duplicates(screws)
        return screws

    def _has_cross_pattern(self, gray, cx, cy, r):
        """Verifica se ha padrao de cruz/estrela no centro do circulo."""
        h, w = gray.shape
        sample = max(2, int(r) // 3)
        cx, cy, r = int(cx), int(cy), int(r)

        center = gray[max(0, cy-1):min(h, cy+2), max(0, cx-1):min(w, cx+2)]
        if center.size == 0:
            return False
        center_val = float(np.mean(center))

        points = [
            (cx - sample, cy),
            (cx + sample, cy),
            (cx, cy - sample),
            (cx, cy + sample),
        ]

        ring_vals = []
        for px, py in points:
            if 0 <= py < h and 0 <= px < w:
                ring_vals.append(float(gray[py, px]))

        if len(ring_vals) < 3:
            return False

        ring_mean = np.mean(ring_vals)
        diff = abs(center_val - ring_mean)
        return diff > 15

    def _classify_color(self, roi_hsv):
        """Classifica a cor dominante em uma ROI HSV."""
        best_color = "desconhecido"
        best_count = 0

        for name, (lower, upper) in self.COLOR_RANGES.items():
            if name == "vermelho":
                mask1 = cv2.inRange(roi_hsv, lower, upper)
                mask2 = cv2.inRange(roi_hsv, np.array([175, 80, 120]), np.array([180, 255, 255]))
                mask = cv2.bitwise_or(mask1, mask2)
            else:
                mask = cv2.inRange(roi_hsv, lower, upper)
            count = cv2.countNonZero(mask)
            if count > best_count:
                best_count = count
                best_color = name

        total = roi_hsv.shape[0] * roi_hsv.shape[1]
        if best_count < total * 0.15:
            return "desconhecido", (128, 128, 128)

        bgr = self.COLOR_BGR.get(best_color, (128, 128, 128))
        return best_color, bgr

    def _remove_duplicates(self, screws, min_dist=20):
        """Remove parafusos duplicados (muito proximos)."""
        if not screws:
            return screws

        filtered = []
        for s in screws:
            is_dup = False
            for f in filtered:
                dist = np.sqrt((s.x - f.x)**2 + (s.y - f.y)**2)
                if dist < min_dist:
                    if s.confidence > f.confidence:
                        filtered.remove(f)
                        filtered.append(s)
                    is_dup = True
                    break
            if not is_dup:
                filtered.append(s)
        return filtered

    def _detect_boxes(self, img, region_top, region_bottom):
        """Detecta as caixas coletoras no topo da tela."""
        h, w = img.shape[:2]
        region = img[region_top:region_bottom, :, :]
        boxes = []

        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        box_contours = []
        for c in contours:
            area = cv2.contourArea(c)
            x, y, bw, bh = cv2.boundingRect(c)
            aspect = bw / max(bh, 1)
            if area > (w * 0.08) ** 2 and 0.7 < aspect < 1.5:
                box_contours.append((x, y, bw, bh))

        box_contours.sort(key=lambda b: b[0])

        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        for bx, by, bw, bh in box_contours[:config.MAX_BOXES]:
            box = Box(
                x=bx + bw // 2,
                y=region_top + by + bh // 2,
                max_slots=config.SLOTS_PER_BOX,
            )

            slot_w = bw // 2
            slot_h = bh // 2
            for row in range(2):
                for col in range(2):
                    sx = bx + col * slot_w + slot_w // 2
                    sy = by + row * slot_h + slot_h // 2
                    r = min(slot_w, slot_h) // 4
                    roi = hsv[max(0, sy-r):sy+r, max(0, sx-r):sx+r]
                    if roi.size > 0:
                        sat = np.mean(roi[:, :, 1])
                        if sat > 60:
                            color, _ = self._classify_color(roi)
                            box.slots.append(color)
                        else:
                            box.slots.append(None)
                    else:
                        box.slots.append(None)
            boxes.append(box)

        return boxes

    def _detect_queue(self, img, region_top, region_bottom):
        """Detecta a fila de parafusos esperando."""
        h, w = img.shape[:2]
        region = img[region_top:region_bottom, :, :]
        colors = []

        hsv = cv2.cvtColor(region, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)

        circles = cv2.HoughCircles(
            gray, cv2.HOUGH_GRADIENT,
            dp=1.2, minDist=int(w * 0.03),
            param1=50, param2=20,
            minRadius=int(w * 0.008),
            maxRadius=int(w * 0.025),
        )

        if circles is not None:
            circles = sorted(circles[0], key=lambda c: c[0])
            for cx, cy, r in circles:
                r = int(r)
                x1 = max(0, int(cx) - r)
                x2 = min(region.shape[1], int(cx) + r)
                y1 = max(0, int(cy) - r)
                y2 = min(region.shape[0], int(cy) + r)
                roi = hsv[y1:y2, x1:x2]
                if roi.size > 0:
                    color, _ = self._classify_color(roi)
                    if color != "desconhecido":
                        colors.append(color)

        return colors

    def _detect_blocking(self, state, img):
        """Detecta quais parafusos estao bloqueados por pecas sobrepostas."""
        if not state.screws:
            return

        h, w = img.shape[:2]
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

        for i, s1 in enumerate(state.screws):
            for j, s2 in enumerate(state.screws):
                if i == j:
                    continue
                dist = np.sqrt((s1.x - s2.x)**2 + (s1.y - s2.y)**2)
                if dist < s1.radius * 3:
                    r1 = self._get_surrounding_brightness(img, s1)
                    r2 = self._get_surrounding_brightness(img, s2)
                    if r1 < r2 - 20:
                        s1.blocked = True

    def _get_surrounding_brightness(self, img, screw):
        """Obtem o brilho medio ao redor de um parafuso."""
        h, w = img.shape[:2]
        r = screw.radius * 2
        y1 = max(0, screw.y - r)
        y2 = min(h, screw.y + r)
        x1 = max(0, screw.x - r)
        x2 = min(w, screw.x + r)
        roi = img[y1:y2, x1:x2]
        if roi.size == 0:
            return 128
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        return float(np.mean(gray))

    def draw_debug(self, img, state):
        """Desenha anotacoes de debug na imagem."""
        if img is None or state is None:
            return img

        debug = img.copy()
        h, w = debug.shape[:2]

        play_top = int(h * config.PLAY_REGION_TOP)
        play_bottom = int(h * config.PLAY_REGION_BOTTOM)
        cv2.line(debug, (0, play_top), (w, play_top), (0, 255, 255), 1)
        cv2.line(debug, (0, play_bottom), (w, play_bottom), (0, 255, 255), 1)

        for screw in state.screws:
            color = screw.color_bgr
            thickness = 2
            if screw.blocked:
                thickness = 1
                cv2.drawMarker(debug, (screw.x, screw.y), (0, 0, 255),
                              cv2.MARKER_TILTED_CROSS, screw.radius, 2)

            cv2.circle(debug, (screw.x, screw.y), screw.radius, color, thickness)
            label = screw.color
            if screw.blocked:
                label += " [B]"
            cv2.putText(debug, label, (screw.x - 20, screw.y - screw.radius - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.35, color, 1)

        for box in state.boxes:
            cv2.rectangle(debug,
                         (box.x - 40, box.y - 30),
                         (box.x + 40, box.y + 30),
                         (255, 255, 255), 1)
            slot_text = "/".join([s if s else "_" for s in box.slots])
            cv2.putText(debug, slot_text, (box.x - 35, box.y + 45),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.3, (255, 255, 255), 1)

        info = f"Parafusos: {len(state.screws)} | Livres: {sum(1 for s in state.screws if not s.blocked)}"
        cv2.putText(debug, info, (10, h - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

        return debug
