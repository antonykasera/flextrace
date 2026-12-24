# Set FLEXTRACE_DEFINES before add_subdirectory() to pass build options such as
# FTR_DISABLE. Set FLEXTRACE_PACKETS to build ftr_packet, which needs the target
# flexlib::utils.

cmake_minimum_required(VERSION 3.16)

file(STRINGS "${CMAKE_CURRENT_LIST_DIR}/include/ftr_version.h" _flextrace_version
     REGEX "^#define FLEXTRACE_VERSION_(MAJOR|MINOR|PATCH) ")
foreach(_part MAJOR MINOR PATCH)
  string(REGEX MATCH "FLEXTRACE_VERSION_${_part} ([0-9]+)" _ "${_flextrace_version}")
  set(_flextrace_${_part} ${CMAKE_MATCH_1})
endforeach()

project(flextrace
        VERSION ${_flextrace_MAJOR}.${_flextrace_MINOR}.${_flextrace_PATCH}
        LANGUAGES C)

# a cache variable would hide the parent's set() (CMP0126)
if(NOT DEFINED FLEXTRACE_DEFINES)
  set(FLEXTRACE_DEFINES "")
endif()

add_library(flextrace STATIC src/ftr.c src/ftr_queue.c src/ftr_task.c)
add_library(flextrace::flextrace ALIAS flextrace)
target_include_directories(flextrace PUBLIC "${PROJECT_SOURCE_DIR}/include")
target_compile_features(flextrace PUBLIC c_std_11)
target_compile_definitions(flextrace PUBLIC ${FLEXTRACE_DEFINES})

if(FLEXTRACE_PACKETS)
  target_sources(flextrace PRIVATE src/ftr_packet.c)
  target_link_libraries(flextrace PRIVATE flexlib::utils)
endif()
