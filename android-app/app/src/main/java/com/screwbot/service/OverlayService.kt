package com.screwbot.service

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.DisplayMetrics
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.ImageView
import android.widget.TextView
import com.screwbot.R
import com.screwbot.vision.ScrewDetector
import com.screwbot.vision.DetectedScrew
import com.screwbot.solver.ScrewSolverEngine

class OverlayService : Service() {

    private lateinit var windowManager: WindowManager
    private lateinit var handler: Handler
    private var overlayView: View? = null
    private var arrowView: View? = null

    private var mediaProjection: MediaProjection? = null
    private var virtualDisplay: VirtualDisplay? = null
    private var imageReader: ImageReader? = null

    private lateinit var detector: ScrewDetector
    private lateinit var solver: ScrewSolverEngine

    private var autoMode = false
    private var depth = 3
    private var screenWidth = 0
    private var screenHeight = 0
    private var screenDensity = 0

    private var isAnalyzing = false
    private val analyzeInterval = 1500L // ms entre analises

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        handler = Handler(Looper.getMainLooper())
        detector = ScrewDetector()
        solver = ScrewSolverEngine()

        val metrics = DisplayMetrics()
        @Suppress("DEPRECATION")
        windowManager.defaultDisplay.getMetrics(metrics)
        screenWidth = metrics.widthPixels
        screenHeight = metrics.heightPixels
        screenDensity = metrics.densityDpi
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent == null) return START_NOT_STICKY

        autoMode = intent.getBooleanExtra("autoMode", false)
        depth = intent.getIntExtra("depth", 3)
        solver.setDepth(depth)

        val resultCode = intent.getIntExtra("resultCode", 0)
        val data: Intent = intent.getParcelableExtra("data") ?: return START_NOT_STICKY

        createNotificationChannel()
        startForeground(NOTIFICATION_ID, buildNotification())

        setupMediaProjection(resultCode, data)
        createOverlay()
        startAnalyzing()

        return START_NOT_STICKY
    }

    private fun setupMediaProjection(resultCode: Int, data: Intent) {
        val projectionManager = getSystemService(Context.MEDIA_PROJECTION_SERVICE)
                as MediaProjectionManager
        mediaProjection = projectionManager.getMediaProjection(resultCode, data)

        imageReader = ImageReader.newInstance(
            screenWidth, screenHeight,
            PixelFormat.RGBA_8888, 2
        )

        virtualDisplay = mediaProjection?.createVirtualDisplay(
            "ScrewBotCapture",
            screenWidth, screenHeight, screenDensity,
            DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
            imageReader?.surface, null, handler
        )
    }

    @SuppressLint("InflateParams")
    private fun createOverlay() {
        // Bolha flutuante com status
        overlayView = LayoutInflater.from(this).inflate(R.layout.overlay_bubble, null)

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else
                @Suppress("DEPRECATION")
                WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = 20
            y = 200
        }

        // Permitir arrastar a bolha
        setupDrag(overlayView!!, params)

        windowManager.addView(overlayView, params)
    }

    @SuppressLint("ClickableViewAccessibility")
    private fun setupDrag(view: View, params: WindowManager.LayoutParams) {
        var initialX = 0
        var initialY = 0
        var initialTouchX = 0f
        var initialTouchY = 0f

        view.setOnTouchListener { _, event ->
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    initialX = params.x
                    initialY = params.y
                    initialTouchX = event.rawX
                    initialTouchY = event.rawY
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    params.x = initialX + (event.rawX - initialTouchX).toInt()
                    params.y = initialY + (event.rawY - initialTouchY).toInt()
                    windowManager.updateViewLayout(view, params)
                    true
                }
                else -> false
            }
        }
    }

    private fun startAnalyzing() {
        handler.post(object : Runnable {
            override fun run() {
                if (!isAnalyzing) {
                    isAnalyzing = true
                    analyzeScreen()
                    isAnalyzing = false
                }
                handler.postDelayed(this, analyzeInterval)
            }
        })
    }

    private fun analyzeScreen() {
        val bitmap = captureScreen() ?: return

        // Detectar parafusos
        val screws = detector.detect(bitmap)
        if (screws.isEmpty()) {
            updateOverlayStatus("Nenhum parafuso detectado")
            bitmap.recycle()
            return
        }

        // Escolher melhor jogada
        val bestMove = solver.chooseBest(screws)

        if (bestMove != null) {
            updateOverlayStatus("${bestMove.color} (${screws.size} parafusos)")
            showArrow(bestMove)

            if (autoMode) {
                // Esperar um pouco e tocar
                handler.postDelayed({
                    AutoTapService.instance?.tap(bestMove.x, bestMove.y)
                }, 300)
            }
        } else {
            updateOverlayStatus("Sem jogadas disponiveis")
        }

        bitmap.recycle()
    }

    private fun captureScreen(): Bitmap? {
        val image: Image = imageReader?.acquireLatestImage() ?: return null
        try {
            val plane = image.planes[0]
            val buffer = plane.buffer
            val pixelStride = plane.pixelStride
            val rowStride = plane.rowStride
            val rowPadding = rowStride - pixelStride * screenWidth

            val bitmap = Bitmap.createBitmap(
                screenWidth + rowPadding / pixelStride,
                screenHeight,
                Bitmap.Config.ARGB_8888
            )
            bitmap.copyPixelsFromBuffer(buffer)

            // Recortar padding se necessario
            return if (rowPadding > 0) {
                Bitmap.createBitmap(bitmap, 0, 0, screenWidth, screenHeight)
            } else {
                bitmap
            }
        } finally {
            image.close()
        }
    }

    private fun showArrow(screw: DetectedScrew) {
        // Remove seta anterior
        arrowView?.let {
            try { windowManager.removeView(it) } catch (_: Exception) {}
        }

        // Cria seta apontando pro parafuso
        val arrow = ImageView(this).apply {
            setImageResource(R.drawable.ic_arrow)
            setColorFilter(Color.GREEN)
        }

        val params = WindowManager.LayoutParams(
            80, 80,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else
                @Suppress("DEPRECATION")
                WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = screw.x - 40
            y = screw.y - 100
        }

        arrowView = arrow
        windowManager.addView(arrow, params)

        // Remover seta apos 2 segundos
        handler.postDelayed({
            try { windowManager.removeView(arrow) } catch (_: Exception) {}
        }, 2000)
    }

    private fun updateOverlayStatus(text: String) {
        overlayView?.findViewById<TextView>(R.id.tvOverlayStatus)?.text = text
    }

    override fun onDestroy() {
        super.onDestroy()
        handler.removeCallbacksAndMessages(null)
        overlayView?.let {
            try { windowManager.removeView(it) } catch (_: Exception) {}
        }
        arrowView?.let {
            try { windowManager.removeView(it) } catch (_: Exception) {}
        }
        virtualDisplay?.release()
        imageReader?.close()
        mediaProjection?.stop()
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID, "ScrewBot",
                NotificationManager.IMPORTANCE_LOW
            )
            getSystemService(NotificationManager::class.java)
                .createNotificationChannel(channel)
        }
    }

    private fun buildNotification(): Notification {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
                .setContentTitle("ScrewBot ativo")
                .setContentText("Analisando jogo...")
                .setSmallIcon(R.drawable.ic_bot)
                .build()
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
                .setContentTitle("ScrewBot ativo")
                .setContentText("Analisando jogo...")
                .setSmallIcon(R.drawable.ic_bot)
                .build()
        }
    }

    companion object {
        const val CHANNEL_ID = "screwbot_channel"
        const val NOTIFICATION_ID = 1001
    }
}
