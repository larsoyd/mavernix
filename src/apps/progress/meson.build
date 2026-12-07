# A window that runs one command and shows its progress and output.

progress_parts = static_library(
    'progress-parts',
    ['task-job.cpp', qt.compile_moc(headers: 'task-job.hpp', dependencies: qt_quick)],
    dependencies: [qt_quick],
)
progress_parts_dep = declare_dependency(
    link_with: progress_parts,
    include_directories: include_directories('.'),
    dependencies: [qt_quick],
)

qml_install_dir = mavernix_datadir / 'apps' / 'progress' / 'qml'
install_subdir('qml', install_dir: qml_install_dir, strip_directory: true)

progress_program = executable(
    'mavernix-progress',
    'main.cpp',
    dependencies: [progress_parts_dep],
    cpp_args: ['-DQML_DIRECTORY="' + (get_option('prefix') / qml_install_dir) + '"'],
    install: true,
    install_dir: mavernix_bindir,
)
