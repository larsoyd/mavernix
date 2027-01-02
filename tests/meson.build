# The tests: the logic that needs no screen, one file per subject.
#
#   meson test -C build

test_sources = '..' / 'src'
fake_ddcutil = shared_module('fake-ddcutil', 'fixtures/fake-ddcutil.c', dependencies: ddcutil_headers)

tests = {
    'snap-keys': {
        'sources': [test_sources / 'compositor/snap-keys/snap-steps.cpp'],
        'include': test_sources / 'compositor/snap-keys',
        'dependencies': [],
    },
    'shared-edges': {
        'sources': [test_sources / 'compositor/shared-edges/seam-math.cpp'],
        'include': test_sources / 'compositor/shared-edges',
        'dependencies': [],
    },
    'desktop-assignments': {
        'sources': [test_sources / 'compositor/program-desktops/assignments.cpp'],
        'include': test_sources / 'compositor/program-desktops',
        'dependencies': [],
    },
    'program-answers': {
        'sources': [],
        'include': test_sources / 'compositor/unresponsive-programs',
        'dependencies': [],
    },
    'hide-at-login': {
        'sources': [test_sources / 'compositor/hide-at-login/expectations.cpp'],
        'include': test_sources / 'compositor/hide-at-login',
        'dependencies': [],
    },
    'hide-pointer': {
        'sources': [test_sources / 'compositor/hide-pointer/typing-key.cpp'],
        'include': test_sources / 'compositor/hide-pointer',
        'dependencies': [dependency('xkbcommon')],
    },
    'dock-dig': {
        'sources': [
            test_sources / 'compositor/dock-dig/dig-detect.cpp',
            test_sources / 'compositor/dock-dig/dig-edges.cpp',
        ],
        'include': test_sources / 'compositor/dock-dig',
        'dependencies': [],
    },
    'warp-geometry': {
        'sources': [test_sources / 'compositor/minimize/warp-geometry.cpp'],
        'include': test_sources / 'compositor/minimize',
        'dependencies': [],
    },
    'zone-picker': {
        'sources': [test_sources / 'compositor/zone-picker/zone-layout.cpp'],
        'include': test_sources / 'compositor/zone-picker',
        'dependencies': [],
    },
    'window-gaps': {
        'sources': [test_sources / 'compositor/window-gaps/gap-math.cpp'],
        'include': test_sources / 'compositor/window-gaps',
        'dependencies': [],
    },
    'game-window': {
        'sources': [test_sources / 'compositor/game-window/game-marks.cpp'],
        'include': test_sources / 'compositor/game-window',
        'dependencies': [],
    },
    'shake-to-find': {
        'sources': [test_sources / 'compositor/shake-to-find/shake-detect.cpp'],
        'include': test_sources / 'compositor/shake-to-find',
        'dependencies': [],
    },
    'theme-file': {
        'sources': [test_sources / 'compositor/decoration/theme-file.cpp'],
        'include': test_sources / 'compositor/decoration',
        'dependencies': [tomlplusplus],
    },
    'title-text': {
        'sources': [
            test_sources / 'compositor/decoration/title-text.cpp',
            test_sources / 'compositor/decoration/fill-painter.cpp',
            test_sources / 'compositor/decoration/theme-file.cpp',
        ],
        'include': test_sources / 'compositor/decoration',
        'dependencies': [tomlplusplus, smooth_text, dependency('fontconfig'), dependency('wayland-server')],
    },
    'bar-picture': {
        'sources': [
            test_sources / 'compositor/decoration/fill-painter.cpp',
            test_sources / 'compositor/decoration/theme-file.cpp',
        ],
        'include': test_sources / 'compositor/decoration',
        'dependencies': [tomlplusplus, dependency('cairo')],
    },
    'smooth-label': {
        'sources': [],
        'include': test_sources / 'smooth-text',
        'dependencies': [smooth_text],
    },
    'label-screen': {
        'sources': [],
        'include': test_sources / 'gtk-module',
        'dependencies': [smooth_text, dependency('gdk-3.0')],
    },
    'keyboard': {
        'sources': [
            test_sources / 'apps/settings/shortcut-keys.cpp',
            test_sources / 'apps/settings/keyboard-layouts.cpp',
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'panel-modes': {
        'sources': [test_sources / 'apps/settings/panel-modes.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [],
    },
    'icon-theme-names': {
        'sources': [test_sources / 'apps/settings/icon-theme-names.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'game-facts': {
        'sources': [test_sources / 'shell/native/game-facts.cpp'],
        'include': test_sources / 'shell/native',
        'dependencies': [],
    },
    'window-games': {
        'sources': [
            test_sources / 'shell/native/window-games.cpp',
            test_sources / 'shell/native/game-facts.cpp',
            test_sources / 'shell/native/thumbnails.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/window-games.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'hidden-programs': {
        'sources': [
            test_sources / 'shell/native/hidden-programs.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/hidden-programs.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'window-attention': {
        'sources': [
            test_sources / 'shell/native/window-attention.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/window-attention.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'shortcut-pause': {
        'sources': [
            test_sources / 'shell/native/shortcut-pause.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/shortcut-pause.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'window-pictures': {
        'sources': [
            test_sources / 'shell/native/window-pictures.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/window-pictures.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'unresponsive-programs': {
        'sources': [
            test_sources / 'shell/native/unresponsive-programs.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/unresponsive-programs.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'program-desktops': {
        'sources': [
            test_sources / 'shell/native/program-desktops.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/program-desktops.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'recent-items': {
        'sources': [
            test_sources / 'shell/native/recent-items.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/recent-items.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'open-windows': {
        'sources': [
            test_sources / 'shell/native/open-windows.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/open-windows.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'entry-cursor': {
        'sources': [
            test_sources / 'shell/native/entry-cursor.cpp',
            test_sources / 'shell/native/compositor-socket.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/entry-cursor.hpp',
                                    test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'icon-fit': {
        'sources': [test_sources / 'shell/native/icon-fit.cpp'],
        'include': test_sources / 'shell/native',
        'dependencies': [],
    },
    'date-page': {
        'sources': [test_sources / 'shell/native/date-page.cpp'],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'dock-badge': {
        'sources': [test_sources / 'shell/native/dock-badge.cpp'],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'today': {
        'sources': [
            test_sources / 'shell/native/today.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/today.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'fitted-icon': {
        'sources': [
            test_sources / 'shell/native/icon-fit.cpp',
            test_sources / 'shell/native/icon-files.cpp',
            test_sources / 'shell/native/date-page.cpp',
            test_sources / 'shell/native/today.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/icon-files.hpp',
                                    test_sources / 'shell/native/today.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native, librsvg],
    },
    'theme-icon-files': {
        'sources': [
            test_sources / 'shell/native/icon-fit.cpp',
            test_sources / 'shell/native/icon-files.cpp',
            test_sources / 'shell/native/date-page.cpp',
            test_sources / 'shell/native/today.cpp',
            qt.compile_moc(headers: [test_sources / 'shell/native/icon-files.hpp',
                                    test_sources / 'shell/native/today.hpp'], dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native, librsvg],
    },
    'file-look': {
        'sources': [
            test_sources / 'shell/native/file-look.cpp',
            test_sources / 'shell/native/thumbnails.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/file-look.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'thumbnails': {
        'sources': [
            test_sources / 'shell/native/thumbnails.cpp',
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'folder-contents': {
        'sources': [
            test_sources / 'shell/native/folder-contents.cpp',
            test_sources / 'shell/native/file-moment.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/folder-contents.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'activated-start': {
        'sources': [
            test_sources / 'shell/native/activated-start.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/activated-start.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native, kwindowsystem],
        'env': {'QT_STYLE_OVERRIDE': 'style-at-login', 'XDG_ACTIVATION_TOKEN': 'spent-at-login'},
    },
    'clipboard-history': {
        'sources': [
            test_sources / 'shell/native/clipboard-history.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/clipboard-history.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native, kguiaddons],
    },
    'wallpaper-bridge': {
        'sources': [
            test_sources / 'shell/native/wallpaper-bridge.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/wallpaper-bridge.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'display-brightness': {
        'sources': [
            test_sources / 'apps/settings/display-brightness.cpp',
            test_sources / 'apps/settings/display-pane.cpp',
            test_sources / 'apps/settings/display-modes.cpp',
            test_sources / 'apps/settings/panel-modes.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/screen-layout.cpp',
            test_sources / 'apps/settings/screen-arrangement.cpp',
            test_sources / 'apps/settings/compositor-call.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/display-brightness.hpp', dependencies: qt_widgets),
            qt.compile_moc(headers: test_sources / 'apps/settings/display-pane.hpp', dependencies: qt_widgets),
            qt.compile_moc(headers: test_sources / 'apps/settings/display-modes.hpp', dependencies: qt_widgets),
            qt.compile_moc(headers: test_sources / 'apps/settings/screen-arrangement.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, ddcutil_headers],
        'env': {'FAKE_DDCUTIL': fake_ddcutil.full_path()},
        'depends': [fake_ddcutil],
    },
    'screen-layout': {
        'sources': [test_sources / 'apps/settings/screen-layout.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [],
    },
    'calendar-pane': {
        'sources': [
            test_sources / 'apps/settings/calendar-pane.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/calendar-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'datetime-pane': {
        'sources': [
            test_sources / 'apps/settings/datetime-pane.cpp',
            test_sources / 'apps/settings/menu-bar-box.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/datetime-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'emoji-set': {
        'sources': [
            test_sources / 'shell/native/emoji-set.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/emoji-set.hpp', dependencies: qt_native),
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native],
    },
    'typed-text': {
        'sources': [
            test_sources / 'shell/native/typed-text.cpp',
            qt.compile_moc(headers: test_sources / 'shell/native/typed-text.hpp', dependencies: qt_native),
            virtual_keyboard_header,
            virtual_keyboard_code,
        ],
        'include': test_sources / 'shell/native',
        'dependencies': [qt_native, wayland_client, kguiaddons, dependency('xkbcommon')],
    },
    'clipboard-pane': {
        'sources': [
            test_sources / 'apps/settings/clipboard-pane.cpp',
            test_sources / 'apps/settings/menu-bar-box.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/clipboard-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'desktop-pane': {
        'sources': [
            test_sources / 'apps/settings/desktop-pane.cpp',
            test_sources / 'apps/settings/picture-chooser.cpp',
            test_sources / 'apps/settings/pane-resets.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: [test_sources / 'apps/settings/desktop-pane.hpp',
                                    test_sources / 'apps/settings/picture-chooser.hpp'], dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, dependency('qt6', modules: ['Concurrent'])],
    },
    'back-forward': {
        'sources': [
            test_sources / 'apps/settings/back-forward.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/back-forward.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'search-field': {
        'sources': [
            test_sources / 'apps/settings/search-field.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/search-field.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'desktops-pane': {
        'sources': [
            test_sources / 'apps/settings/desktops-pane.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/desktops-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'dock-pane': {
        'sources': [
            test_sources / 'apps/settings/dock-pane.cpp',
            test_sources / 'apps/settings/choices-follower.cpp',
            test_sources / 'apps/settings/pane-resets.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/dock-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'startup-pane': {
        'sources': [
            test_sources / 'apps/settings/startup-pane.cpp',
            test_sources / 'apps/settings/startup-entries.cpp',
            test_sources / 'apps/settings/installed-programs.cpp',
            test_sources / 'apps/settings/program-picker.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: [test_sources / 'apps/settings/startup-pane.hpp',
                                    test_sources / 'apps/settings/program-picker.hpp'], dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, gio],
    },
    'defaults-pane': {
        'sources': [
            test_sources / 'apps/settings/defaults-pane.cpp',
            test_sources / 'apps/settings/installed-programs.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/defaults-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, gio],
    },
    'windows-pane': {
        'sources': [
            test_sources / 'apps/settings/windows-pane.cpp',
            test_sources / 'apps/settings/pane-resets.cpp',
            test_sources / 'apps/settings/installed-programs.cpp',
            test_sources / 'apps/settings/program-picker.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: [test_sources / 'apps/settings/windows-pane.hpp',
                                    test_sources / 'apps/settings/program-picker.hpp'], dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, gio],
    },
    'login-pane': {
        'sources': [
            test_sources / 'apps/settings/login-pane.cpp',
            test_sources / 'apps/settings/pane-resets.cpp',
            test_sources / 'apps/settings/pane-parts.cpp',
            test_sources / 'apps/settings/choices.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/login-pane.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'overview': {
        'sources': [
            test_sources / 'apps/settings/overview.cpp',
            qt.compile_moc(headers: test_sources / 'apps/settings/overview.hpp', dependencies: qt_widgets),
        ],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'menu-bar-box': {
        'sources': [test_sources / 'apps/settings/menu-bar-box.cpp', test_sources / 'apps/settings/choices.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'startup-entries': {
        'sources': [test_sources / 'apps/settings/startup-entries.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets, gio],
    },
    'pane-layout': {
        'sources': [test_sources / 'apps/settings/pane-parts.cpp'],
        'include': test_sources / 'apps/settings',
        'dependencies': [qt_widgets],
    },
    'settings-search': {
        'sources': [],
        'include': test_sources / 'apps/settings',
        'dependencies': [settings_parts_dep],
        'env': {'QT_QPA_PLATFORMTHEME': '', 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/nonexistent'},
    },
    'settings-window': {
        'sources': [],
        'include': test_sources / 'apps/settings',
        'dependencies': [settings_parts_dep],
        # qt6ct crashes in the menu bar offscreen, and the panes must not reach the session's bus
        'env': {'QT_QPA_PLATFORMTHEME': '', 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/nonexistent'},
    },
    'task-job': {
        'sources': [],
        'include': test_sources / 'apps/progress',
        'dependencies': [progress_parts_dep],
    },
}

foreach name, test_parts : tests
    test_file = 'test-' + name + '.cpp'
    executable_file = executable(
        'test-' + name,
        [test_file, test_parts['sources'], qt.compile_moc(sources: test_file, dependencies: qt_test)],
        include_directories: include_directories(test_parts['include']),
        dependencies: [qt_test, test_parts['dependencies']],
        # The shipped themes, for the theme file's test.
        cpp_args: ['-DTHEMES_DIR="' + (meson.project_source_root() / 'data' / 'themes') + '"'],
    )
    test(name, executable_file, env: {'QT_QPA_PLATFORM': 'offscreen'} + test_parts.get('env', {}),
        depends: test_parts.get('depends', []), timeout: test_parts.get('timeout', 30))
endforeach

# The three rules for placing tiles, against answers recorded from the proved ones in verified/.
layout_cases_test = executable(
    'test-layout-cases',
    [
        'test-layout-cases.cpp',
        test_sources / 'compositor/shared-edges/seam-math.cpp',
        test_sources / 'compositor/snap-keys/snap-steps.cpp',
        test_sources / 'compositor/window-gaps/gap-math.cpp',
        qt.compile_moc(sources: 'test-layout-cases.cpp', dependencies: qt_test),
    ],
    include_directories: include_directories(
        test_sources / 'compositor/shared-edges',
        test_sources / 'compositor/snap-keys',
        test_sources / 'compositor/window-gaps',
    ),
    dependencies: qt_test,
    cpp_args: ['-DLAYOUT_CASES="' + (meson.current_source_dir() / 'fixtures' / 'layout-cases.txt') + '"'],
)
test('layout-cases', layout_cases_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

quick_style_test = executable(
    'test-quick-style',
    ['test-quick-style.cpp', qt.compile_moc(sources: 'test-quick-style.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Gui', 'Qml', 'QuickControls2'])],
    cpp_args: ['-DQUICK_STYLE_DIR="' + (meson.project_source_root() / 'src' / 'session' / 'quick-style') + '"'],
)
test('quick-style', quick_style_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

menu_bar_clock_test = executable(
    'test-menu-bar-clock',
    ['test-menu-bar-clock.cpp', qt.compile_moc(sources: 'test-menu-bar-clock.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('menu-bar-clock', menu_bar_clock_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

program_streams_test = executable(
    'test-program-streams',
    ['test-program-streams.cpp', qt.compile_moc(sources: 'test-program-streams.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('program-streams', program_streams_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

clipboard_stack_size_test = executable(
    'test-clipboard-stack-size',
    ['test-clipboard-stack-size.cpp', qt.compile_moc(sources: 'test-clipboard-stack-size.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('clipboard-stack-size', clipboard_stack_size_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

app_grid_layout_test = executable(
    'test-app-grid-layout',
    ['test-app-grid-layout.cpp', qt.compile_moc(sources: 'test-app-grid-layout.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('app-grid-layout', app_grid_layout_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

app_grid_groups_test = executable(
    'test-app-grid-groups',
    ['test-app-grid-groups.cpp', qt.compile_moc(sources: 'test-app-grid-groups.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('app-grid-groups', app_grid_groups_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_leaving_test = executable(
    'test-dock-leaving',
    ['test-dock-leaving.cpp', qt.compile_moc(sources: 'test-dock-leaving.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-leaving', dock_leaving_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_launching_test = executable(
    'test-dock-launching',
    ['test-dock-launching.cpp', qt.compile_moc(sources: 'test-dock-launching.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-launching', dock_launching_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_counts_test = executable(
    'test-dock-counts',
    ['test-dock-counts.cpp', qt.compile_moc(sources: 'test-dock-counts.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-counts', dock_counts_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_drop_test = executable(
    'test-dock-drop',
    ['test-dock-drop.cpp', qt.compile_moc(sources: 'test-dock-drop.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: [
        '-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"',
        '-DLAYOUT_CASES="' + (meson.current_source_dir() / 'fixtures' / 'layout-cases.txt') + '"',
    ],
)
test('dock-drop', dock_drop_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_attention_test = executable(
    'test-dock-attention',
    ['test-dock-attention.cpp', qt.compile_moc(sources: 'test-dock-attention.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: [
        '-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"',
        '-DLAYOUT_CASES="' + (meson.current_source_dir() / 'fixtures' / 'layout-cases.txt') + '"',
    ],
)
test('dock-attention', dock_attention_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

pip_dock_test = executable(
    'test-pip-dock',
    [
        'test-pip-dock.cpp',
        test_sources / 'shell/native/window-games.cpp',
        test_sources / 'shell/native/game-facts.cpp',
        test_sources / 'shell/native/thumbnails.cpp',
        test_sources / 'shell/native/compositor-socket.cpp',
        qt.compile_moc(sources: 'test-pip-dock.cpp', dependencies: qt_test),
        qt.compile_moc(headers: [test_sources / 'shell/native/window-games.hpp',
                                test_sources / 'shell/native/compositor-socket.hpp'], dependencies: qt_native),
    ],
    include_directories: include_directories(test_sources / 'shell/native'),
    dependencies: [qt_test, qt_native, dependency('qt6', modules: ['Core', 'Gui', 'Qml', 'Quick'])],
    cpp_args: [
        '-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"',
        '-DDATA_DIR="' + (meson.project_source_root() / 'data') + '"',
    ],
)
test('pip-dock', pip_dock_test, env: {'QT_QPA_PLATFORM': 'offscreen', 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/nonexistent'},
    timeout: 60)

desktop_places_test = executable(
    'test-desktop-places',
    ['test-desktop-places.cpp', qt.compile_moc(sources: 'test-desktop-places.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-places', desktop_places_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_cell_test = executable(
    'test-desktop-cell',
    ['test-desktop-cell.cpp', qt.compile_moc(sources: 'test-desktop-cell.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-cell', desktop_cell_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_names_test = executable(
    'test-desktop-names',
    ['test-desktop-names.cpp', qt.compile_moc(sources: 'test-desktop-names.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml', 'Quick'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-names', desktop_names_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_band_test = executable(
    'test-desktop-band',
    ['test-desktop-band.cpp', qt.compile_moc(sources: 'test-desktop-band.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml', 'Quick'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-band', desktop_band_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_icon_motion_test = executable(
    'test-desktop-icon-motion',
    ['test-desktop-icon-motion.cpp', qt.compile_moc(sources: 'test-desktop-icon-motion.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml', 'Quick'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-icon-motion', desktop_icon_motion_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_icons_aside_test = executable(
    'test-desktop-icons-aside',
    ['test-desktop-icons-aside.cpp', qt.compile_moc(sources: 'test-desktop-icons-aside.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml', 'Quick'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-icons-aside', desktop_icons_aside_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

desktop_keys_test = executable(
    'test-desktop-keys',
    ['test-desktop-keys.cpp', qt.compile_moc(sources: 'test-desktop-keys.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('desktop-keys', desktop_keys_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_axis_test = executable(
    'test-dock-axis',
    ['test-dock-axis.cpp', qt.compile_moc(sources: 'test-dock-axis.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-axis', dock_axis_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_menus_test = executable(
    'test-dock-menus',
    ['test-dock-menus.cpp', qt.compile_moc(sources: 'test-dock-menus.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-menus', dock_menus_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

folder_keys_test = executable(
    'test-folder-keys',
    ['test-folder-keys.cpp', qt.compile_moc(sources: 'test-folder-keys.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('folder-keys', folder_keys_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_keys_test = executable(
    'test-dock-keys',
    ['test-dock-keys.cpp', qt.compile_moc(sources: 'test-dock-keys.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-keys', dock_keys_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

program_windows_test = executable(
    'test-program-windows',
    ['test-program-windows.cpp', qt.compile_moc(sources: 'test-program-windows.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('program-windows', program_windows_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_quit_test = executable(
    'test-dock-quit',
    ['test-dock-quit.cpp', qt.compile_moc(sources: 'test-dock-quit.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-quit', dock_quit_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_clicks_test = executable(
    'test-dock-clicks',
    ['test-dock-clicks.cpp', qt.compile_moc(sources: 'test-dock-clicks.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-clicks', dock_clicks_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_desktops_test = executable(
    'test-dock-desktops',
    ['test-dock-desktops.cpp', qt.compile_moc(sources: 'test-dock-desktops.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-desktops', dock_desktops_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

menu_box_test = executable(
    'test-menu-box',
    ['test-menu-box.cpp', qt.compile_moc(sources: 'test-menu-box.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Gui', 'Qml', 'Quick'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('menu-box', menu_box_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

logo_menu_test = executable(
    'test-logo-menu',
    ['test-logo-menu.cpp', qt.compile_moc(sources: 'test-logo-menu.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('logo-menu', logo_menu_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

dock_screen_test = executable(
    'test-dock-screen',
    ['test-dock-screen.cpp', qt.compile_moc(sources: 'test-dock-screen.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('dock-screen', dock_screen_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

screen_place_test = executable(
    'test-screen-place',
    ['test-screen-place.cpp', qt.compile_moc(sources: 'test-screen-place.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('screen-place', screen_place_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

folder_grid_scroll_test = executable(
    'test-folder-grid-scroll',
    ['test-folder-grid-scroll.cpp', qt.compile_moc(sources: 'test-folder-grid-scroll.cpp', dependencies: qt_test)],
    dependencies: [qt_test, dependency('qt6', modules: ['Core', 'Qml'])],
    cpp_args: ['-DSHELL_DIR="' + (meson.project_source_root() / 'src' / 'shell') + '"'],
)
test('folder-grid-scroll', folder_grid_scroll_test, env: {'QT_QPA_PLATFORM': 'offscreen'})

python = find_program('python3')
test(
    'quick-style-install',
    python,
    args: [files('test_quick_style_install.py')],
    env: {'BUILD_DIR': meson.project_build_root()},
)
test(
    'greeter-look',
    python,
    args: [files('test_greeter_look.py')],
    env: {'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session'},
)
test(
    'gtk-controls',
    python,
    args: [files('test_gtk_controls.py')],
    env: {
        'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session',
        'GTK_MODULE': gtk_menu_module.full_path(),
    },
    depends: gtk_menu_module,
    timeout: 300,
)
test(
    'settings-fit',
    python,
    args: [files('test_settings_fit.py')],
    env: {
        'SETTINGS_PROGRAM': settings_program.full_path(),
        'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session',
        'CONFIG_SOURCE_DIR': meson.project_source_root() / 'data' / 'config',
        'THEMES_SOURCE_DIR': meson.project_source_root() / 'data' / 'themes',
        'LOOKS_SOURCE_DIR': meson.project_source_root() / 'src' / 'apps' / 'theme-installer' / 'backend' / 'looks',
    },
    depends: settings_program,
    timeout: 120,
)
test(
    'icon-cache',
    python,
    args: [files('test_icon_cache.py')],
    env: {'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session'},
    timeout: 120,
)
test(
    'wine-entries',
    python,
    args: [files('test_wine_entries.py')],
    env: {'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session'},
    timeout: 120,
)
test(
    'settings-start',
    python,
    args: [files('test_settings_start.py')],
    env: {
        'SETTINGS_PROGRAM': settings_program.full_path(),
        'CONFIG_SOURCE_DIR': meson.project_source_root() / 'data' / 'config',
        'THEMES_SOURCE_DIR': meson.project_source_root() / 'data' / 'themes',
    },
    depends: settings_program,
    timeout: 180,
)
test(
    'progress-window',
    python,
    args: [files('test_progress_window.py')],
    env: {
        'PROGRESS_PROGRAM': progress_program.full_path(),
        'PROGRESS_QML_DIR': meson.project_source_root() / 'src' / 'apps' / 'progress' / 'qml',
        'CONFIG_SOURCE_DIR': meson.project_source_root() / 'data' / 'config',
        'THEMES_SOURCE_DIR': meson.project_source_root() / 'data' / 'themes',
    },
    depends: progress_program,
    timeout: 120,
)
# One file in six processes, which together run every test in it.
session_config_parts = 6
foreach part : range(1, session_config_parts + 1)
    test(
        'session-config-@0@'.format(part),
        python,
        args: [files('test_session_config.py'), '--part', part.to_string(), session_config_parts.to_string()],
        env: {
            'SESSION_SOURCE_DIR': meson.project_source_root() / 'src' / 'session',
            'CONFIG_SOURCE_DIR': meson.project_source_root() / 'data' / 'config',
            'THEMES_SOURCE_DIR': meson.project_source_root() / 'data' / 'themes',
            'EXTENSIONS_SOURCE_DIR': meson.project_source_root() / 'data' / 'extensions',
            'THEME_DOCS_DIR': meson.project_source_root() / 'docs' / 'themes',
            'LOOKS_SOURCE_DIR': meson.project_source_root() / 'src' / 'apps' / 'theme-installer' / 'backend' / 'looks',
        },
        timeout: 120,
    )
endforeach

test(
    'app-store',
    python,
    args: [files('test_app_store.py')],
    env: {'APP_STORE_BACKEND_DIR': meson.project_source_root() / 'src' / 'apps' / 'app-store' / 'backend'},
    # It starts a web server per test, and the sanitizer builds are slow.
    timeout: 180,
)

test(
    'emoji-list',
    python,
    args: [files('test_emoji_list.py')],
    env: {'EMOJI_SOURCE_DIR': meson.project_source_root() / 'data' / 'emoji'},
)

test(
    'shell-start-environment',
    python,
    args: [files('test_shell_start_environment.py')],
)

test(
    'shell-weak-maps',
    python,
    args: [files('test_shell_weak_maps.py')],
)

test(
    'n64-art',
    python,
    args: [files('test_n64_art.py')],
    timeout: 60,
)

test(
    'office-preview',
    python,
    args: [files('test_office_preview.py')],
    timeout: 60,
)

test(
    'file-action',
    python,
    args: [files('test_file_action.py')],
)

test(
    'reveal',
    python,
    args: [files('test_reveal.py')],
)

test(
    'shell-frame-steps',
    python,
    args: [files('test_shell_frame_steps.py')],
)

test(
    'cursors',
    python,
    args: [files('test_cursors.py')],
)

test(
    'make-icons',
    python,
    args: [files('test_make_icons.py')],
)

menu_test_sources = files('../src/shell/native/application-menu.cpp', '../src/shell/native/menu-registrar.cpp',
    '../src/shell/native/gmenu-reader.cpp')
menu_test_headers = files('../src/shell/native/application-menu.hpp', '../src/shell/native/menu-registrar.hpp',
    '../src/shell/native/gmenu-reader.hpp')
menu_test = executable('test-menu-adapters', 'test-menu-adapters.cpp', menu_test_sources,
    files('../src/shell/native/compositor-socket.cpp'),
    qt.compile_moc(sources: 'test-menu-adapters.cpp', headers: [menu_test_headers,
        files('../src/shell/native/compositor-socket.hpp')], dependencies: qt_test),
    include_directories: include_directories('../src/shell/native'), dependencies: [qt_test, qt_widgets, gio])
test('menu-adapters', find_program('dbus-run-session'), args: ['--', menu_test], timeout: 30)

menu_probe = executable('menu-probe', 'menu-probe.cpp', menu_test_sources,
    files('../src/shell/native/active-window.cpp', '../src/shell/native/compositor-socket.cpp',
        '../src/shell/native/xmenu-properties.cpp'),
    qt.compile_moc(sources: 'menu-probe.cpp', headers: [menu_test_headers,
        files('../src/shell/native/active-window.hpp', '../src/shell/native/compositor-socket.hpp',
            '../src/shell/native/xmenu-properties.hpp')], dependencies: qt_test),
    include_directories: include_directories('../src/shell/native'),
    dependencies: [qt_widgets, gio, dependency('xcb')])

reaper_menu_test = executable('test-reaper-menu-text', 'test-reaper-menu-text.cpp',
    qt.compile_moc(sources: 'test-reaper-menu-text.cpp', dependencies: qt_test),
    include_directories: include_directories('../src/reaper-menu'), dependencies: [qt_test])
test('reaper-menu-text', reaper_menu_test)

fake_swell = shared_module('libSwell', 'fake-swell.c', name_prefix: '', name_suffix: 'so',
    gnu_symbol_visibility: 'hidden')
xdg_shell_xml = dependency('wayland-protocols').get_variable('pkgdatadir') / 'stable/xdg-shell/xdg-shell.xml'
xdg_shell_header = custom_target('xdg-shell-header', input: xdg_shell_xml, output: 'xdg-shell-client-protocol.h',
    command: [wayland_scanner, 'client-header', '@INPUT@', '@OUTPUT@'])
xdg_shell_code = custom_target('xdg-shell-code', input: xdg_shell_xml, output: 'xdg-shell-protocol.c',
    command: [wayland_scanner, 'private-code', '@INPUT@', '@OUTPUT@'])
reaper_plugin_host = executable('reaper-plugin-host', 'reaper-plugin-host.cpp', xdg_shell_header, xdg_shell_code,
    dependencies: [dependency('glib-2.0'), dependency('wayland-client')], export_dynamic: true,
    gnu_symbol_visibility: 'hidden')
test('reaper-menu-plugin', python,
    args: [files('test_reaper_menu_plugin.py'), reaper_plugin_host, meson.current_build_dir(), reaper_menu_plugin],
    depends: fake_swell, timeout: 45)
test('reaper-menu-wayland', python,
    args: [files('test_reaper_menu_wayland.py'), reaper_plugin_host, meson.current_build_dir(), reaper_menu_plugin],
    depends: fake_swell, timeout: 100)
reaper_save_panel_test = executable('test-reaper-save-panel', 'test-reaper-save-panel.cpp',
    qt.compile_moc(sources: 'test-reaper-save-panel.cpp', dependencies: [qt_test, kio_widgets]),
    include_directories: include_directories('../src/reaper-files'), link_with: save_panel_library,
    dependencies: [qt_test, qt_widgets, kio_widgets])
test('reaper-save-panel', reaper_save_panel_test, env: {'QT_QPA_PLATFORM': 'offscreen'}, timeout: 60)
test('reaper-files-plugin', python,
    args: [files('test_reaper_files_plugin.py'), reaper_plugin_host, meson.current_build_dir(), reaper_files_plugin],
    depends: fake_swell, timeout: 75)

test('menu-session', python, args: files('test_menu_session.py'))
test('gtk-global-menu', python, args: [files('test_gtk_global_menu.py'), gtk_menu_module],
    depends: borderless_maximized_plugin, timeout: 65)
test('menu-routes', python, args: [files('test_gtk_global_menu.py'), gtk_menu_module, '--routes', menu_probe],
    depends: menu_discovery_plugin, timeout: 65)
foreach part : ['1', '2', '3']
    test('decorations-' + part, python, args: [files('test_decorations.py'), gtk_menu_module,
            meson.current_build_dir() / '../src/compositor/decoration'],
        env: {'DECOR_PART': part + '/3'}, depends: themed_decoration_plugin, timeout: 130)
endforeach
frame_client_code = []
xdg_decoration_xml = dependency('wayland-protocols').get_variable('pkgdatadir') / 'unstable/xdg-decoration/xdg-decoration-unstable-v1.xml'
foreach xml : [[frame_protocol_xml, 'mavernix-frame-v1'], [xdg_decoration_xml, 'xdg-decoration-unstable-v1']]
    frame_client_code += custom_target(xml[1] + '-client-header', input: xml[0], output: xml[1] + '-client-protocol.h',
        command: [wayland_scanner, 'client-header', '@INPUT@', '@OUTPUT@'])
    frame_client_code += custom_target(xml[1] + '-client-code', input: xml[0], output: xml[1] + '-protocol.c',
        command: [wayland_scanner, 'private-code', '@INPUT@', '@OUTPUT@'])
endforeach
frame_client = executable('frame-client', 'frame-client.c', frame_client_code, xdg_shell_header, xdg_shell_code,
    dependencies: dependency('wayland-client'))
test('frame-protocol', python, args: [files('test_frame_protocol.py'), frame_client,
        meson.current_build_dir() / '../src/compositor/decoration'],
    depends: themed_decoration_plugin, timeout: 75)
test('bar-join', python, args: [files('test_bar_join.py'), frame_client,
        meson.current_build_dir() / '../src/compositor/decoration'],
    depends: themed_decoration_plugin, timeout: 75)
test('tab-bar', python, args: [files('test_tab_bar.py'), frame_client,
        meson.current_build_dir() / '../src/compositor/decoration'],
    depends: themed_decoration_plugin, timeout: 40)
foreach part : ['1', '2', '3']
    test('gtk-server-frames-' + part, python, args: [files('test_gtk_server_frames.py'), gtk_menu_module,
            meson.current_build_dir() / '../src/compositor/decoration'],
        env: {'SSD_PART': part + '/3'}, depends: themed_decoration_plugin, timeout: 110)
endforeach
test('gtk-smooth-labels', python, args: [files('test_gtk_smooth_labels.py'), gtk_menu_module],
    timeout: 110)
test('gtk4-smooth-labels', python, args: [files('test_gtk4_smooth_labels.py'), gtk4_label_module],
    timeout: 120)

wine_menu_apps = []
foreach arch : [['x86_64-w64-mingw32-gcc', '64'], ['i686-w64-mingw32-gcc', '32']]
    wine_menu_apps += custom_target('wine-menu-app' + arch[1], input: 'wine-menu-app.c',
        output: 'wine-menu-app' + arch[1] + '.exe',
        command: [find_program(arch[0]), '-O2', '-Wall', '-Wextra', '-Werror', '-o', '@OUTPUT@', '@INPUT@'])
endforeach
private_bus = '--config-file=' + (meson.current_source_dir() / 'private-bus.conf')
program_files_test = executable(
    'test-program-files',
    [
        'test-program-files.cpp',
        test_sources / 'shell/native/program-files.cpp',
        test_sources / 'shell/native/game-facts.cpp',
        qt.compile_moc(sources: 'test-program-files.cpp', dependencies: qt_test),
        qt.compile_moc(headers: test_sources / 'shell/native/program-files.hpp', dependencies: qt_native),
    ],
    include_directories: include_directories(test_sources / 'shell/native'),
    dependencies: [qt_test, qt_native],
)
test('program-files', program_files_test, env: {'QT_QPA_PLATFORM': 'offscreen'})
launcher_counts_test = executable(
    'test-launcher-counts',
    [
        'test-launcher-counts.cpp',
        test_sources / 'shell/native/launcher-counts.cpp',
        qt.compile_moc(sources: 'test-launcher-counts.cpp', dependencies: qt_test),
        qt.compile_moc(headers: test_sources / 'shell/native/launcher-counts.hpp', dependencies: qt_native),
    ],
    include_directories: include_directories(test_sources / 'shell/native'),
    dependencies: [qt_test, qt_native],
)
test('launcher-counts', find_program('dbus-run-session'), args: [private_bus, '--', launcher_counts_test])
program_life_test = executable(
    'test-program-life',
    [
        'test-program-life.cpp',
        test_sources / 'shell/native/program-life.cpp',
        test_sources / 'shell/native/program-names.cpp',
        test_sources / 'shell/native/game-facts.cpp',
        qt.compile_moc(sources: 'test-program-life.cpp', dependencies: qt_test),
        qt.compile_moc(headers: test_sources / 'shell/native/program-life.hpp', dependencies: qt_native),
    ],
    include_directories: include_directories(test_sources / 'shell/native'),
    dependencies: [qt_test, qt_native],
)
test('program-life', find_program('dbus-run-session'), args: [private_bus, '--', program_life_test])
fake_steam_client = shared_library('fake-steam-client', 'fake-steam-client.cpp')
foreach part : range(4)
    test('steam-unread-@0@'.format(part + 1), find_program('dbus-run-session'),
        args: [private_bus, '--', python.full_path(), files('test_steam_unread.py'), steam_unread,
            fake_steam_client, part.to_string(), '4'],
        timeout: 90)
endforeach
test('wine-global-menu', find_program('dbus-run-session'),
    args: [private_bus, '--', python.full_path(), files('test_wine_global_menu.py'), wine_menu_bridge,
        meson.current_build_dir() / '../src/wine-menu', wine_menu_apps],
    depends: [wine_menu_windows, wine_menu_apps], timeout: 240, is_parallel: false)
if get_option('wayland_wine') != ''
    test('wine-wayland-menu', find_program('dbus-run-session'),
        args: [private_bus, '--', python.full_path(), files('test_wine_wayland_menu.py'), wine_menu_bridge,
            meson.current_build_dir() / '../src/wine-menu', wine_menu_apps[0], get_option('wayland_wine')],
        depends: [wine_menu_windows, wine_menu_apps], timeout: 200, is_parallel: false)
endif
