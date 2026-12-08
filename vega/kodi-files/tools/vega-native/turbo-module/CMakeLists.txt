cmake_minimum_required(VERSION 3.22)
project(KodiServer VERSION 1.0 LANGUAGES CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_link_options("LINKER:--no-undefined" "LINKER:-z,defs")
endif()

set(HEADERS
  kepler/turbo-modules/generated/KodiServerSpec.h
  kepler/turbo-modules/KodiServer.h
)

set(SOURCES
  kepler/turbo-modules/generated/KodiServerSpec.cpp
  kepler/turbo-modules/KodiServer.cpp
  kepler/AutoLinkInit.cpp
)

find_package(Apmf REQUIRED)
find_package(Kepler REQUIRED)
find_package(turbomoduleAPI CONFIG REQUIRED)

kepler_add_turbo_module_library(KodiServer SHARED ${HEADERS} ${SOURCES})
target_link_libraries(KodiServer PRIVATE dl)

install(TARGETS KodiServer)

# Native UI component library, loaded by KeplerScript as "/tv.kodi.vega.ui".
kepler_add_idl_import_library(
  ui_idl
  PACKAGES
  com.amazon.kepler.audio
  com.amazon.kepler.graphics
  com.amazon.kepler.buffer
  com.amazon.kepler.runtime
  com.amazon.kepler.pkg
  com.amazon.kepler.uitoolkit.graphics
  com.amazon.kepler.uitoolkit.view
  com.amazon.kepler.uitoolkit.react
)
kepler_add_library(kodiui SHARED kepler/ui/KodiUI.cpp)
target_include_directories(kodiui PRIVATE kepler/iface)
target_link_libraries(kodiui PRIVATE ui_idl dl)
kepler_install_components(kodiui IN_PROCESS "/tv.kodi.vega.ui")
set_target_properties(kodiui PROPERTIES PREFIX "" OUTPUT_NAME "tv.kodi.vega.ui")
install(TARGETS kodiui)

# libkodi.so is built separately by Kodi's own build (cmake/platform/linux/vega.cmake)
# and copied to prebuilt/armv7 by tools/vega-native/stage.sh.
set(KODI_PREBUILT ${CMAKE_CURRENT_SOURCE_DIR}/prebuilt/${CMAKE_SYSTEM_PROCESSOR})
if(EXISTS ${KODI_PREBUILT}/libkodi.so)
  file(GLOB KODI_PREBUILT_LIBS ${KODI_PREBUILT}/*.so*)
  install(FILES ${KODI_PREBUILT_LIBS} DESTINATION lib)
endif()
