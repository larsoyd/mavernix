# Keeps programs on the desktops the user gave them.

shared_module(
    'program-desktops',
    ['program-desktops.cpp', 'assignments.cpp'],
    dependencies: [wayfire],
    cpp_args: wayfire_plugin_args,
    install: true,
    install_dir: wayfire_plugin_dir,
)
install_data('metadata/program-desktops.xml', install_dir: wayfire_metadata_dir)
