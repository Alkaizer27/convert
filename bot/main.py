#!/usr/bin/env python3
"""
Bot para jogo de parafusos (Screw Puzzle).

Uso:
    python main.py                      # Modo ADB (celular conectado via USB)
    python main.py --image foto.jpg     # Modo teste com imagem
    python main.py --debug              # Modo debug (salva imagens anotadas)
    python main.py --auto               # Joga automaticamente
    python main.py --step               # Passo a passo (espera Enter)
"""

import sys
import os
import time
import argparse
import cv2
import numpy as np

import config
from capture import ADBCapture, FileCapture
from vision import VisionEngine
from solver import ScrewSolver, AdvancedSolver
from ad_handler import AdHandler


def parse_args():
    parser = argparse.ArgumentParser(description="Bot para jogo de parafusos")
    parser.add_argument("--image", "-i", help="Caminho de uma imagem para analise")
    parser.add_argument("--device", "-d", help="Serial do dispositivo ADB")
    parser.add_argument("--debug", action="store_true", help="Salvar imagens de debug")
    parser.add_argument("--auto", action="store_true", help="Modo automatico")
    parser.add_argument("--step", action="store_true", help="Modo passo a passo")
    parser.add_argument("--overlay", action="store_true",
                       help="Mostrar overlay visual (requer display)")
    parser.add_argument("--delay", type=float, default=config.ACTION_DELAY,
                       help="Delay entre acoes (segundos)")
    parser.add_argument("--advanced", action="store_true",
                       help="Usar solver avancado com lookahead")
    parser.add_argument("--depth", type=int, default=config.SOLVER_DEPTH,
                       help="Jogadas a frente para pensar (3-5, padrao: 3)")
    return parser.parse_args()


def save_debug_image(img, name, frame_num):
    """Salva imagem de debug."""
    os.makedirs(config.DEBUG_DIR, exist_ok=True)
    path = os.path.join(config.DEBUG_DIR, f"{frame_num:04d}_{name}.jpg")
    cv2.imwrite(path, img)
    return path


def print_state(state):
    """Imprime o estado do jogo no terminal."""
    if state is None:
        print("Estado: nao detectado")
        return

    print(f"\n{'='*50}")
    print(f"Parafusos detectados: {len(state.screws)}")

    from collections import Counter
    colors = Counter(s.color for s in state.screws)
    for color, count in colors.most_common():
        blocked = sum(1 for s in state.screws if s.color == color and s.blocked)
        free = count - blocked
        print(f"  {color}: {count} total ({free} livres, {blocked} bloqueados)")

    if state.boxes:
        print(f"\nCaixas: {len(state.boxes)}")
        for i, box in enumerate(state.boxes):
            slots_str = ", ".join(s if s else "vazio" for s in box.slots)
            print(f"  Caixa {i+1}: [{slots_str}]")

    if state.queue_colors:
        print(f"\nFila: {', '.join(state.queue_colors)}")

    free = [s for s in state.screws if not s.blocked]
    print(f"\nParafusos livres para jogar: {len(free)}")
    print(f"{'='*50}")


def run_analysis(capture, vision, solver, args, frame_num=0):
    """Executa uma rodada de analise e retorna o movimento sugerido."""
    img = capture.screenshot()
    if img is None:
        print("Falha ao capturar tela")
        return None, None

    state = vision.analyze(img)
    if state is None:
        print("Falha na analise")
        return None, None

    print_state(state)

    if args.debug or args.image:
        debug_img = vision.draw_debug(img, state)
        path = save_debug_image(debug_img, "analise", frame_num)
        print(f"Debug salvo: {path}")

    move = solver.choose_move(state)
    if move:
        print(f"\n>>> JOGADA: Desparafusar {move.color} em ({move.x}, {move.y})")
    else:
        print("\n>>> Sem jogada disponivel")

    return state, move


