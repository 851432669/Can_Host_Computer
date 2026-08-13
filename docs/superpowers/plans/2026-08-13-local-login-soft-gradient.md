# Local Login Soft Gradient Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Local login window's simple moving linear gradient with a subtle pink QQ-style soft-light animation that follows the active display refresh rate from 60 to 144 FPS.

**Architecture:** Keep `AnimatedGradientWidget` as the login window's background boundary. Add pure timing calculation for deterministic tests, manage the timer through widget/application lifecycle events, and pre-render transparent radial-light images that each frame only translates and blends.

**Tech Stack:** Python 3, PyQt6 (`QPainter`, `QImage`, `QRadialGradient`, `QElapsedTimer`, `QTimer`), unittest

## Global Constraints

- Only the Local login window changes; the main window and all authorization flows remain unchanged.
- Use an ice-blue base with visible but soft pink contrast and a small lavender transition.
- Do not add particles, polygon meshes, visible waves, WebEngine, GIF, network assets, or third-party runtime dependencies.
- Adapt to the current screen refresh rate and clamp the target to 60–144 FPS.
- Move the primary pink region on an approximately 8–16 second cycle so its position changes visibly within one second.
- Render the pink region as a smaller core plus a larger low-opacity halo sharing the exact same path.
- Pause animation while hidden, minimized, or application-inactive.
- Do not modify the bilingual manual.

---

### Task 1: Adaptive animation timing and lifecycle

**Files:**
- Create: `Local/CanPython_Local/tests/test_login_animation.py`
- Modify: `Local/CanPython_Local/app/gui/login_window.py`

**Interfaces:**
- Produces: `animation_timing(refresh_rate: float) -> tuple[int, int]`, returning `(target_fps, interval_ms)`.
- Produces: `AnimatedGradientWidget` lifecycle behavior where hidden/minimized/inactive means `timer.isActive() is False` and visible/active means `True`.

- [ ] **Step 1: Write failing timing tests**

  Add literal cases asserting `30 -> (60, 17)`, `60 -> (60, 17)`, `120 -> (120, 8)`, `144 -> (144, 7)`, `240 -> (144, 7)`, and invalid/non-positive values fall back to `(60, 17)`.

- [ ] **Step 2: Run the timing test and verify RED**

  Run `.venv-build\\Scripts\\python.exe -m unittest tests.test_login_animation.LoginAnimationTest.test_refresh_rate_is_clamped_to_supported_range -v` from `Local/CanPython_Local`. Expect import failure because `animation_timing` does not exist.

- [ ] **Step 3: Implement pure timing calculation**

  Add `animation_timing()` using `math.isfinite`, `round`, `min/max`, and `max(1, round(1000 / target_fps))`.

- [ ] **Step 4: Run timing tests and verify GREEN**

  Run the same unittest command and expect PASS.

- [ ] **Step 5: Write failing lifecycle tests**

  Create a real `AnimatedGradientWidget`, assert its timer is inactive while hidden, active after `show()` plus `QApplication.processEvents()`, and inactive after `hide()`. Also assert `timer.timerType()` is `Qt.TimerType.PreciseTimer`.

- [ ] **Step 6: Run lifecycle tests and verify RED**

  Run `.venv-build\\Scripts\\python.exe -m unittest tests.test_login_animation.LoginAnimationTest.test_animation_runs_only_while_visible -v`; expect failure because the current timer starts in the constructor and uses the default timer type.

- [ ] **Step 7: Implement lifecycle and screen-rate handling**

  Use `QElapsedTimer`, a precise `QTimer`, `showEvent`, `hideEvent`, `changeEvent`, `QGuiApplication.applicationStateChanged`, and `windowHandle().screenChanged` to update the interval and start/stop animation without changing page behavior.

- [ ] **Step 8: Run Task 1 tests**

  Run `.venv-build\\Scripts\\python.exe -m unittest tests.test_login_animation -v` and expect all Task 1 tests to pass.

### Task 2: Pre-rendered subtle pink soft-light layers

**Files:**
- Modify: `Local/CanPython_Local/app/gui/login_window.py`
- Modify: `Local/CanPython_Local/tests/test_login_animation.py`

**Interfaces:**
- Consumes: elapsed milliseconds from `QElapsedTimer`.
- Produces: cached `QImage` light layers rebuilt only for size/device-pixel-ratio changes and translated during `paintEvent`.

- [ ] **Step 1: Write failing render-cache test**

  Resize the real widget to `410 x 590`, show it, and assert it has four non-null cached light images. Save their cache keys, advance one animation frame, and assert the keys are unchanged to prove frames reuse pre-rendered images.

- [ ] **Step 2: Run render-cache test and verify RED**

  Run `.venv-build\\Scripts\\python.exe -m unittest tests.test_login_animation.LoginAnimationTest.test_soft_light_layers_are_cached_between_frames -v`; expect failure because the current widget generates a linear gradient directly in every paint.

- [ ] **Step 3: Implement cached soft-light rendering**

  Fill an ice-blue base and pre-render four oversized radial layers: two blush-pink layers with enough opacity to reach a pink-white region, one pale lavender transition layer, and one subtle ice-blue layer. Move their centers with slow sine/cosine paths derived from elapsed time and draw only cached images each frame.

- [ ] **Step 4: Run focused animation tests and verify GREEN**

  Run `.venv-build\\Scripts\\python.exe -m unittest tests.test_login_animation -v` and expect all animation tests to pass.

- [ ] **Step 5: Verify blue-pink contrast across the full widget**

  Render the real background widget at `410 x 590`, sample a two-dimensional grid covering the full surface, and assert the same frame contains an ice-blue region with `R-B <= -25`, a soft-pink region with `R-B >= -5`, and a total `R-B` span of at least `20`.

- [ ] **Step 6: Verify motion speed and synchronized pink halo**

  Assert the primary pink center moves at least `80 px` between `t=0` and `t=1 s`, the halo and core centers are identical, and the cached halo image is larger than the cached core image.

- [ ] **Step 7: Run Local regression tests and syntax checks**

  Run `python -m unittest tests.test_login_animation tests.test_gui_history tests.test_local_auth tests.test_permissions -v`, then `python -m py_compile app/gui/login_window.py tests/test_login_animation.py`. Use the existing `.venv-build` interpreter with the repository's existing cryptography site-packages on `PYTHONPATH`.

- [ ] **Step 8: Inspect the real login window offscreen**

  Render `LoginWindow` at `410 x 590` in the Qt offscreen platform, save a temporary PNG outside the repository, and visually confirm the background is subtly pink with no visible layer edge and the existing controls remain readable.

- [ ] **Step 9: Review diff and commit only scoped files**

  Run `git diff --check` and inspect the diff for `login_window.py`, `test_login_animation.py`, and this plan. Stage only those paths and commit with `feat: animate local login soft gradient`.
