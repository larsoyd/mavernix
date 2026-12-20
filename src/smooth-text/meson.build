# Text drawn with Mavericks' smoothing, for window titles and toolkit labels.

smooth_text_needs = [dependency('pangocairo'), dependency('harfbuzz')]
smooth_text_library = static_library('smooth-text', 'glyph-raster.cpp', 'mask-paint.cpp', 'smooth-label.cpp',
    dependencies: smooth_text_needs,
    gnu_symbol_visibility: 'hidden',
    pic: true,
)
smooth_text = declare_dependency(link_with: smooth_text_library, include_directories: include_directories('.'),
    dependencies: smooth_text_needs)
