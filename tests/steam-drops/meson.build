steam_drops_sdl_parent = executable('sdl-parent', 'sdl-parent.c', dependencies: dependency('sdl3'))
steam_drops_view = executable('xdnd-view', 'xdnd-view.c', dependencies: dependency('x11'))
steam_drops_embed = executable('embed', 'embed.c', dependencies: dependency('x11'))
steam_drops_qt_source = executable('qt-source', 'qt-source.cpp', dependencies: qt_widgets)
steam_drops_inputs = [steam_drops_library, steam_drops_sdl_parent, steam_drops_view, steam_drops_qt_source]

test('steam-drops-launchers', python, args: files('test_launchers.py'),
    env: {'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session'}, timeout: 60)
steam_drops_chain_step = executable('chain-step', 'chain-step.c')
steam_drops_other_preload = shared_module('other-preload', 'other-preload.c')
test('steam-drops-scope', python,
    args: [files('test_scope.py'), steam_drops_library, steam_drops_chain_step, steam_drops_other_preload], timeout: 60)
test('steam-drops-x11', python, args: [files('test_x11_drops.py'), steam_drops_inputs],
    workdir: meson.current_source_dir(), timeout: 420, is_parallel: false)
test('steam-drops-wayland', python, args: [files('test_wayland_drops.py'), steam_drops_library, steam_drops_sdl_parent,
        steam_drops_view],
    workdir: meson.current_source_dir(), timeout: 300, is_parallel: false)
if get_option('steam_drops_browser') != ''
    test('steam-drops-browser', python,
        args: [files('test_x11_drops.py'), steam_drops_inputs, '--browser', get_option('steam_drops_browser')],
        depends: steam_drops_embed,
        workdir: meson.current_source_dir(), timeout: 600, is_parallel: false)
endif
