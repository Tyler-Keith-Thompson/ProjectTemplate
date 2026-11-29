// swift-tools-version: 6.4
import PackageDescription

// The Swift half of the Android app: the library, built with the Swift SDK for Android into
// libProjectNameAndroid.so, which the app loads and calls through JNI. In its own package so the
// published library never depends on it; it depends on the library by path. Hand-written, unlike
// the root manifest: scripts/modules.py doesn't generate it. The app's Gradle build builds it
// through scripts/android.py; see docs/agents/android.md.
let package = Package(
    name: "ProjectNameAndroid",
    products: [
        .library(name: "ProjectNameAndroid", type: .dynamic, targets: ["ProjectNameAndroid"]),
    ],
    dependencies: [
        // Named, so the identity does not depend on the checkout directory's name.
        .package(name: "ProjectName", path: "../.."),
    ],
    targets: [
        // The NDK's jni.h, which no module of the SDK exports.
        .target(name: "CJNI"),
        .target(
            name: "ProjectNameAndroid",
            dependencies: ["CJNI", .product(name: "Greetings", package: "ProjectName")]
        ),
    ]
)
