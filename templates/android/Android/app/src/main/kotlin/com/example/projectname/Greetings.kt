package com.example.projectname

/** The library's greetings, from its Swift half (Android/Swift) through JNI. */
object Greetings {
    init {
        System.loadLibrary("ProjectNameAndroid")
    }

    /**
     * The text of a greeting for [name].
     *
     * @throws IllegalArgumentException when [name] is empty.
     */
    @JvmStatic
    external fun greet(name: String): String
}
