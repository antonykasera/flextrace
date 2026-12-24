# Copyright (c) 2026 Antony Kasera
# SPDX-License-Identifier: Apache-2.0

if(CONFIG_FLEXTRACE)
  set(FLEXTRACE_DIR ${ZEPHYR_CURRENT_MODULE_DIR})
  zephyr_library_named(flextrace)
  zephyr_include_directories(${FLEXTRACE_DIR}/include)
  zephyr_library_sources(${FLEXTRACE_DIR}/src/ftr.c ftr_zephyr.c)
  zephyr_library_sources_ifdef(CONFIG_FLEXTRACE_THREADS
                               ${FLEXTRACE_DIR}/src/ftr_task.c ftr_threads.c)
  zephyr_linker_sources(SECTIONS names.ld)
  zephyr_library_compile_definitions_ifdef(CONFIG_FLEXTRACE_KERNEL_TIME
                                           FTR_CUSTOM_TIME)
  zephyr_library_compile_definitions_ifdef(CONFIG_FLEXTRACE_KEEP_LATEST
                                           FTR_KEEP_LATEST)
  if(CONFIG_FLEXTRACE_ZERO_LATENCY)
    zephyr_library_compile_options(
      -include ${CMAKE_CURRENT_SOURCE_DIR}/ftr_zero_latency.h)
  endif()
  if(CONFIG_FLEXTRACE_THREADS)
    zephyr_library_compile_definitions(FTR_TASKS=${CONFIG_FLEXTRACE_MAX_THREADS})
  endif()
  zephyr_compile_definitions_ifndef(CONFIG_FLEXTRACE_ASSERT FTR_DISABLE_ASSERT)
endif()
