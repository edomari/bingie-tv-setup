# Vega OS (Amazon Fire TV): libkodi runs inside the app process and renders
# into a surface the host app provides (see tools/vega-native).
list(APPEND PLATFORM_REQUIRED_DEPS OpenGLES EGL)
list(APPEND ARCH_DEFINES -DTARGET_VEGA)

set(PLATFORM_OPTIONAL_DEPS_EXCLUDE Alsa Bluetooth CAP CEC DBus LircClient Pipewire PulseAudio Sndio UDEV)
set(ENABLE_OPTICAL OFF CACHE BOOL "" FORCE)
set(TARGET_VEGA TRUE)
