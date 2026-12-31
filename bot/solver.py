"""Estrategia e IA para decidir qual parafuso desparafusar.

A IA pensa em camadas: identifica quais pecas estao por cima,
calcula cadeias de desbloqueio (tirar 4 parafusos de uma peca
pra liberar as de baixo), e busca ate 5 jogadas a frente.
"""

from typing import List, Optional, Tuple, Dict, Set
from collections import Counter
from vision import GameState, Screw, Box


# ---------------------------------------------------------------------------
# Estado simulado leve para busca em arvore
# ---------------------------------------------------------------------------

class SimScrew:
    """Parafuso simplificado para simulacao."""
    __slots__ = ("sid", "color", "x", "y", "radius", "blocked",
                 "shape_id", "confidence")

    def __init__(self, sid, color, x, y, radius, blocked, shape_id, confidence):
        self.sid = sid
        self.color = color
        self.x = x
        self.y = y
        self.radius = radius
        self.blocked = blocked
        self.shape_id = shape_id
        self.confidence = confidence


class SimState:
    """Estado simulado do jogo para lookahead rapido."""

    def __init__(self, screws, box_slots, queue_colors, shapes_graph):
        self.screws: List[SimScrew] = screws
        self.box_slots: List[Optional[str]] = box_slots
        self.queue_colors: List[str] = queue_colors
        # shapes_graph: shape_id -> set of shape_ids that it blocks (embaixo)
        self.shapes_graph: Dict[int, Set[int]] = shapes_graph
        self.completions = 0

    @classmethod
    def from_game_state(cls, state: GameState):
        screws = []
        for i, s in enumerate(state.screws):
            screws.append(SimScrew(
                sid=i, color=s.color, x=s.x, y=s.y,
                radius=s.radius, blocked=s.blocked,
                shape_id=s.shape_id, confidence=s.confidence,
            ))

        box_slots = []
        for box in state.boxes:
            for slot in box.slots:
                box_slots.append(slot)
        if not state.boxes:
            box_slots = [None] * 8

        # Grafo de bloqueio entre shapes sera construido pela ShapeAnalyzer
        return cls(screws, box_slots, list(state.queue_colors), {})

    def copy(self):
        new_screws = [SimScrew(s.sid, s.color, s.x, s.y, s.radius,
                               s.blocked, s.shape_id, s.confidence)
                      for s in self.screws]
        return SimState(
            new_screws,
            list(self.box_slots),
            list(self.queue_colors),
            {k: set(v) for k, v in self.shapes_graph.items()},
        )

    def available(self):
        return [s for s in self.screws if not s.blocked]

    def empty_slots(self):
        return sum(1 for s in self.box_slots if s is None)

    def box_color_counts(self):
        c = Counter()
        for s in self.box_slots:
            if s and s != "desconhecido":
                c[s] += 1
        return c

    def remove_screw(self, screw: SimScrew):
        """Simula remocao de um parafuso e retorna novo estado."""
        ns = self.copy()

        # Tirar o parafuso
        ns.screws = [s for s in ns.screws if s.sid != screw.sid]

        # Colocar cor no slot
        placed = False
        for i, slot in enumerate(ns.box_slots):
            if slot is None:
                ns.box_slots[i] = screw.color
                placed = True
                break

        # Completou 4 da mesma cor?
        if placed:
            counts = Counter(s for s in ns.box_slots if s and s != "desconhecido")
            for color, cnt in counts.items():
                if cnt >= 4:
                    removed = 0
                    for i in range(len(ns.box_slots)):
                        if ns.box_slots[i] == color and removed < 4:
                            ns.box_slots[i] = None
                            removed += 1
                    ns.completions = self.completions + 1

        # Verificar se alguma shape ficou completamente sem parafusos
        # Se sim, desbloqueia as shapes que estavam embaixo
        if screw.shape_id >= 0:
            shape_still_has = any(s.shape_id == screw.shape_id for s in ns.screws)
            if not shape_still_has:
                # Shape removida! Desbloquear shapes abaixo
                blocked_shapes = ns.shapes_graph.get(screw.shape_id, set())
                for below_shape in blocked_shapes:
                    # Verificar se alguma OUTRA shape ainda bloqueia essa
                    still_blocked = False
                    for other_shape, its_blocks in ns.shapes_graph.items():
                        if other_shape != screw.shape_id and below_shape in its_blocks:
                            if any(s.shape_id == other_shape for s in ns.screws):
                                still_blocked = True
                                break
                    if not still_blocked:
                        for s in ns.screws:
                            if s.shape_id == below_shape:
                                s.blocked = False
                # Remover shape do grafo
                if screw.shape_id in ns.shapes_graph:
                    del ns.shapes_graph[screw.shape_id]
        else:
            # Sem shape_id: heuristica por proximidade
            for s in ns.screws:
                if s.blocked:
                    dist = ((s.x - screw.x)**2 + (s.y - screw.y)**2) ** 0.5
                    if dist < screw.radius * 4:
                        # Verificar se ainda tem outro parafuso proximo bloqueando
                        still_near = False
                        for s2 in ns.screws:
                            if s2.sid != s.sid and not s2.blocked:
                                d2 = ((s.x - s2.x)**2 + (s.y - s2.y)**2) ** 0.5
                                if d2 < s.radius * 2:
                                    still_near = True
                                    break
                        if not still_near:
                            s.blocked = False

        return ns


