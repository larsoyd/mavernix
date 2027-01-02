# Finds the programs that have stopped answering.

shared_module(
    'unresponsive-programs',
    ['unresponsive-programs.cpp'],
    dependencies: [wayfire],
    cpp_args: wayfire_plugin_args,
    install: true,
    install_dir: wayfire_plugin_dir,
)
install_data('metadata/unresponsive-programs.xml', install_dir: wayfire_metadata_dir)
