package com.screwbot.solver

import com.screwbot.vision.DetectedScrew

data class SimScrew(
    val id: Int,
    val color: String,
    val x: Int,
    val y: Int,
    val radius: Int,
    val blocked: Boolean,
    val shapeId: Int
)

class SimState(
    val screws: MutableList<SimScrew>,
    val boxSlots: MutableList<String?>,
    var completions: Int = 0
) {
    fun copy(): SimState {
        return SimState(
            screws.map { it.copy() }.toMutableList(),
            boxSlots.toMutableList(),
            completions
        )
    }

    fun available(): List<SimScrew> = screws.filter { !it.blocked }

    fun emptySlots(): Int = boxSlots.count { it == null }

    fun boxColorCounts(): Map<String, Int> {
        return boxSlots.filterNotNull()
            .filter { it != "desconhecido" }
            .groupingBy { it }
            .eachCount()
    }

    fun removeScrew(screw: SimScrew): SimState {
        val ns = this.copy()

        ns.screws.removeAll { it.id == screw.id }

        // Colocar cor no slot
        val emptyIdx = ns.boxSlots.indexOfFirst { it == null }
        if (emptyIdx >= 0) {
            ns.boxSlots[emptyIdx] = screw.color
        }

        // Verificar se completou 4
        val counts = ns.boxSlots.filterNotNull()
            .filter { it != "desconhecido" }
            .groupingBy { it }
            .eachCount()

        for ((color, count) in counts) {
            if (count >= 4) {
                var removed = 0
                for (i in ns.boxSlots.indices) {
                    if (ns.boxSlots[i] == color && removed < 4) {
                        ns.boxSlots[i] = null
                        removed++
                    }
                }
                ns.completions = this.completions + 1
            }
        }

        // Desbloquear vizinhos
        if (screw.shapeId >= 0) {
            val shapeStillHas = ns.screws.any { it.shapeId == screw.shapeId }
            if (!shapeStillHas) {
                // Shape removida, desbloquear shapes abaixo
                for (s in ns.screws) {
                    if (s.blocked) {
                        val stillBlocked = ns.screws.any { other ->
                            other.shapeId != s.shapeId &&
                            !other.blocked &&
                            dist(other, s) < other.radius * 4
                        }
                        if (!stillBlocked) {
                            val idx = ns.screws.indexOf(s)
                            if (idx >= 0) {
                                ns.screws[idx] = s.copy(blocked = false)
                            }
                        }
                    }
                }
            }
        }

        return ns
    }

    private fun dist(a: SimScrew, b: SimScrew): Double {
        val dx = (a.x - b.x).toDouble()
        val dy = (a.y - b.y).toDouble()
        return Math.sqrt(dx * dx + dy * dy)
    }
}


class ScrewSolverEngine {

    private var depth = 3
    private var maxBranch = 6
    private var nodesEvaluated = 0

    fun setDepth(d: Int) { depth = d.coerceIn(2, 5) }

    fun chooseBest(screws: List<DetectedScrew>): DetectedScrew? {
        val available = screws.filter { !it.blocked }
        if (available.isEmpty()) return null

        val sim = toSimState(screws)
        nodesEvaluated = 0

        // Pre-ranquear candidatos
        val candidates = rankCandidates(sim)

        var bestScore = Double.NEGATIVE_INFINITY
        var bestId = -1

        for (screw in candidates) {
            val (score, _) = search(sim, screw, depth)
            if (score > bestScore) {
                bestScore = score
                bestId = screw.id
            }
        }

        return if (bestId >= 0 && bestId < screws.size) screws[bestId] else available.firstOrNull()
    }

    private fun toSimState(screws: List<DetectedScrew>): SimState {
        val simScrews = screws.mapIndexed { i, s ->
            SimScrew(i, s.color, s.x, s.y, s.radius, s.blocked, s.shapeId)
        }.toMutableList()
        // 8 slots vazios (2 caixas x 4)
        val boxSlots = MutableList<String?>(8) { null }
        return SimState(simScrews, boxSlots)
    }

    private fun rankCandidates(sim: SimState): List<SimScrew> {
        val avail = sim.available()
        if (avail.size <= maxBranch) return avail

        return avail
            .map { Pair(evalScrew(it, sim), it) }
            .sortedByDescending { it.first }
            .take(maxBranch)
            .map { it.second }
    }

    private fun search(sim: SimState, screw: SimScrew, d: Int): Pair<Double, List<String>> {
        nodesEvaluated++

        val score = evalScrew(screw, sim)
        val newSim = sim.removeScrew(screw)
        val completionBonus = (newSim.completions - sim.completions) * 300.0

        // Valor dos desbloqueados
        val oldFree = sim.available().size
        val newFree = newSim.available().size
        val unblocked = maxOf(0, newFree - oldFree + 1)
        val unlockBonus = unblocked * 30.0

        val path = mutableListOf(screw.color)

        if (d <= 1) {
            return Pair(score + completionBonus + unlockBonus, path)
        }

        val nextAvail = newSim.available()
        if (nextAvail.isEmpty()) {
            return Pair(score + completionBonus + unlockBonus, path)
        }

        // Poda mais agressiva em niveis profundos
        val branch = maxOf(3, maxBranch - d)
        val candidates = if (nextAvail.size > branch) {
            nextAvail
                .map { Pair(evalScrew(it, newSim), it) }
                .sortedByDescending { it.first }
                .take(branch)
                .map { it.second }
        } else nextAvail

        var bestFuture = Double.NEGATIVE_INFINITY
        var bestFuturePath = emptyList<String>()

        for (ns in candidates) {
            val (fs, fp) = search(newSim, ns, d - 1)
            if (fs > bestFuture) {
                bestFuture = fs
                bestFuturePath = fp
            }
        }

        val discount = 0.75
        val total = score + completionBonus + unlockBonus + bestFuture * discount

        return Pair(total, path + bestFuturePath)
    }

    private fun evalScrew(screw: SimScrew, sim: SimState): Double {
        val color = screw.color
        var score = 0.0
        val box = sim.boxColorCounts()
        val empty = sim.emptySlots()
        val allColors = sim.screws.groupingBy { it.color }.eachCount()

        // Match com caixas
        val inBox = box.getOrDefault(color, 0)
        when {
            inBox >= 3 -> score += 200.0  // completa!
            inBox == 2 -> score += 90.0
            inBox == 1 -> score += 45.0
        }

        // Potencial de completar
        val total = allColors.getOrDefault(color, 0) + inBox
        if (total >= 4) score += 30.0
        if (total >= 8) score += 20.0

        // Gestao de slots
        if (color !in box) {
            if (empty <= 1) score -= 100.0
            else if (empty <= 3) score -= 30.0
            if (box.size >= 3) score -= 20.0
        }

        // Cor solitaria
        if (allColors.getOrDefault(color, 0) == 1 && color !in box) {
            score -= 40.0
        }

        // Desbloqueio de vizinhos
        for (s in sim.screws) {
            if (s.blocked && s.shapeId == screw.shapeId) {
                score += 25.0
                if (s.color == color) score += 35.0  // combo!
            }
        }

        return score
    }
}
