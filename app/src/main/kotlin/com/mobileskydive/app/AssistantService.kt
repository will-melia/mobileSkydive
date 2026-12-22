package com.mobileskydive.app

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.service.voice.VoiceInteractionService
import android.service.voice.VoiceInteractionSession
import android.service.voice.VoiceInteractionSessionService
import android.view.Gravity
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView

/** Makes the app selectable as the device's default assistant. */
class AssistantService : VoiceInteractionService()

class AssistantSessionService : VoiceInteractionSessionService() {
    override fun onNewSession(args: Bundle?): VoiceInteractionSession = AssistantSession(this)
}

/** The assistant UI: a small popup at the bottom of the screen. Tap outside it to dismiss. */
class AssistantSession(context: Context) : VoiceInteractionSession(context) {
    override fun onCreateContentView(): View {
        val dp = context.resources.displayMetrics.density

        val card = TextView(context).apply {
            text = "Hi, I'm Skydive"
            textSize = 18f
            setTextColor(Color.BLACK)
            setPadding((24 * dp).toInt(), (24 * dp).toInt(), (24 * dp).toInt(), (24 * dp).toInt())
            background = GradientDrawable().apply {
                setColor(Color.WHITE)
                cornerRadius = 24 * dp
            }
            elevation = 8 * dp
        }

        return FrameLayout(context).apply {
            setOnClickListener { hide() }
            setPadding((12 * dp).toInt(), 0, (12 * dp).toInt(), (12 * dp).toInt())
            addView(
                card,
                FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT,
                    FrameLayout.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM,
                ),
            )
            // Keep the card clear of the gesture/nav bar.
            setOnApplyWindowInsetsListener { v, insets ->
                v.setPadding(v.paddingLeft, 0, v.paddingRight, (12 * dp).toInt() + insets.systemWindowInsetBottom)
                insets
            }
        }
    }
}
