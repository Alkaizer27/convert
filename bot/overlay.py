"""Overlay visual - mostra o estado do jogo e as decisoes do bot."""

import cv2
import numpy as np
from vision import GameState, Screw


class Overlay:
    """Desenha overlay visual sobre a imagem do jogo."""

    WINDOW_NAME = "Screw Bot - Overlay"

    def __init__(self, scale=1.0):
        self.scale = scale
        self.running = True

    def show(self, img, state, suggested_move=None):
        """Mostra a imagem com overlay do estado do jogo."""
        if img is None:
            return

        display = img.copy()
        h, w = display.shape[:2]

        self._draw_screws(display, state)
        self._draw_boxes_info(display, state)
        self._draw_queue_info(display, state)

        if suggested_move:
            self._draw_suggested_move(display, suggested_move)

        self._draw_stats_panel(display, state, suggested_move)

        if self.scale != 1.0:
            new_w = int(w * self.scale)
            new_h = int(h * self.scale)
            display = cv2.resize(display, (new_w, new_h))

        cv2.imshow(self.WINDOW_NAME, display)
        key = cv2.waitKey(1) & 0xFF

        if key == ord('q'):
            self.running = False
        elif key == ord('p'):
            cv2.waitKey(0)

        return key

    def _draw_screws(self, img, state):
        """Desenha circulos e labels nos parafusos."""
        if state is None:
            return

        for screw in state.screws:
            color = screw.color_bgr

            if screw.blocked:
                cv2.circle(img, (screw.x, screw.y), screw.radius + 3,
                          (0, 0, 180), 1, cv2.LINE_AA)
                cv2.circle(img, (screw.x, screw.y), screw.radius,
                          (100, 100, 100), 2, cv2.LINE_AA)
                cv2.line(img, (screw.x - screw.radius, screw.y - screw.radius),
                        (screw.x + screw.radius, screw.y + screw.radius),
                        (0, 0, 200), 1, cv2.LINE_AA)
            else:
                cv2.circle(img, (screw.x, screw.y), screw.radius + 3,
                          color, 2, cv2.LINE_AA)
                cv2.circle(img, (screw.x, screw.y), screw.radius,
                          (255, 255, 255), 1, cv2.LINE_AA)

            label = screw.color[:4]
            font_scale = 0.4
            thickness = 1
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX,
                                          font_scale, thickness)
            tx = screw.x - tw // 2
            ty = screw.y - screw.radius - 8

            cv2.rectangle(img, (tx - 2, ty - th - 2), (tx + tw + 2, ty + 2),
                         (0, 0, 0), -1)
            cv2.putText(img, label, (tx, ty),
                       cv2.FONT_HERSHEY_SIMPLEX, font_scale, color, thickness,
                       cv2.LINE_AA)

    def _draw_suggested_move(self, img, move):
        """Destaca o parafuso sugerido com animacao."""
        pulse_r = move.radius + 15
        cv2.circle(img, (move.x, move.y), pulse_r, (0, 255, 0), 3, cv2.LINE_AA)

        pts = np.array([
            [move.x, move.y - pulse_r - 20],
            [move.x - 10, move.y - pulse_r - 5],
            [move.x + 10, move.y - pulse_r - 5],
        ], np.int32)
        cv2.fillPoly(img, [pts], (0, 255, 0))

        cv2.putText(img, "JOGAR", (move.x - 25, move.y - pulse_r - 25),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)

    def _draw_boxes_info(self, img, state):
        """Desenha info das caixas."""
        if not state or not state.boxes:
            return
        h, w = img.shape[:2]
        y = 20
        cv2.putText(img, "Caixas:", (10, y),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    def _draw_queue_info(self, img, state):
        """Desenha info da fila."""
        if not state or not state.queue_colors:
            return

    def _draw_stats_panel(self, img, state, move):
        """Desenha painel de estatisticas."""
        if state is None:
            return

        h, w = img.shape[:2]
        panel_h = 120
        panel_w = 250
        px = w - panel_w - 10
        py = h - panel_h - 10

        overlay_panel = img.copy()
        cv2.rectangle(overlay_panel, (px, py), (px + panel_w, py + panel_h),
                     (0, 0, 0), -1)
        cv2.addWeighted(overlay_panel, 0.7, img, 0.3, 0, img)

        cv2.rectangle(img, (px, py), (px + panel_w, py + panel_h),
                     (0, 255, 0), 1)

        y = py + 20
        total = len(state.screws)
        free = sum(1 for s in state.screws if not s.blocked)
        blocked = total - free

        lines = [
            f"Parafusos: {total}",
            f"Livres: {free} | Bloq: {blocked}",
        ]

        if move:
            lines.append(f"Proximo: {move.color}")
            lines.append(f"Pos: ({move.x}, {move.y})")

        lines.append("[Q]Sair [P]Pausar")

        for line in lines:
            cv2.putText(img, line, (px + 10, y),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1, cv2.LINE_AA)
            y += 20

    def close(self):
        """Fecha a janela."""
        cv2.destroyAllWindows()