def main():
    args = parse_args()

    print("=" * 60)
    print("  BOT DE PARAFUSOS - Screw Puzzle Solver")
    print("=" * 60)

    # Inicializar captura
    if args.image:
        print(f"\nModo: Analise de imagem ({args.image})")
        try:
            capture = FileCapture(args.image)
        except ValueError as e:
            print(f"Erro: {e}")
            sys.exit(1)
    else:
        print("\nModo: ADB (dispositivo Android)")
        capture = ADBCapture(device_serial=args.device)
        if not capture.check_connection():
            print("\nDicas:")
            print("  1. Conecte o celular via USB")
            print("  2. Ative a Depuracao USB nas opcoes de desenvolvedor")
            print("  3. Instale o ADB: https://developer.android.com/tools/releases/platform-tools")
            print("  4. Execute: adb devices")
            sys.exit(1)

        size = capture.get_screen_size()
        if size:
            print(f"Tela: {size[0]}x{size[1]}")

    vision = VisionEngine()
    if args.advanced:
        solver = AdvancedSolver(depth=args.depth)
        print(f"IA avancada: pensando {args.depth} jogadas a frente")
    else:
        solver = ScrewSolver()
    ad_handler = AdHandler(capture) if not args.image else None

    gui = None
    if args.overlay:
        from overlay import Overlay
        gui = Overlay(scale=0.6)

    if args.image:
        state, move = run_analysis(capture, vision, solver, args)
        if move:
            debug_img = capture.screenshot()
            debug_img = vision.draw_debug(debug_img, state)
            cv2.circle(debug_img, (move.x, move.y), move.radius + 10, (0, 255, 0), 3)
            cv2.putText(debug_img, "JOGAR AQUI", (move.x - 40, move.y - move.radius - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            save_debug_image(debug_img, "jogada", 0)
        return

    # Loop principal
    frame_num = 0
    consecutive_no_moves = 0

    print("\nIniciando bot...")
    print("Anti-propaganda ATIVADO: detecta ads, espera e fecha automaticamente")
    if args.step:
        print("Modo passo a passo: pressione Enter para cada jogada")
    elif args.auto:
        print(f"Modo automatico: delay de {args.delay}s entre jogadas")
    else:
        print("Modo visualizacao: apenas analisa sem jogar")
        print("Use --auto para jogar automaticamente")

    try:
        while True:
            print(f"\n--- Frame {frame_num} ---")

            # 1. Capturar tela
            img = capture.screenshot()
            if img is None:
                print("Falha ao capturar tela")
                time.sleep(1)
                frame_num += 1
                continue

            # 2. Verificar se e propaganda ANTES de analisar o jogo
            if ad_handler:
                ad_state = ad_handler.detect_ad(img)
                if ad_state.is_ad:
                    print(f"[AD] Propaganda detectada! (tipo: {ad_state.ad_type})")
                    if args.auto or args.step:
                        ad_handler.handle_ad(verbose=True)
                    else:
                        print("[AD] Modo visualizacao: aguardando propaganda manualmente...")
                        while True:
                            time.sleep(2)
                            img2 = capture.screenshot()
                            if img2 is not None and ad_handler._is_game_screen(img2):
                                print("[AD] Jogo voltou!")
                                break
                    time.sleep(1)
                    frame_num += 1
                    continue

                # Verificar prompt de "assistir ad para recompensa"
                if args.auto:
                    reward_btn = ad_handler.is_reward_ad_prompt(img)
                    if reward_btn:
                        rx, ry = reward_btn
                        print(f"[AD] Prompt de recompensa detectado. "
                              f"Recusando em ({rx}, {ry})...")
                        capture.tap(rx, ry)
                        time.sleep(1)
                        frame_num += 1
                        continue

            # 3. Analisar o jogo normalmente
            state = vision.analyze(img)
            if state is None:
                print("Falha na analise")
                time.sleep(1)
                frame_num += 1
                continue

            print_state(state)

            if args.debug:
                debug_img = vision.draw_debug(img, state)
                path = save_debug_image(debug_img, "analise", frame_num)
                print(f"Debug salvo: {path}")

            move = solver.choose_move(state)
            if move:
                print(f"\n>>> JOGADA: Desparafusar {move.color} em ({move.x}, {move.y})")
            else:
                print("\n>>> Sem jogada disponivel")

            # 4. Overlay visual
            if gui:
                debug_img = vision.draw_debug(img, state)
                gui.show(debug_img, state, move)
                if not gui.running:
                    break

            # 5. Sem jogada? Pode ser tela de menu, nivel completo, ou ad nao detectado
            if move is None:
                consecutive_no_moves += 1
                if consecutive_no_moves >= 3 and ad_handler and (args.auto or args.step):
                    print("[AD] Sem jogadas - pode ser propaganda nao detectada. "
                          "Tentando fechar...")
                    ad_handler._try_force_close()
                    time.sleep(1)
                if consecutive_no_moves >= 5:
                    print("\nSem jogadas por 5 frames. "
                          "Possivel tela de menu ou nivel completo.")
                    consecutive_no_moves = 0
                time.sleep(1)
                frame_num += 1
                continue

            consecutive_no_moves = 0

            # 6. Executar jogada
            if args.auto or args.step:
                if args.step:
                    input(f"\nPressione Enter para tocar "
                          f"{move.color} em ({move.x},{move.y})...")

                print(f"Tocando em ({move.x}, {move.y})...")
                capture.tap(move.x, move.y)

                time.sleep(config.ANIMATION_WAIT)

                # 7. Verificar se apos o toque apareceu propaganda
                new_img = capture.screenshot()
                if new_img is not None:
                    if ad_handler:
                        post_ad = ad_handler.detect_ad(new_img)
                        if post_ad.is_ad:
                            print("[AD] Propaganda apareceu apos jogada!")
                            if args.auto:
                                ad_handler.handle_ad(verbose=True)
                            time.sleep(1)
                            frame_num += 1
                            continue

                    new_state = vision.analyze(new_img)
                    if new_state and len(new_state.screws) == len(state.screws):
                        print("  Movimento pode nao ter funcionado "
                              "(mesmo numero de parafusos)")
                        solver.mark_failed(move)

                time.sleep(args.delay)
            else:
                time.sleep(2)

            frame_num += 1

    except KeyboardInterrupt:
        print("\n\nBot encerrado pelo usuario.")
        if ad_handler:
            print(f"Propagandas encontradas nesta sessao: {ad_handler.ad_count}")
    finally:
        if gui:
            gui.close()


if __name__ == "__main__":
    main()
