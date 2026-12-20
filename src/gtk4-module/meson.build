# Draws the labels a theme marks with smoothed text in GTK 4 programs.
# GTK 4 loads what lies in an immodules folder of its module path.

# Only GTK itself loads this, so it takes the toolkit from the program instead of naming it as a
# library it needs. Named, it changes the order libraries are let go when the program ends, and a
# graphics driver may then call into another that is already gone. Bound at load, a program that
# keeps its toolkit to itself is refused the module whole.
gtk4_label_module = shared_module('mavernix-smooth-labels', 'smooth-labels.c',
    dependencies: [dependency('gtk4').partial_dependency(compile_args: true, includes: true), smooth_text],
    include_directories: include_directories('../gtk-module'),
    link_args: ['-Wl,-z,now'],
    install: true,
    install_dir: mavernix_libdir / 'gtk-4.0/immodules',
)
