// Exit tests, in a file of their own: each runs its body in a child process, which some platforms // wasm:line
// (WASI) cannot start, and those builds leave out every file holding one. // wasm:line
//| // Exit tests, in a file of their own: each runs its body in a child process. // !wasm:line
// performance:begin
//|
//| // iOS, watchOS, tvOS and visionOS have no exit tests, so the simulator runs of these tests
//| // (SIMULATOR_TESTS, WATCH_SIMULATOR_TESTS and the rest in scripts/modules.py) leave them out.
//| #if !os(iOS) && !os(watchOS) && !os(tvOS) && !os(visionOS)
//| import Greetings
//| import ProjectNameTestSupport
//| import Testing
//|
//| @Suite("Greeting: traps")
//| struct GreetingExitTests {
//|     @Test("The plain spelling traps on an empty name", .tags(.precondition))
//|     func plainEmptyNameTraps() async {
//|         await #expect(processExitsWith: .failure) {
//|             _ = Greeting(name: "")
//|         }
//|     }
//| }
//| #endif
// performance:end
