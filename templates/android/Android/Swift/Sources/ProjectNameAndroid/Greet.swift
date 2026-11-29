import CJNI
import Greetings

/// `Greetings.greet(name)` in the Android app (`com.example.projectname.Greetings`): the text of a
/// greeting for `name`.
///
/// - Parameters:
///   - environment: The calling thread's JNI environment.
///   - name: The name to greet, a Java string.
/// - Returns: The greeting's text. When `name` is empty (`EmptyName`), `nil`, with an
///   `IllegalArgumentException` thrown into Java.
@_cdecl("Java_com_example_projectname_Greetings_greet")
public func greet(_ environment: UnsafeMutablePointer<JNIEnv?>, _: jclass, _ name: jstring) -> jstring? {
    // The VM fills every attached thread's function table, and every entry this calls; a missing
    // one is a broken VM that no caller could recover from, so the force unwraps trap.
    let functions = environment.pointee!.pointee
    guard let characters = functions.GetStringUTFChars!(environment, name, nil) else {
        return nil  // The VM has thrown OutOfMemoryError.
    }
    defer { functions.ReleaseStringUTFChars!(environment, name, characters) }
    do {
        let greeting = try Greeting(name: String(cString: characters))
        return functions.NewStringUTF!(environment, greeting.text)
    } catch {
        let exception = functions.FindClass!(environment, "java/lang/IllegalArgumentException")
        _ = functions.ThrowNew!(environment, exception, "The name is empty.")
        return nil
    }
}
