# Lets files dropped on a Steam window reach the web view Steam embeds in it.

add_languages('c', native: false)

steam_drops_dir = mavernix_libdir / 'steam-drops'
# headers only: the library takes its X11 calls from the copies Steam has loaded, so elsewhere it pulls in nothing
steam_drops_library = shared_module('mavernix-steam-drops', 'steam-drops.c',
    name_prefix: 'lib',
    c_args: ['-Werror'],
    dependencies: [dependency('x11').partial_dependency(compile_args: true),
        dependency('xcb').partial_dependency(compile_args: true)],
    install: true,
    install_dir: steam_drops_dir,
)
