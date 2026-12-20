#!/usr/bin/env bash

menu_module="$library_dir/gtk-3.0/libmavernix-global-menu.so"
if [[ ${MAVERNIX_GLOBAL_MENU:-1} != 0 && -f $menu_module ]]; then
    case ":${GTK3_MODULES:-}:${GTK_MODULES:-}:" in
        *appmenu-gtk-module*|*unity-gtk-module*) ;;
        *":$menu_module:"*) ;;
        *) export GTK3_MODULES="${GTK3_MODULES:+$GTK3_MODULES:}$menu_module" ;;
    esac
fi
# gtk 4 loads what lies in the immodules folder of each folder named here
label_modules="$library_dir/gtk-4.0"
if [[ ${MAVERNIX_SMOOTH_LABELS:-1} != 0 && -d $label_modules/immodules ]]; then
    case ":${GTK_PATH:-}:" in
        *":$label_modules:"*) ;;
        *) export GTK_PATH="${GTK_PATH:+$GTK_PATH:}$label_modules" ;;
    esac
fi
unset menu_module label_modules
