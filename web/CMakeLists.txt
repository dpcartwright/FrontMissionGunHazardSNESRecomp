cmake_minimum_required(VERSION 3.20)
# The browser build of the port and its native verifier.
#
#   native:  cmake -S web -B web/build-native && cmake --build web/build-native
#            -> gh-verify (replays a browser session chain, see src/verify.c)
#   wasm:    emcmake cmake -S web -B web/build-wasm && cmake --build web/build-wasm
#            -> sim.js + sim.wasm for web/client (tools/build-web.sh does both)
#
# Same translation units as port/ minus everything that needs SDL, threads or a
# filesystem (the desktop host, launcher, OSD, netplay, the desktop recorder);
# web/src/host_web.c supplies the host symbols they would have.
project(GunHazardWeb C CXX)
set(CMAKE_C_STANDARD 11)

set(PORT_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../port")
set(SNESRECOMP_ROOT "${PORT_ROOT}/snesrecomp" CACHE PATH "snesrecomp checkout")
# Same timing choices as the desktop build (runner.cmake defaults).
include(${SNESRECOMP_ROOT}/runner/runner.cmake)

set(_web_drop
    "/desktop/" "/netplay/" "/launcher" "/host_report\\.c$" "/snes_osd\\.c$"
    "/snes_savestate_menu\\.c$" "/diagnostics/replay_session\\.c$"
    "/diagnostics/trace_writer\\.c$" "/host_args\\.c$" "/snes_rewind\\.c$"
    "/snes_overlay_draw\\.c$" "/keybinds\\.c$"
    "/variant_selector\\.c$" "/\\.rc$" "/\\.manifest$")
set(WEB_RUNNER_SOURCES ${SNESRECOMP_RUNNER_SOURCES})
foreach(_re IN LISTS _web_drop)
    list(FILTER WEB_RUNNER_SOURCES EXCLUDE REGEX "${_re}")
endforeach()

# Edition (ADR 0001), as port/CMakeLists.txt: agtp (shipped) or jp (TAS gating).
set(GH_EDITION "agtp" CACHE STRING "agtp or jp")
if(GH_EDITION STREQUAL "jp")
    set(GH_GEN_DIR "${PORT_ROOT}/src/gen-jp")
    set(GH_CFG_DIR "${PORT_ROOT}/recomp-jp")
else()
    set(GH_GEN_DIR "${PORT_ROOT}/src/gen")
    set(GH_CFG_DIR "${PORT_ROOT}/recomp")
endif()
# Another generated tree of the same edition, e.g. the interpreter-only seed the differential tests
# use as reference: port/tools/regen.sh [--cfg-dir recomp-jp] --no-default-profiles --out-dir src/gen-seed[-jp]
set(GH_GEN_DIR_OVERRIDE "" CACHE PATH "generated C directory (default: the edition's)")
if(GH_GEN_DIR_OVERRIDE)
    set(GH_GEN_DIR "${GH_GEN_DIR_OVERRIDE}")
endif()
file(GLOB WEB_GEN_SOURCES CONFIGURE_DEPENDS "${GH_GEN_DIR}/*.c")
if(NOT WEB_GEN_SOURCES)
    message(FATAL_ERROR "${GH_GEN_DIR} is empty: run port/tools/regen.sh with the verified ROM")
endif()
set_source_files_properties(${WEB_GEN_SOURCES} PROPERTIES COMPILE_OPTIONS "-w")

add_library(gh_core STATIC
    ${WEB_RUNNER_SOURCES}
    ${WEB_GEN_SOURCES}
    ${PORT_ROOT}/src/game_rtl.c
    ${PORT_ROOT}/src/host_contract.c
    ${PORT_ROOT}/src/gen_stubs.c
    src/sim.c
    src/host_web.c
)
target_include_directories(gh_core PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/shim   # empty config.h: keeps SDL out of common_rtl.c
    ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${SNESRECOMP_RUNNER_INCLUDE_DIRS}
    ${SNESRECOMP_ROOT}/runner/src/desktop
    ${PORT_ROOT}/src
    ${GH_CFG_DIR}
)
target_compile_definitions(gh_core PUBLIC
    SNES_GAME_VERSION="web" SNES_GAME_TITLE="Front Mission Gun Hazard"
    SNESRECOMP_HAS_GENERATED_CODE=1)
target_link_libraries(gh_core PUBLIC ${SNESRECOMP_RUNNER_LIBRARIES})

if(EMSCRIPTEN)
    add_executable(sim src/wasm_main.c)
    target_link_libraries(sim PRIVATE gh_core)
    set(_exports
        _sim_init _sim_frame _sim_pixels _sim_frame_count _sim_audio _sim_hash_hex
        _sim_save_bound _sim_save _sim_load _sim_alloc _sim_free _sim_set_render_flags _sim_apu_offset _sim_set_apu_offset _malloc _free)
    list(JOIN _exports "," _exports_csv)
    target_link_options(sim PRIVATE
        "-sEXPORTED_FUNCTIONS=${_exports_csv}"
        "-sEXPORTED_RUNTIME_METHODS=HEAPU8,HEAP16,UTF8ToString"
        -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=134217728
        -sMODULARIZE=1 -sEXPORT_NAME=createGunHazard -sENVIRONMENT=web,node
        -sFILESYSTEM=0 -sASSERTIONS=0)
else()
    add_executable(gh-verify src/verify.c)
    target_link_libraries(gh-verify PRIVATE gh_core)
endif()