# ---------------------------------------------------------------------------
# Analisador de pecas/shapes
# ---------------------------------------------------------------------------

class ShapeAnalyzer:
    """Agrupa parafusos em pecas e detecta camadas de bloqueio."""

    def analyze(self, state: GameState) -> Dict:
        """Analisa pecas e camadas. Retorna info para o solver."""
        shapes = self._group_into_shapes(state)
        layers = self._detect_layers(shapes, state)
        graph = self._build_blocking_graph(shapes, layers)

        # Atribuir shape_id nos parafusos
        for shape_id, screw_indices in shapes.items():
            for idx in screw_indices:
                if idx < len(state.screws):
                    state.screws[idx].shape_id = shape_id

        return {
            "shapes": shapes,
            "layers": layers,
            "graph": graph,
            "shape_colors": self._shape_colors(shapes, state),
        }

    def _group_into_shapes(self, state: GameState) -> Dict[int, List[int]]:
        """Agrupa parafusos proximos na mesma peca."""
        screws = state.screws
        if not screws:
            return {}

        visited = [False] * len(screws)
        shapes = {}
        shape_id = 0

        for i in range(len(screws)):
            if visited[i]:
                continue

            # BFS para achar parafusos da mesma peca
            group = [i]
            visited[i] = True
            queue = [i]

            while queue:
                curr = queue.pop(0)
                for j in range(len(screws)):
                    if visited[j]:
                        continue
                    dist = ((screws[curr].x - screws[j].x)**2 +
                            (screws[curr].y - screws[j].y)**2) ** 0.5
                    # Parafusos na mesma peca estao relativamente proximos
                    threshold = max(screws[curr].radius, screws[j].radius) * 6
                    if dist < threshold:
                        # Verificar se bloqueio e compativel
                        # (mesma peca = mesmo estado de bloqueio)
                        if screws[curr].blocked == screws[j].blocked:
                            visited[j] = True
                            group.append(j)
                            queue.append(j)

            shapes[shape_id] = group
            shape_id += 1

        return shapes

    def _detect_layers(self, shapes, state) -> Dict[int, int]:
        """Detecta em qual camada cada shape esta. 0 = topo."""
        layers = {}
        for shape_id, indices in shapes.items():
            if any(state.screws[i].blocked for i in indices):
                layers[shape_id] = 1  # coberta
            else:
                layers[shape_id] = 0  # topo
        return layers

    def _build_blocking_graph(self, shapes, layers) -> Dict[int, Set[int]]:
        """Constroi grafo: shape X bloqueia shape Y."""
        graph = {}
        for sid in shapes:
            graph[sid] = set()

        # Shapes no topo bloqueiam shapes embaixo que estao proximas
        from vision import GameState
        for top_id, top_indices in shapes.items():
            if layers.get(top_id, 0) != 0:
                continue
            for bottom_id, bottom_indices in shapes.items():
                if layers.get(bottom_id, 0) == 0:
                    continue
                if top_id == bottom_id:
                    continue
                # Verificar sobreposicao espacial
                if self._shapes_overlap(top_indices, bottom_indices,
                                        [s for s in []]):
                    graph[top_id].add(bottom_id)

        return graph

    def _shapes_overlap(self, indices_a, indices_b, screws):
        """Verifica se duas shapes se sobrepoem espacialmente."""
        # Sem acesso aos screws aqui, usa heuristica simples
        return len(indices_b) > 0

    def _shape_colors(self, shapes, state) -> Dict[int, Counter]:
        """Conta cores de cada shape."""
        result = {}
        for shape_id, indices in shapes.items():
            colors = Counter()
            for i in indices:
                if i < len(state.screws):
                    colors[state.screws[i].color] += 1
            result[shape_id] = colors
        return result


