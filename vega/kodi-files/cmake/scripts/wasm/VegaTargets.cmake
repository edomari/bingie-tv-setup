# Stage the Vega OS app (tools/wasm/vega) with the wasm build bundled as assets.
set(WASM_VEGA_STAGE_DIR "${CMAKE_BINARY_DIR}/vega_packaging/Kodi")
set(WASM_VEGA_WEB_DIR "${WASM_VEGA_STAGE_DIR}/assets/raw/kodi")

add_custom_target(package_vega
  COMMAND ${CMAKE_COMMAND} -E copy_directory
          "${CMAKE_SOURCE_DIR}/tools/wasm/vega"
          "${WASM_VEGA_STAGE_DIR}"
  COMMAND ${CMAKE_COMMAND} -E make_directory "${WASM_VEGA_WEB_DIR}/media"
  COMMAND ${CMAKE_COMMAND} -E copy_if_different
          "${CMAKE_SOURCE_DIR}/tools/wasm/kodi.html"
          "${WASM_VEGA_WEB_DIR}/index.html"
  COMMAND ${CMAKE_COMMAND} -E copy_if_different
          "${CMAKE_SOURCE_DIR}/media/splash.jpg"
          "${WASM_VEGA_WEB_DIR}/media/splash.jpg"
  COMMAND ${CMAKE_COMMAND} -E copy_if_different
          "${CMAKE_BINARY_DIR}/${APP_NAME_LC}.js"
          "${CMAKE_BINARY_DIR}/${APP_NAME_LC}.wasm"
          "${CMAKE_BINARY_DIR}/${APP_NAME_LC}.data"
          "${CMAKE_BINARY_DIR}/audio_worklet_processor.js"
          "${WASM_VEGA_WEB_DIR}"
  DEPENDS ${APP_NAME_LC}
  COMMENT "Staging Vega OS app in ${WASM_VEGA_STAGE_DIR}"
  VERBATIM
)

set_target_properties(package_vega PROPERTIES FOLDER "Build Utilities")
