package com.screwbot

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.media.projection.MediaProjectionManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.button.MaterialButton
import com.google.android.material.switchmaterial.SwitchMaterial
import com.screwbot.service.AutoTapService
import com.screwbot.service.OverlayService

class MainActivity : AppCompatActivity() {

    private lateinit var btnStart: MaterialButton
    private lateinit var tvStatus: TextView
    private lateinit var tvModeDesc: TextView
    private lateinit var tvDepth: TextView
    private lateinit var tvPermissions: TextView
    private lateinit var switchMode: SwitchMaterial
    private lateinit var seekDepth: SeekBar

    private var isRunning = false
    private var autoMode = false
    private var depth = 3

    private val mediaProjectionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == Activity.RESULT_OK && result.data != null) {
            startOverlayService(result.resultCode, result.data!!)
        } else {
            Toast.makeText(this, "Permissao de captura negada", Toast.LENGTH_SHORT).show()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        btnStart = findViewById(R.id.btnStart)
        tvStatus = findViewById(R.id.tvStatus)
        tvModeDesc = findViewById(R.id.tvModeDesc)
        tvDepth = findViewById(R.id.tvDepth)
        tvPermissions = findViewById(R.id.tvPermissions)
        switchMode = findViewById(R.id.switchMode)
        seekDepth = findViewById(R.id.seekDepth)

        switchMode.setOnCheckedChangeListener { _, checked ->
            autoMode = checked
            tvModeDesc.text = if (checked) {
                getString(R.string.mode_auto)
            } else {
                getString(R.string.mode_suggest)
            }
            updatePermissionsText()
        }

        seekDepth.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                depth = progress
                tvDepth.text = "$progress"
            }
            override fun onStartTrackingTouch(seekBar: SeekBar?) {}
            override fun onStopTrackingTouch(seekBar: SeekBar?) {}
        })

        btnStart.setOnClickListener {
            if (isRunning) {
                stopBot()
            } else {
                startBot()
            }
        }

        updatePermissionsText()
    }

    private fun startBot() {
        // 1. Verificar permissao de overlay
        if (!Settings.canDrawOverlays(this)) {
            val intent = Intent(
                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                Uri.parse("package:$packageName")
            )
            Toast.makeText(this, "Ative a permissao de Sobrepor outros apps", Toast.LENGTH_LONG).show()
            startActivity(intent)
            return
        }

        // 2. Se modo auto, verificar AccessibilityService
        if (autoMode && !isAccessibilityEnabled()) {
            Toast.makeText(this,
                "Ative o ScrewBot em Configuracoes > Acessibilidade",
                Toast.LENGTH_LONG).show()
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            return
        }

        // 3. Pedir permissao de captura de tela
        val projectionManager = getSystemService(Context.MEDIA_PROJECTION_SERVICE)
                as MediaProjectionManager
        mediaProjectionLauncher.launch(projectionManager.createScreenCaptureIntent())
    }

    private fun startOverlayService(resultCode: Int, data: Intent) {
        val intent = Intent(this, OverlayService::class.java).apply {
            putExtra("resultCode", resultCode)
            putExtra("data", data)
            putExtra("autoMode", autoMode)
            putExtra("depth", depth)
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent)
        } else {
            startService(intent)
        }

        isRunning = true
        btnStart.text = getString(R.string.btn_stop)
        tvStatus.text = getString(R.string.status_running)

        // Minimizar o app pra mostrar o jogo
        moveTaskToBack(true)
    }

    private fun stopBot() {
        stopService(Intent(this, OverlayService::class.java))
        isRunning = false
        btnStart.text = getString(R.string.btn_start)
        tvStatus.text = getString(R.string.status_idle)
    }

    private fun isAccessibilityEnabled(): Boolean {
        val service = "$packageName/${AutoTapService::class.java.canonicalName}"
        val enabledServices = Settings.Secure.getString(
            contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false
        return enabledServices.contains(service)
    }

    private fun updatePermissionsText() {
        val perms = mutableListOf("Overlay", "Captura de tela")
        if (autoMode) perms.add("Acessibilidade")
        tvPermissions.text = "Permissoes necessarias: ${perms.joinToString(", ")}"
    }
}