# ---------------------------------------------------------------------------
# Solver basico (sem lookahead)
# ---------------------------------------------------------------------------

class ScrewSolver:
    """Decide qual parafuso remover baseado no estado do jogo."""

    def __init__(self):
        self.history = []
        self.failed_moves = set()
        self.shape_analyzer = ShapeAnalyzer()

    def choose_move(self, state: GameState) -> Optional[Screw]:
        available = [s for s in state.screws if not s.blocked]
        if not available:
            print("  Nenhum parafuso disponivel!")
            return None

        self.shape_analyzer.analyze(state)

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
        score = 0.0
        box_counts = self._count_box_colors(state)
        queue_colors = Counter(state.queue_colors)

        if screw.color in box_counts and box_counts[screw.color] >= 3:
            score += 100
        elif screw.color in box_counts and box_counts[screw.color] >= 2:
            score += 60
        elif screw.color in box_counts and box_counts[screw.color] >= 1:
            score += 30

        if screw.color in queue_colors:
            score += 15 * queue_colors[screw.color]

        available = [s for s in state.screws if not s.blocked]
        color_freq = Counter(s.color for s in available)
        if screw.color in color_freq:
            score += color_freq[screw.color] * 5

        empty_slots = self._count_empty_slots(state)
        if screw.color not in box_counts and empty_slots <= 2:
            score -= 40

        would_unblock = self._count_unblocked(screw, state)
        score += would_unblock * 20

        score += screw.confidence * 5

        key = (screw.x, screw.y, screw.color)
        if key in self.failed_moves:
            score -= 50

        return score

    def _count_box_colors(self, state):
        colors = Counter()
        for box in state.boxes:
            for slot in box.slots:
                if slot and slot != "desconhecido":
                    colors[slot] += 1
        return colors

    def _count_empty_slots(self, state):
        total = 0
        for box in state.boxes:
            total += sum(1 for s in box.slots if s is None)
        if not state.boxes:
            total = 8
        return total

    def _count_unblocked(self, screw, state):
        count = 0
        for s in state.screws:
            if s.blocked and s != screw:
                dist = ((s.x - screw.x)**2 + (s.y - screw.y)**2) ** 0.5
                if dist < screw.radius * 5:
                    count += 1
        return count

    def mark_failed(self, screw):
        self.failed_moves.add((screw.x, screw.y, screw.color))

    def reset(self):
        self.history.clear()
        self.failed_moves.clear()


# ---------------------------------------------------------------------------
# Solver avancado: pensa 3-5 jogadas a frente
# ---------------------------------------------------------------------------

