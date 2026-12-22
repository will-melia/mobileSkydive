package com.mobileskydive.app

import android.content.Intent
import android.speech.RecognitionService
import android.speech.SpeechRecognizer

/** No-op: Android only accepts a voice-interaction service as an assistant if it declares one. */
class AssistantRecognitionService : RecognitionService() {
    override fun onStartListening(recognizerIntent: Intent?, listener: Callback?) {
        listener?.error(SpeechRecognizer.ERROR_CLIENT)
    }

    override fun onCancel(listener: Callback?) {}
    override fun onStopListening(listener: Callback?) {}
}
