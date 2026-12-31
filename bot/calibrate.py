#!/usr/bin/env python3
"""
Ferramenta de calibracao de cores.

Uso:
    python calibrate.py imagem.jpg

Clique nos parafusos para ver os valores HSV e ajustar a deteccao.
"""

import sys
import cv2
import numpy as np
from vision import VisionEngine


def nothing(x):
    pass


def on_mouse(event, x, y, flags, param):
    """Callback do mouse - mostra HSV ao clicar."""
    if event == cv2.EVENT_LBUTTONDOWN:
        img_hsv, img_bgr = param
        h, w = img_hsv.shape[:2]
        if 0 <= x < w and 0 <= y < h:
            hsv_val = img_hsv[y, x]
            bgr_val = img_bgr[y, x]
            print(f"\nPosicao: ({x}, {y})")
            print(f"  HSV: H={hsv_val[0]}, S={hsv_val[1]}, V={hsv_val[2]}")
            print(f"  BGR: B={bgr_val[0]}, G={bgr_val[1]}, R={bgr_val[2]}")

            r = 10
            roi = img_hsv[max(0,y-r):y+r, max(0,x-r):x+r]
            if roi.size > 0:
                h_mean = np.mean(roi[:,:,0])
                s_mean = np.mean(roi[:,:,1])
                v_mean = np.mean(roi[:,:,2])
                print(f"  Media (10px): H={h_mean:.0f}, S={s_mean:.0f}, V={v_mean:.0f}")


def main():
    if len(sys.argv) < 2:
        print("Uso: python calibrate.py <imagem.jpg>")
        print("Clique nos parafusos para ver valores HSV")
        sys.exit(1)

    img = cv2.imread(sys.argv[1])
    if img is None:
        print(f"Erro ao carregar: {sys.argv[1]}")
        sys.exit(1)

    scale = min(800 / img.shape[1], 600 / img.shape[0], 1.0)
    if scale < 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale)

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    vision = VisionEngine()

    import config
    state = vision.analyze(img)
    if state:
        debug = vision.draw_debug(img, state)
        print(f"\nDetectados {len(state.screws)} parafusos:")
        for s in state.screws:
            status = "BLOQUEADO" if s.blocked else "livre"
            print(f"  {s.color} em ({s.x},{s.y}) - {status}")
    else:
        debug = img.copy()

    cv2.namedWindow("Calibracao")
    cv2.setMouseCallback("Calibracao", on_mouse, (hsv, img))

    cv2.namedWindow("Filtro HSV")
    cv2.createTrackbar("H min", "Filtro HSV", 0, 180, nothing)
    cv2.createTrackbar("H max", "Filtro HSV", 180, 180, nothing)
    cv2.createTrackbar("S min", "Filtro HSV", 50, 255, nothing)
    cv2.createTrackbar("S max", "Filtro HSV", 255, 255, nothing)
    cv2.createTrackbar("V min", "Filtro HSV", 50, 255, nothing)
    cv2.createTrackbar("V max", "Filtro HSV", 255, 255, nothing)

    print("\nControles:")
    print("  Clique na imagem para ver valores HSV")
    print("  Use os sliders para filtrar uma cor")
    print("  Q = sair")

    while True:
        h_min = cv2.getTrackbarPos("H min", "Filtro HSV")
        h_max = cv2.getTrackbarPos("H max", "Filtro HSV")
        s_min = cv2.getTrackbarPos("S min", "Filtro HSV")
        s_max = cv2.getTrackbarPos("S max", "Filtro HSV")
        v_min = cv2.getTrackbarPos("V min", "Filtro HSV")
        v_max = cv2.getTrackbarPos("V max", "Filtro HSV")

        lower = np.array([h_min, s_min, v_min])
        upper = np.array([h_max, s_max, v_max])
        mask = cv2.inRange(hsv, lower, upper)

        result = cv2.bitwise_and(img, img, mask=mask)

        cv2.imshow("Calibracao", debug)
        cv2.imshow("Filtro HSV", result)

        key = cv2.waitKey(30) & 0xFF
        if key == ord('q'):
            break

    cv2.destroyAllWindows()
    print("\nFiltro final:")
    print(f'  "cor": {{"lower": ({h_min}, {s_min}, {v_min}), "upper": ({h_max}, {s_max}, {v_max})}}')


if __name__ == "__main__":
    main()
