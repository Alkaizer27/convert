package com.screwbot.vision

import android.graphics.Bitmap
import org.opencv.android.Utils
import org.opencv.core.*
import org.opencv.imgproc.Imgproc

data class DetectedScrew(
    val x: Int,
    val y: Int,
    val radius: Int,
    val color: String,
    val blocked: Boolean = false,
    val confidence: Double = 0.0,
    val shapeId: Int = -1
)

class ScrewDetector {

    // Ranges HSV para cada cor de parafuso
    private val colorRanges = mapOf(
        "rosa"      to Pair(Scalar(140.0, 60.0, 120.0),  Scalar(175.0, 255.0, 255.0)),
        "vermelho"  to Pair(Scalar(0.0, 80.0, 120.0),    Scalar(8.0, 255.0, 255.0)),
        "laranja"   to Pair(Scalar(8.0, 80.0, 120.0),    Scalar(22.0, 255.0, 255.0)),
        "amarelo"   to Pair(Scalar(22.0, 80.0, 120.0),   Scalar(35.0, 255.0, 255.0)),
        "verde"     to Pair(Scalar(35.0, 60.0, 80.0),    Scalar(85.0, 255.0, 255.0)),
        "ciano"     to Pair(Scalar(85.0, 60.0, 80.0),    Scalar(100.0, 255.0, 255.0)),
        "azul"      to Pair(Scalar(100.0, 60.0, 80.0),   Scalar(130.0, 255.0, 255.0)),
        "roxo"      to Pair(Scalar(130.0, 40.0, 80.0),   Scalar(145.0, 255.0, 255.0)),
        "magenta"   to Pair(Scalar(145.0, 40.0, 80.0),   Scalar(165.0, 255.0, 255.0)),
        "marrom"    to Pair(Scalar(5.0, 40.0, 40.0),     Scalar(20.0, 180.0, 150.0)),
    )

    fun detect(bitmap: Bitmap): List<DetectedScrew> {
        val mat = Mat()
        Utils.bitmapToMat(bitmap, mat)

        val gray = Mat()
        Imgproc.cvtColor(mat, gray, Imgproc.COLOR_RGBA2GRAY)
        Imgproc.medianBlur(gray, gray, 5)

        // Detectar circulos (parafusos)
        val circles = Mat()
        Imgproc.HoughCircles(
            gray, circles, Imgproc.HOUGH_GRADIENT,
            1.2, 30.0,  // dp, minDist
            100.0, 35.0, // param1, param2
            12, 35       // minRadius, maxRadius
        )

        val hsv = Mat()
        Imgproc.cvtColor(mat, hsv, Imgproc.COLOR_RGBA2RGB)
        val hsvTemp = Mat()
        Imgproc.cvtColor(hsv, hsvTemp, Imgproc.COLOR_RGB2HSV)

        val screws = mutableListOf<DetectedScrew>()

        // Regiao do jogo (excluir topo com caixas e fundo)
        val gameTop = (bitmap.height * 0.25).toInt()
        val gameBottom = (bitmap.height * 0.90).toInt()

        if (circles.cols() > 0) {
            for (i in 0 until circles.cols()) {
                val data = circles.get(0, i) ?: continue
                val cx = data[0].toInt()
                val cy = data[1].toInt()
                val r = data[2].toInt()

                // Filtrar por regiao do jogo
                if (cy < gameTop || cy > gameBottom) continue

                // Classificar cor
                val color = classifyColor(hsvTemp, cx, cy, r)
                if (color == "desconhecido") continue

                // Verificar padrao de cruz no centro
                val confidence = if (hasCrossPattern(gray, cx, cy, r)) 1.0 else 0.5

                screws.add(DetectedScrew(cx, cy, r, color, confidence = confidence))
            }
        }

        // Detectar bloqueio
        detectBlocking(screws)

        // Agrupar em shapes
        groupShapes(screws)

        mat.release()
        gray.release()
        circles.release()
        hsvTemp.release()
        hsv.release()

        return screws
    }

    private fun classifyColor(hsv: Mat, cx: Int, cy: Int, r: Int): String {
        val sampleRadius = (r * 0.5).toInt()
        val x1 = maxOf(0, cx - sampleRadius)
        val y1 = maxOf(0, cy - sampleRadius)
        val x2 = minOf(hsv.cols() - 1, cx + sampleRadius)
        val y2 = minOf(hsv.rows() - 1, cy + sampleRadius)

        if (x1 >= x2 || y1 >= y2) return "desconhecido"

        val roi = hsv.submat(y1, y2, x1, x2)
        val mean = Core.mean(roi)
        roi.release()

        val h = mean.`val`[0]
        val s = mean.`val`[1]
        val v = mean.`val`[2]

        if (s < 30 || v < 50) return "desconhecido"

        for ((name, range) in colorRanges) {
            val low = range.first
            val high = range.second
            if (h >= low.`val`[0] && h <= high.`val`[0] &&
                s >= low.`val`[1] && v >= low.`val`[2]) {
                return name
            }
        }

        return "desconhecido"
    }

    private fun hasCrossPattern(gray: Mat, cx: Int, cy: Int, r: Int): Boolean {
        if (cx < r || cy < r || cx + r >= gray.cols() || cy + r >= gray.rows()) {
            return false
        }

        val center = gray.get(cy, cx)?.get(0) ?: return false

        val offsets = listOf(
            Pair(0, -r / 2), Pair(0, r / 2),
            Pair(-r / 2, 0), Pair(r / 2, 0)
        )

        var crossCount = 0
        for ((dx, dy) in offsets) {
            val px = cx + dx
            val py = cy + dy
            if (px in 0 until gray.cols() && py in 0 until gray.rows()) {
                val value = gray.get(py, px)?.get(0) ?: continue
                if (Math.abs(value - center) > 20) {
                    crossCount++
                }
            }
        }

        return crossCount >= 2
    }

    private fun detectBlocking(screws: MutableList<DetectedScrew>) {
        for (i in screws.indices) {
            for (j in screws.indices) {
                if (i == j) continue
                val a = screws[i]
                val b = screws[j]
                val dist = Math.sqrt(
                    ((a.x - b.x).toDouble()).let { it * it } +
                    ((a.y - b.y).toDouble()).let { it * it }
                )
                // Se muito proximo e um esta acima do outro
                if (dist < a.radius * 3 && b.y > a.y + a.radius) {
                    screws[j] = b.copy(blocked = true)
                }
            }
        }
    }

    private fun groupShapes(screws: MutableList<DetectedScrew>) {
        val visited = BooleanArray(screws.size)
        var shapeId = 0

        for (i in screws.indices) {
            if (visited[i]) continue
            val group = mutableListOf(i)
            visited[i] = true
            val queue = ArrayDeque<Int>()
            queue.add(i)

            while (queue.isNotEmpty()) {
                val curr = queue.removeFirst()
                for (j in screws.indices) {
                    if (visited[j]) continue
                    val dist = Math.sqrt(
                        ((screws[curr].x - screws[j].x).toDouble()).let { it * it } +
                        ((screws[curr].y - screws[j].y).toDouble()).let { it * it }
                    )
                    val threshold = maxOf(screws[curr].radius, screws[j].radius) * 6.0
                    if (dist < threshold && screws[curr].blocked == screws[j].blocked) {
                        visited[j] = true
                        group.add(j)
                        queue.add(j)
                    }
                }
            }

            for (idx in group) {
                screws[idx] = screws[idx].copy(shapeId = shapeId)
            }
            shapeId++
        }
    }
}
