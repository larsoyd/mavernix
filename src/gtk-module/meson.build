# Moves a GTK 3 window's menu bar into the desktop's menu bar.

add_languages('c', native: false)

wayland_scanner = find_program('wayland-scanner')
appmenu_xml = files('appmenu.xml')
appmenu_header = custom_target('appmenu-header', input: appmenu_xml, output: 'appmenu-client-protocol.h',
    command: [wayland_scanner, 'client-header', '@INPUT@', '@OUTPUT@'])
appmenu_code = custom_target('appmenu-code', input: appmenu_xml, output: 'appmenu-protocol.c',
    command: [wayland_scanner, 'private-code', '@INPUT@', '@OUTPUT@'])

frame_header = custom_target('frame-header', input: frame_protocol_xml, output: 'mavernix-frame-v1-client-protocol.h',
    command: [wayland_scanner, 'client-header', '@INPUT@', '@OUTPUT@'])
frame_code = custom_target('frame-code', input: frame_protocol_xml, output: 'mavernix-frame-v1-protocol.c',
    command: [wayland_scanner, 'private-code', '@INPUT@', '@OUTPUT@'])

scale_xml = dependency('wayland-protocols').get_variable('pkgdatadir') / 'staging/fractional-scale/fractional-scale-v1.xml'
scale_header = custom_target('scale-header', input: scale_xml, output: 'fractional-scale-v1-client-protocol.h',
    command: [wayland_scanner, 'client-header', '@INPUT@', '@OUTPUT@'])
scale_code = custom_target('scale-code', input: scale_xml, output: 'fractional-scale-v1-protocol.c',
    command: [wayland_scanner, 'private-code', '@INPUT@', '@OUTPUT@'])

gtk_menu_module = shared_module('mavernix-global-menu', 'global-menu.c', 'server-frames.c', 'smooth-labels.c',
    'toolbar-groups.c', appmenu_header, appmenu_code, frame_header, frame_code, scale_header, scale_code,
    dependencies: [dependency('gtk+-wayland-3.0'), dependency('gtk+-x11-3.0'), dependency('gtk+-3.0'),
        dependency('dbusmenu-gtk3-0.4'), dependency('gio-unix-2.0'),
        dependency('wayland-client'), smooth_text],
    install: true,
    install_dir: mavernix_libdir / 'gtk-3.0',
)
