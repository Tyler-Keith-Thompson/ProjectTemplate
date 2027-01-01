# Firmware

The firmware's logic lives in ordinary modules, listed in `FIRMWARE_MODULES` (`scripts/modules.py`):
Bazel and SwiftPM build and test them on the Mac like any other, and Bazel also compiles each as
Embedded Swift for the chip (`//Sources/X:XEmbedded`, `tools/embedded.bzl`). `Firmware/` is the
ESP-IDF project. Its app, `Firmware/main`, is the only code that calls ESP-IDF; it imports the
modules from `//Firmware:Modules`, which the firmware build has Bazel build first.

- A firmware module must stay valid Embedded Swift: no Foundation, no `any` existentials (take
  `some` or a generic parameter), no reflection. `bazel build //...` compiles every firmware
  module for the chip, so `just test` fails on any of these.
- Firmware modules depend only on other firmware modules (`check()` in `scripts/modules.py`
  enforces it). External packages build for the host alone.
- Hardware sits behind protocols in the modules (a pin, a motor, a sensor), taken as generic
  parameters. The app implements them with ESP-IDF calls; tests drive the logic against a
  simulation of the device, written in the test target or `ProjectNameTestSupport`. Mockable can't
  build for the chip, so for hardware this replaces it: the one exception to the Mockable rule.
- Logic takes time and readings as inputs (a state machine the app's loop steps with the elapsed
  milliseconds), never a clock or a delay of its own, so tests run in simulated time.
- `Int` is 32 bits on the chip, 64 on the Mac. Pick integer types for the device's real ranges
  and guard arithmetic that could overflow.
  `just wasi-test` runs the suites with a 32-bit `Int`. <!-- wasm:line -->
- Keep `Firmware/main` thin: the protocols' ESP-IDF implementations and the loop. Each ESP-IDF
  component it calls goes in `PRIV_REQUIRES` in `Firmware/main/CMakeLists.txt`, and its header
  in `BridgingHeader.h`. Nothing tests it but `just firmware` and the board.
- The chip is `CONFIG_IDF_TARGET` in `Firmware/sdkconfig.defaults` and must be RISC-V (an
  ESP32-C or -H series, or the P4). Changing it means `MARCH` and `MABI` in `tools/embedded.bzl`
  too; the firmware build stops and prints the right ones when they differ.
- One Swift toolchain compiles the modules and the app: `VERSION` in `tools/embedded-swift`, a
  swift.org toolchain from swiftly (Xcode's has no Embedded Swift for RISC-V). The CI <!-- ci:line -->
  container in `.github/workflows/CI.yml` (`swift-bazel:<swift>-<bazel>`) is pinned to the same version; <!-- ci:line -->
  change both together. <!-- ci:line -->
- Anything that burns eFuses (secure boot, flash encryption, `idf.py efuse-*`) cannot be undone
  on that board. Never run it without the owner's go-ahead for that board.
