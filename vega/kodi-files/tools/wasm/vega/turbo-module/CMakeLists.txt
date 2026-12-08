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
  kepler/turbo-modules/StaticServer.h
)

set(SOURCES
  kepler/turbo-modules/generated/KodiServerSpec.cpp
  kepler/turbo-modules/KodiServer.cpp
  kepler/turbo-modules/StaticServer.cpp
  kepler/AutoLinkInit.cpp
)

find_package(Apmf REQUIRED)
find_package(Kepler REQUIRED)
find_package(turbomoduleAPI CONFIG REQUIRED)

kepler_add_turbo_module_library(KodiServer SHARED ${HEADERS} ${SOURCES})

install(TARGETS KodiServer)
