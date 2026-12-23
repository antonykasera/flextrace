cmake_minimum_required(VERSION 3.16)
project(app C)

add_subdirectory(../.. flextrace)
add_executable(app main.c)
target_link_libraries(app PRIVATE flextrace::flextrace)
