# The session scripts: start the desktop and write the compositor's and the
# shell's settings from a desktop config and its theme.

session_dir = mavernix_libdir / 'session'

paths = configuration_data()
paths.set('LIBRARY_DIR', get_option('prefix') / mavernix_libdir)
paths.set('DATA_DIR', get_option('prefix') / mavernix_datadir)
paths.set('QT_PLUGIN_DIR', qt_widgets.get_variable(pkgconfig: 'libdir', configtool: 'QT_INSTALL_LIBS') / 'qt6' / 'plugins')
configure_file(input: 'paths.sh.in', output: 'paths.sh', configuration: paths,
    install_dir: session_dir)
configure_file(input: 'paths.py.in', output: 'paths.py', configuration: paths,
    install_dir: session_dir)

install_data(
    'start-desktop',
    'configure-desktop',
    'new-session-log',
    'run-shell',
    'keep-running',
    'after-session',
    'compositor_call.py',
    install_dir: session_dir,
    install_mode: 'rwxr-xr-x',
)
install_data(
    'at_login.py',
    'global-menu.sh',
    'check_theme.py',
    'craft_theme.py',
    'extensions.py',
    'keep_icon_cache.py',
    'keep_wine_entries.py',
    'link_craft_style.py',
    'link_gimp_style.py',
    'link_libreoffice_style.py',
    'link_mozilla_style.py',
    'link_reaper_menu.py',
    'export_greeter_look.py',
    'log_guard.py',
    'make_app_theme.py',
    'make_default_programs.py',
    'make_shell_config.py',
    'make_wayfire_config.py',
    'pick_desktop.py',
    'refresh_desktops.py',
    'refresh_extensions.py',
    'refresh_themes.py',
    'theme_schedule.py',
    'themes.py',
    'toml_text.py',
    'user_choices.py',
    'write_interface_settings.py',
    'write_libreoffice_launchers.py',
    'run_xsettings.py',
    'steam_window_buttons.py',
    'undo_steam_drops.py',
    'kded5rc',
    'file_shortcut.py',
    'n64_art.py',
    'office_preview.py',
    install_dir: session_dir,
)
install_subdir('quick-style', install_dir: mavernix_libdir / 'qml', strip_directory: true, install_tag: 'quick-style')
# kirigami looks for the colours of a quick style in a file named after it
install_symlink('org.kde.desktop.kvantum.so', pointing_to: 'org.kde.desktop.so',
    install_dir: get_option('libdir') / 'qt6' / 'plugins' / 'kf6' / 'kirigami' / 'platform', install_tag: 'quick-style')
install_data('bin/mavernix-dock-geometry', 'bin/mavernix-switch', 'bin/mavernix-reload', 'bin/mavernix-reconfigure',
    'bin/mavernix-logout',
    'bin/mavernix-file-action', 'bin/mavernix-check-theme', 'bin/mavernix-extensions-changed',
    'bin/mavernix-start-program', 'bin/mavernix-open', 'bin/mavernix-reveal',
    install_dir: session_dir / 'bin', install_mode: 'rwxr-xr-x')
install_data('notice/shell.qml', install_dir: session_dir / 'notice')
install_data('portals/wayfire-portals.conf', install_dir: session_dir / 'portals')
install_data('menus/applications.menu', install_dir: session_dir / 'menus')
install_data('menus/mavernix-games.directory', 'menus/mavernix-utilities.directory',
    install_dir: get_option('datadir') / 'desktop-directories')
install_data('nvidia/compositor-profile', 'nvidia/global-profile', install_dir: session_dir / 'nvidia')
# with the session's qt6ct the kde helper calls the portal while starting and both wait 25 s
install_data('portals' / 'plasma-xdg-desktop-portal-kde.conf',
    install_dir: get_option('prefix') / 'lib' / 'systemd' / 'user' / 'plasma-xdg-desktop-portal-kde.service.d',
    rename: 'mavernix.conf')

# The login screen's entry.
configure_file(
    input: 'mavernix.desktop.in',
    output: 'mavernix.desktop',
    configuration: paths,
    install_dir: get_option('datadir') / 'wayland-sessions',
)

configure_file(
    input: 'send-to-desktop.desktop.in',
    output: 'mavernix-send-to-desktop.desktop',
    configuration: paths,
    install_dir: get_option('datadir') / 'kio' / 'servicemenus',
)

# dolphin draws nintendo 64 roms as cartridges with the game's logo
configure_file(
    input: 'mavernix-n64.thumbnailer.in',
    output: 'mavernix-n64.thumbnailer',
    configuration: paths,
    install_dir: get_option('datadir') / 'thumbnailers',
)

# documents show their first page drawn by wordcraft
configure_file(
    input: 'mavernix-office.thumbnailer.in',
    output: 'mavernix-office.thumbnailer',
    configuration: paths,
    install_dir: get_option('datadir') / 'thumbnailers',
)