class AdvancedSolver(ScrewSolver):
    """Solver que pensa N jogadas a frente.

    Estrategia principal:
    - Simula remocao de parafusos em arvore de busca
    - Detecta cadeias de desbloqueio: "tirar 4 parafusos da peca X
      pra liberar a peca Y que tem 3 azuis"
    - Prioriza caminhos que completam caixas (4 da mesma cor)
    - Penaliza caminhos que lotam caixas com cores misturadas
    """

    def __init__(self, depth=3, max_branch=6):
        super().__init__()
        self.depth = depth
        self.max_branch = max_branch
        self.nodes_evaluated = 0

    def choose_move(self, state: GameState) -> Optional[Screw]:
        available = [s for s in state.screws if not s.blocked]
        if not available:
            print("  Nenhum parafuso disponivel!")
            return None

        # Analisar pecas e camadas
        shape_info = self.shape_analyzer.analyze(state)

        # Criar estado simulado
        sim = SimState.from_game_state(state)
        sim.shapes_graph = shape_info.get("graph", {})

        self.nodes_evaluated = 0

        # Pre-avaliar e podar: testar no maximo max_branch candidatos
        candidates = self._rank_candidates(sim)

        best_score = float("-inf")
        best_sid = -1
        best_path = []

        for screw_sim in candidates:
            score, path = self._search(sim, screw_sim, self.depth)

            # Penalizar falhados
            real = self._find_real(screw_sim, state)
            if real:
                key = (real.x, real.y, real.color)
                if key in self.failed_moves:
                    score -= 300

            if score > best_score:
                best_score = score
                best_sid = screw_sim.sid
                best_path = path

        # Mapear de volta ao parafuso real
        best_screw = None
        if best_sid >= 0:
            best_screw = self._find_real_by_sid(best_sid, state)

        if best_screw is None and available:
            best_screw = available[0]

        if best_screw:
            path_colors = " -> ".join(best_path[:self.depth])
            print(f"  [IA {self.depth}-jogadas] Plano: {path_colors}")
            print(f"  [IA {self.depth}-jogadas] Escolha: {best_screw.color} "
                  f"em ({best_screw.x},{best_screw.y}) "
                  f"score={best_score:.1f} "
                  f"({self.nodes_evaluated} nos)")
            self.history.append(best_screw)

        return best_screw

    def _rank_candidates(self, sim: SimState) -> List[SimScrew]:
        """Pre-rankeia candidatos para podar a busca."""
        avail = sim.available()
        if len(avail) <= self.max_branch:
            return avail

        scored = [(self._eval_screw(s, sim), s) for s in avail]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [s for _, s in scored[:self.max_branch]]

    def _search(self, sim: SimState, screw: SimScrew, depth: int) -> Tuple[float, List[str]]:
        """Busca em arvore com profundidade."""
        self.nodes_evaluated += 1

        score = self._eval_screw(screw, sim)
        new_sim = sim.remove_screw(screw)

        # Bonus por completar caixa
        new_completions = new_sim.completions - sim.completions
        score += new_completions * 300

        # Bonus por desbloquear parafusos
        old_free = len(sim.available())
        new_free = len(new_sim.available())
        newly_unblocked = max(0, new_free - old_free + 1)  # +1 porque removemos 1
        score += newly_unblocked * 30

        # Bonus extra: os parafusos desbloqueados sao uteis?
        if newly_unblocked > 0:
            score += self._value_unblocked(sim, new_sim)

        # Penalizar se ficou sem slots e nao completou nada
        if new_sim.empty_slots() == 0 and new_completions == 0:
            score -= 200

        path = [screw.color]

        if depth <= 1:
            return score, path

        # Buscar nas proximas jogadas
        next_avail = new_sim.available()
        if not next_avail:
            return score, path

        # Podar mais agressivo em niveis profundos
        branch = max(3, self.max_branch - depth)
        if len(next_avail) > branch:
            ranked = [(self._eval_screw(s, new_sim), s) for s in next_avail]
            ranked.sort(key=lambda x: x[0], reverse=True)
            next_avail = [s for _, s in ranked[:branch]]

        best_future = float("-inf")
        best_future_path = []

        for ns in next_avail:
            fs, fp = self._search(new_sim, ns, depth - 1)
            if fs > best_future:
                best_future = fs
                best_future_path = fp

        # Desconto: jogadas futuras valem menos (incerteza)
        discount = 0.75
        total = score + best_future * discount

        return total, path + best_future_path

    def _eval_screw(self, screw: SimScrew, sim: SimState) -> float:
        """Avalia um parafuso no estado simulado."""
        color = screw.color
        score = 0.0
        box = sim.box_color_counts()
        empty = sim.empty_slots()
        all_colors = Counter(s.color for s in sim.screws)

        # --- Matching com caixas ---
        if color in box:
            n = box[color]
            if n >= 3:
                score += 200  # vai completar!
            elif n == 2:
                score += 90
            elif n == 1:
                score += 45

        # --- Fila de espera ---
        queue = Counter(sim.queue_colors)
        if color in queue:
            score += 15 * queue[color]

        # --- Potencial de completar ---
        # Se tem 4+ dessa cor no tabuleiro, vale a pena agrupar
        total_this_color = all_colors.get(color, 0)
        in_box = box.get(color, 0)
        can_complete = total_this_color + in_box
        if can_complete >= 4:
            score += 30
        if can_complete >= 8:
            score += 20  # pode completar 2 caixas

        # --- Gestao de slots ---
        unique_in_box = len(box)
        if color not in box:
            if empty <= 1:
                score -= 100  # quase lotando, nao adicionar cor nova
            elif empty <= 3:
                score -= 30
            if unique_in_box >= 3:
                score -= 20  # muitas cores diferentes

        # --- Cor solitaria: perigosa ---
        if total_this_color == 1 and color not in box:
            score -= 40  # vai ocupar slot sem poder completar

        # --- Cadeia de desbloqueio ---
        # Verificar se esse parafuso e o ultimo de uma shape
        if screw.shape_id >= 0:
            same_shape = [s for s in sim.screws if s.shape_id == screw.shape_id]
            if len(same_shape) == 1:
                # Ultimo! Vai desbloquear shapes embaixo
                blocked_below = sim.shapes_graph.get(screw.shape_id, set())
                for below_id in blocked_below:
                    below_screws = [s for s in sim.screws
                                   if s.shape_id == below_id]
                    below_colors = Counter(s.color for s in below_screws)
                    for bc, bn in below_colors.items():
                        total_bc = all_colors.get(bc, 0) + box.get(bc, 0)
                        if total_bc + bn >= 4:
                            score += 50  # vai liberar cor que completa
                        if bn >= 3:
                            score += 40  # shape embaixo e quase toda da mesma cor
            elif len(same_shape) <= 3:
                # Faltam poucos pra liberar shape
                score += 10

        return score

    def _value_unblocked(self, old_sim: SimState, new_sim: SimState) -> float:
        """Quanto valem os parafusos que foram desbloqueados."""
        old_ids = {s.sid for s in old_sim.available()}
        new_avail = new_sim.available()
        bonus = 0.0
        box = new_sim.box_color_counts()

        for s in new_avail:
            if s.sid not in old_ids:
                # Parafuso novo liberado!
                if s.color in box:
                    n = box[s.color]
                    if n >= 3:
                        bonus += 60  # vai completar com esse!
                    elif n >= 2:
                        bonus += 30
                    else:
                        bonus += 15

                # Cores iguais dos que ja estao livres
                same_color_free = sum(1 for s2 in new_avail
                                     if s2.color == s.color)
                if same_color_free >= 4:
                    bonus += 25

        return bonus

    def _find_real(self, sim_screw, state):
        for s in state.screws:
            if s.x == sim_screw.x and s.y == sim_screw.y:
                return s
        return None

    def _find_real_by_sid(self, sid, state):
        if 0 <= sid < len(state.screws):
            return state.screws[sid]
        return None
