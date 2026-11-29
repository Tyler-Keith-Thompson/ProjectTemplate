package com.example.projectname

import android.widget.TextView
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith

// Instrumented tests, on an emulator or a device (`just android-test`): the library's Swift code
// runs in the app's process, through JNI.
@RunWith(AndroidJUnit4::class)
class GreetingsTest {
    @Test
    fun greetingANameGivesTheLibrarysText() {
        val expected = "Hi, Ada"

        val actual = Greetings.greet("Ada")

        assertEquals(expected, actual)
    }

    @Test
    fun anEmptyNameThrowsIllegalArgumentException() {
        val name = ""

        assertThrows(IllegalArgumentException::class.java) { Greetings.greet(name) }
    }

    @Test
    fun theScreenShowsTheGreeting() {
        val expected = "Hi, Android"

        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                val actual = activity.findViewById<TextView>(R.id.greeting).text.toString()

                assertEquals(expected, actual)
            }
        }
    }
}
