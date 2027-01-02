# Wayfire looks for lib<name>.so, so the name must match metadata/drag-watch.xml
shared_module(
    'drag-watch',
    ['drag-watch.cpp'],
    dependencies: [wayfire],
    cpp_args: wayfire_plugin_args,
    install: true,
    install_dir: wayfire_plugin_dir,
)
install_data('metadata/drag-watch.xml', install_dir: wayfire_metadata_dir)
