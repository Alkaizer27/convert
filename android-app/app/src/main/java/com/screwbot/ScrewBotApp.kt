package com.screwbot

import android.app.Application
import org.opencv.android.OpenCVLoader

class ScrewBotApp : Application() {
    override fun onCreate() {
        super.onCreate()
        OpenCVLoader.initLocal()
    }
}
