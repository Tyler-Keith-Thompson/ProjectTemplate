package com.example.projectname

import android.app.Activity
import android.os.Bundle
import android.view.Gravity
import android.widget.TextView

/** The app's one screen: a greeting from the library. */
class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(
            TextView(this).apply {
                id = R.id.greeting
                gravity = Gravity.CENTER
                textSize = 24f
                text = Greetings.greet("Android")
            },
        )
    }
}
