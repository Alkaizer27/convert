"""Estrategia e IA para decidir qual parafuso desparafusar."""

from typing import List, Optional, Tuple
from collections import Counter
from vision import GameState, Screw, Box


class ScrewSolver:
    """Decide qual parafuso remover baseado no estado do jogo."""

    def __init__(self):
        self.history = []
        self.failed_moves = set()

    def choose_move(self, state: GameState) -> Optional[Screw]:
        """Escolhe o melhor parafuso para desparafusar."""
        available = [s for s in state.screws if not s.blocked]
        if not available:
            print("  Nenhum parafuso disponivel!")
            return None

        scored = []
        for screw in available:
            score = self._score_screw(screw, state)
            scored.append((score, screw))

        scored.sort(key=lambda x: x[0], reverse=True)

        if scored:
            best_score, best_screw = scored[0]
            print(f"  Melhor: {best_screw.color} em ({best_screw.x},{best_screw.y}) "
                  f"score={best_score:.1f}")
            self.history.append(best_screw)
            return best_screw

        return None

    def _score_screw(self, screw: Screw, state: GameState) -> float:
        """Pontua um parafuso. Maior = melhor escolha."""
        score = 0.0

        box_counts = self._count_box_colors(state)
        queue_colors = Counter(state.queue_colors)

        # 1. Prioridade maxima: completar uma caixa (3 da mesma cor ja na caixa)
        if screw.color in box_counts and box_counts[screw.color] >= 3:
            score += 100

        # 2. Alta prioridade: cor ja presente em alguma caixa
        elif screw.color in box_counts and box_counts[screw.color] >= 2:
            score += 60

        elif screw.color in box_counts and box_counts[screw.color] >= 1:
            score += 30

        # 3. Cor presente na fila (vai entrar logo)
        if screw.color in queue_colors:
            score += 15 * queue_colors[screw.color]

        # 4. Cor mais frequente entre os parafusos disponiveis
        available = [s for s in state.screws if not s.blocked]
        color_freq = Counter(s.color for s in available)
        if screw.color in color_freq:
            score += color_freq[screw.color] * 5

        # 5. Penalizar se vai encher a caixa com cores misturadas
        empty_slots = self._count_empty_slots(state)
        if screw.color not in box_counts and empty_slots <= 2:
            score -= 40

        # 6. Bonus se remove bloqueio de outros parafusos
        would_unblock = self._count_unblocked(screw, state)
        score += would_unblock * 20

        # 7. Bonus por confianca da deteccao
        score += screw.confidence * 5

        # 8. Penalizar movimentos repetidos
        key = (screw.x, screw.y, screw.color)
        if key in self.failed_moves:
            score -= 50

        return score

    def _count_box_colors(self, state: GameState) -> Counter:
        """Conta as cores nas caixas."""
        colors = Counter()
        for box in state.boxes:
            for slot in box.slots:
                if slot and slot != "desconhecido":
                    colors[slot] += 1
        return colors

    def _count_empty_slots(self, state: GameState) -> int:
        """Conta slots vazios nas caixas."""
        total = 0
        for box in state.boxes:
            total += sum(1 for s in box.slots if s is None)
        if not state.boxes:
            total = 8
        return total

    def _count_unblocked(self, screw: Screw, state: GameState) -> int:
        """Estima quantos parafusos seriam desbloqueados ao remover este."""
        count = 0
        for s in state.screws:
            if s.blocked and s != screw:
                dist = ((s.x - screw.x)**2 + (s.y - screw.y)**2) ** 0.5
                if dist < screw.radius * 5:
                    count += 1
        return count

    def mark_failed(self, screw: Screw):
        """Marca um movimento como falho (nada mudou)."""
        self.failed_moves.add((screw.x, screw.y, screw.color))

    def reset(self):
        """Reseta o historico (novo nivel)."""
        self.history.clear()
        self.failed_moves.clear()


class AdvancedSolver(ScrewSolver):
    """Solver avancado com lookahead simples."""

    def choose_move(self, state: GameState) -> Optional[Screw]:
        """Tenta lookahead de 2 jogadas para escolher melhor."""
        available = [s for s in state.screws if not s.blocked]
        if not available:
            return None

        if len(available) <= 3:
            return super().choose_move(state)

        best_score = float("-inf")
        best_screw = None

        for screw in available:
            immediate = self._score_screw(screw, state)

            remaining = [s for s in available if s != screw]
            if remaining:
                future_scores = [self._score_screw(s, state) for s in remaining]
                future_best = max(future_scores)
                total = immediate + future_best * 0.5
            else:
                total = immediate

            if total > best_score:
                best_score = total
                best_screw = screw

        if best_screw:
            print(f"  [Avancado] Melhor: {best_screw.color} em "
                  f"({best_screw.x},{best_screw.y}) score={best_score:.1f}")
            self.history.append(best_screw)

        return best_screw
