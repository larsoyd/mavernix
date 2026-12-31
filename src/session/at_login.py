"""Does what has to happen once when a session has come up.

    python at_login.py SHELL-SETTINGS.json

Run by the compositor once it is up. Tells on-demand services (D-Bus,
systemd) about the session's display and settings (after-session takes them
back later), opens KDE's wallet with the login, starts the bridge that moves
Wine programs' menu bars into the panel and the keeper of the user's icon
cache, starts the config's and the
user's autostart programs once the tray is up, places [desktop_files] place_once launchers once
per user, and lets the Theme Installer offer a new import of a look when this
version brings it something. Does nothing when nested in another desktop.
"""

import configparser
import json
import os
import shutil
import subprocess
import sys
import time

import compositor_call
from paths import LIBRARY_DIR
from steam_window_buttons import patch_every_steam, read_style, take_back_debugging

ENVIRONMENT_FOR_SERVICES = ["WAYLAND_DISPLAY", "DISPLAY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE"]

# a file manager started on demand needs these for its look and to open our apps
# after-session takes them back out, a desktop switch updates the look's names
SESSION_SETTINGS_FOR_SERVICES = ["DESKTOP_SHELL_SETTINGS", "XDG_CONFIG_DIRS", "XDG_DATA_DIRS", "DCONF_PROFILE",
                                 "XCURSOR_PATH", "GTK_THEME", "GTK3_MODULES", "GTK_PATH", "QT_STYLE_OVERRIDE",
                                 "QT_QPA_PLATFORMTHEME", "QT_WINDOW_SELECTION_VIEWS", "QT_QPA_SYSTEM_ICON_THEME",
                                 "XCURSOR_THEME", "XCURSOR_SIZE"]

# the session's own entries in lists other programs add to as well, by how each ends
OWN_MODULES = {"GTK3_MODULES": "/gtk-3.0/libmavernix-global-menu.so", "GTK_PATH": "/mavernix/gtk-4.0"}

# File managers that stay running as services between windows (Thunar's
# daemon, Nautilus): one started before the session keeps its look and finds
# none of the theme's icons. They come back on demand.
EARLY_FILE_MANAGER_SERVICES = ["thunar.service", "dbus-*-org.xfce.Thunar@*.service",
                               "dbus-*-org.gnome.Nautilus@*.service"]

# Sends the login to the wallet that KDE's PAM module started. Run here, not
# via dex, because programs started earlier would hit a still-closed wallet.
# Arch keeps it in /usr/lib, Fedora in /usr/libexec.
WALLET_LOGIN_HELPERS = ["/usr/lib/pam_kwallet_init", "/usr/libexec/pam_kwallet_init"]

# The autostart helper: dex on Arch, dex-autostart on Fedora.
DEX_NAMES = ["dex", "dex-autostart"]

# Says which imported looks a new import would bring something to.
THEME_IMPORT_BACKEND = LIBRARY_DIR / "theme-installer" / "import_theme.py"

TRAY_HOST_QUESTION = ["busctl", "--user", "get-property", "org.kde.StatusNotifierWatcher",
                      "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                      "IsStatusNotifierHostRegistered"]
TRAY_HOST_SECONDS = 10
# x11 programs read the primary screen once, at start, and keep it
X11_PRIMARY_SECONDS = 5

# login items ticked Hide in Settings open with their first window minimized
HIDE_AT_LOGIN_KEY = "X-Mavernix-HideAtLogin"
HIDE_AT_LOGIN_SECONDS = 60
# what the settings app, through GLib, reads as true
GLIB_TRUE = ("true", "1")

PORTAL_SERVICE = "xdg-desktop-portal.service"
PORTAL_HELPERS = ["xdg-desktop-portal-gtk.service", "xdg-desktop-portal-wlr.service"]
# kept out of the restart, it comes back on demand with this login's folders
FILE_DIALOG_PORTAL = "plasma-xdg-desktop-portal-kde.service"

def say(message):
    print(f"at_login: {message}", file=sys.stderr)


def hand_login_to_wallet():
    if not os.environ.get("PAM_KWALLET5_LOGIN"):
        return
    helper = next((path for path in WALLET_LOGIN_HELPERS if os.access(path, os.X_OK)), None)
    if helper is None:
        say("the login screen opened KDE's wallet socket, but pam_kwallet_init is missing; "
            "the wallet will ask for the password")
        return
    result = subprocess.run([helper], capture_output=True, text=True)
    if result.returncode != 0:
        say(f"could not hand the login to KDE's wallet: {result.stderr.strip()}")


def services_environment():
    """systemd's user environment as a dict; empty without a user manager."""
    result = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True)
    if result.returncode != 0:
        return {}
    environment = {}
    for line in result.stdout.splitlines():
        name, _, value = line.partition("=")
        environment[name] = value
    return environment


def arrange_taking_settings_back(config, state_dir):
    """Starts after-session with the values the services had before. With
    [session] note_session_ends, it also hands the end of the session's logs
    to the journal once the session is over."""
    before = services_environment()
    settings = []
    for name in SESSION_SETTINGS_FOR_SERVICES:
        # A value naming our state folder or toolkit theme is left over from
        # a crashed session.
        value = before.get(name)
        if name in OWN_MODULES and value is not None:
            value = ":".join(entry for entry in value.split(":") if not entry.endswith(OWN_MODULES[name])) or None
        if value is None or "/mavernix/" in value or value == "DesktopTheme":
            settings.append(name)
        else:
            settings.append(f"{name}={value}")
    compositor = os.environ.get("DESKTOP_SESSION_PID")
    if not compositor:
        say("DESKTOP_SESSION_PID is not set; this session's settings will stay with the services after it")
        return False
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "after-session")
    logs = []
    if config.get("session", {}).get("note_session_ends", True):
        logs = [f"--setenv=DESKTOP_STATE_DIR={state_dir}"]
    result = subprocess.run(
        ["systemd-run", "--user", "--collect", "--quiet",
         "--unit", f"mavernix-after-{compositor}",
         "--description", "Takes the desktop session's settings back out after it",
         *logs, script, compositor] + settings,
        capture_output=True, text=True)
    if result.returncode != 0:
        say(f"could not arrange taking this session's settings back out: {result.stderr.strip()}")
        return False
    return True


def tell_services(config, state_dir):
    names = [name for name in ENVIRONMENT_FOR_SERVICES if name in os.environ]
    if shutil.which("dbus-update-activation-environment") is None:
        say("dbus-update-activation-environment is not installed; services started on demand "
            "will not find this session's display")
        return
    command = ["dbus-update-activation-environment"]
    # The session's settings go out only where they can be taken back:
    # through systemd.
    runtime_directory = os.environ.get("XDG_RUNTIME_DIR", "")
    if os.path.exists(os.path.join(runtime_directory, "systemd", "private")):
        command.append("--systemd")
        if arrange_taking_settings_back(config, state_dir):
            names += [name for name in SESSION_SETTINGS_FOR_SERVICES if name in os.environ]
    result = subprocess.run(command + names, capture_output=True, text=True)
    if result.returncode != 0:
        say(f"could not tell services about the session: {result.stderr.strip()}")
        return
    if "--systemd" in command:
        restart_early_portals()
        stop_early_kde_service()
        stop_early_file_managers()


def restart_early_portals():
    """Restarts portal services that came up before the environment was set.

    A portal activated early keeps an environment without WAYLAND_DISPLAY or
    XDG_CURRENT_DESKTOP, so it offers no ScreenCast, and the GTK helper hits
    systemd's start limit.
    """
    subprocess.run(["systemctl", "--user", "stop", FILE_DIALOG_PORTAL], capture_output=True)
    # try-restart touches only running services, starting nothing unasked.
    subprocess.run(["systemctl", "--user", "reset-failed"] + PORTAL_HELPERS,
                   capture_output=True)
    result = subprocess.run(["systemctl", "--user", "try-restart", PORTAL_SERVICE] + PORTAL_HELPERS,
                            capture_output=True, text=True)
    if result.returncode != 0:
        say(f"could not restart the portal services: {result.stderr.strip()}")


def stop_early_kde_service():
    """Stops a kded6 started before the environment was set, so it would
    miss the session's module settings. It is D-Bus activated and comes back on demand.
    """
    subprocess.run(["systemctl", "--user", "stop", "dbus-*-org.kde.kded6@*.service"],
                   capture_output=True)


def stop_early_file_managers():
    """Stops file managers kept running from before the session (see
    EARLY_FILE_MANAGER_SERVICES). At login none has a window of this session."""
    subprocess.run(["systemctl", "--user", "stop"] + EARLY_FILE_MANAGER_SERVICES, capture_output=True)


def start(command):
    """Starts a program on its own, not waiting for it."""
    subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)


def start_listed_programs(config):
    for command in config.get("session", {}).get("autostart", []):
        if shutil.which(command[0]) is None:
            # Not an error: not every machine has every listed program.
            say(f"not starting {command[0]}: it is not installed")
            continue
        start(command)


def start_xsettings(settings_path):
    if os.environ.get("DISPLAY") and shutil.which("xsettingsd"):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_xsettings.py")
        config = os.path.join(os.path.dirname(os.path.abspath(settings_path)), "xsettingsd.conf")
        if os.path.isfile(config):
            start([sys.executable, script, config])


def start_wine_menu():
    """Moves the menu bars of Windows programs under Wine into the desktop's menu bar."""
    if os.environ.get("MAVERNIX_GLOBAL_MENU") == "0":
        return
    bridge = LIBRARY_DIR / "wine-menu" / "mavernix-wine-menu"
    if not os.access(bridge, os.X_OK):
        say(f"not moving wine menu bars: {bridge} is missing")
        return
    start([str(bridge)])


def start_steam_unread():
    """Shows on Steam's dock icon how many chats have unread messages."""
    helper = LIBRARY_DIR / "steam-unread" / "mavernix-steam-unread"
    if not os.access(helper, os.X_OK):
        say(f"not counting Steam's unread chats: {helper} is missing")
        return
    start([str(helper)])


def start_icon_cache_keeper():
    """Keeps the cache of the icons programs install for the user valid while the session runs."""
    start([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "keep_icon_cache.py")])


def start_wine_entries_keeper():
    """Takes the menu entries and file handlers of deleted Wine prefixes away while the session runs."""
    start([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "keep_wine_entries.py")])


def set_up_steam_buttons(config, settings_path):
    """Steam's window buttons in the theme's look, patched in before Steam can start."""
    here = os.path.dirname(os.path.abspath(__file__))
    style = os.path.join(os.path.dirname(os.path.abspath(settings_path)),
                         "app-theme", "share", "themes", "DesktopTheme", "steam", "window-buttons.css")
    wanted = (config.get("steam", {}).get("window_buttons") is True
              and config.get("gtk", {}).get("use_theme", True)
              and os.path.isfile(style))
    try:
        take_back_debugging()
        patch_every_steam(read_style(style) if wanted else None, {})
    except OSError as error:
        say(f"could not patch Steam, its window buttons stay as they are: {error}")
        return
    if wanted:
        start([sys.executable, os.path.join(here, "steam_window_buttons.py"), style])


def tray_host_is_up():
    try:
        result = subprocess.run(TRAY_HOST_QUESTION, capture_output=True, text=True, timeout=1)
    except subprocess.TimeoutExpired:
        return False
    return result.stdout.strip() == "b true"


def wait_for_tray(config):
    # electron asks for a tray once, a program started first has no icon all session
    wanted = any("tray" in places for places in config.get("panel", {}).values()
                 if isinstance(places, list))
    if not wanted or shutil.which("busctl") is None:
        return
    start_time = time.monotonic()
    while not tray_host_is_up():
        waited = time.monotonic() - start_time
        if waited >= TRAY_HOST_SECONDS:
            say(f"tray_host result=timeout waited_s={waited:.1f}, starting the user's programs anyway")
            return
        time.sleep(0.05)
    say(f"tray_host result=up waited_s={time.monotonic() - start_time:.2f}")


def x11_primary_name():
    try:
        answer = compositor_call.call("x11-settings/primary", {})
    except (OSError, ValueError):
        return ""
    return answer.get("name") or ""


def wait_for_x11_primary(config):
    if not os.environ.get("DISPLAY") or config.get("display", {}).get("x11_primary", True) is False:
        return
    start_time = time.monotonic()
    while not (name := x11_primary_name()):
        waited = time.monotonic() - start_time
        if waited >= X11_PRIMARY_SECONDS:
            say(f"x11_primary result=timeout waited_s={waited:.1f}, starting programs anyway")
            return
        time.sleep(0.05)
    say(f"x11_primary result=set name={name} waited_s={time.monotonic() - start_time:.2f}")


def autostart_folders():
    """The folders dex reads, the user's first."""
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    system = (os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":")
    return [os.path.join(folder, "autostart") for folder in [config_home] + system if folder]


def programs_to_hide():
    """The ids of each login item ticked Hide: its entry name and window class.
    An entry in an earlier folder takes the place of one of the same name."""
    seen = set()
    programs = []
    for folder in autostart_folders():
        try:
            names = sorted(name for name in os.listdir(folder) if name.endswith(".desktop"))
        except OSError:
            continue
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            entry = configparser.ConfigParser(interpolation=None, strict=False)
            entry.optionxform = str
            try:
                entry.read(os.path.join(folder, name), encoding="utf-8")
                fields = entry["Desktop Entry"]
            except (configparser.Error, UnicodeDecodeError, KeyError):
                continue
            if fields.get("Hidden") in GLIB_TRUE or fields.get(HIDE_AT_LOGIN_KEY) not in GLIB_TRUE:
                continue
            ids = [name[:-len(".desktop")], fields.get("StartupWMClass", "")]
            programs.append([part for index, part in enumerate(ids) if part and part not in ids[:index]])
    return sorted(programs)


def tell_compositor_to_hide():
    programs = programs_to_hide()
    if not programs:
        return
    names = ",".join(ids[0] for ids in programs)
    try:
        answer = compositor_call.call("hide-at-login/expect", {"programs": programs, "seconds": HIDE_AT_LOGIN_SECONDS})
    except (OSError, ValueError) as error:
        say(f"hide_at_login result=failed programs={names} reason={error}")
        return
    if "error" in answer:
        say(f"hide_at_login result=failed programs={names} reason={answer['error']}")
        return
    say(f"hide_at_login result=ok programs={names} waiting={answer.get('waiting')}")


def start_users_programs():
    dex = next((name for name in DEX_NAMES if shutil.which(name)), None)
    if dex is None:
        say("dex is not installed, so the programs in ~/.config/autostart are not started "
            "(install dex; on Arch: sudo pacman -S --needed dex)")
        return
    tell_compositor_to_hide()
    # Honours OnlyShowIn/NotShowIn.
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    start([dex, "--autostart", "--environment", desktop])


def placed_launchers_path():
    """Lists the launchers placed on the user's desktop so far."""
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(config_home, "mavernix", "placed-on-desktop")


def place_launchers_once(config, settings_path):
    """Copies each [desktop_files] place_once entry to the desktop, once ever."""
    wished = config.get("desktop_files", {}).get("place_once", [])
    if not wished:
        return
    record = placed_launchers_path()
    try:
        with open(record) as file:
            placed = set(file.read().split())
    except FileNotFoundError:
        placed = set()

    desktop = os.path.expanduser(config.get("desktop_files", {}).get("folder", "~/Desktop"))
    # The session writes its programs' entries beside the settings file.
    entries = os.path.join(os.path.dirname(settings_path), "share", "applications")
    for program in wished:
        if program in placed:
            continue
        entry = os.path.join(entries, f"{program}.desktop")
        if not os.path.isfile(entry):
            say(f"no desktop entry for {program}, so no launcher is put on the desktop")
            continue
        name = program
        with open(entry) as file:
            for line in file:
                if line.startswith("Name="):
                    name = line[len("Name="):].strip()
                    break
        os.makedirs(desktop, exist_ok=True)
        launcher = os.path.join(desktop, f"{name}.desktop")
        shutil.copyfile(entry, launcher)
        # Executable, so the desktop treats it as a trusted launcher.
        os.chmod(launcher, 0o755)
        placed.add(program)
        say(f"put a launcher for {program} on the desktop")

    os.makedirs(os.path.dirname(record), exist_ok=True)
    with open(record, "w") as file:
        file.write("\n".join(sorted(placed)) + "\n")


def offer_new_theme_imports():
    """Opens the Theme Installer's list of what a new import would bring,
    when an imported look is older than this version and the user has not
    put that off. The Theme Installer itself shows it, so it can import."""
    if not THEME_IMPORT_BACKEND.is_file():
        return
    result = subprocess.run([sys.executable, str(THEME_IMPORT_BACKEND), "news"], capture_output=True, text=True)
    if result.returncode != 0:
        say(f"could not ask the Theme Installer what is new: {result.stderr.strip()}")
        return
    try:
        looks = json.loads(result.stdout)
    except ValueError:
        say(f"the Theme Installer's answer about what is new was not JSON: {result.stdout.strip()}")
        return
    if not looks:
        return
    if shutil.which("mavernix-theme-installer") is None:
        say("a new import of a look would bring something, but mavernix-theme-installer is not on the PATH")
        return
    start(["mavernix-theme-installer", "--whats-new"])


def let_shell_start(state_dir):
    # run-shell waits for this compositor's pid here, so the shell reaches no service started too early
    try:
        with open(os.path.join(state_dir, "services-told"), "w") as file:
            file.write(os.environ.get("DESKTOP_SESSION_PID", ""))
    except OSError as problem:
        say(f"could not let the shell start: {problem}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    state_dir = os.path.dirname(os.path.abspath(sys.argv[1]))
    if os.environ.get("DESKTOP_NESTED"):
        say("this desktop runs inside another one; leaving services and login programs alone")
        let_shell_start(state_dir)
        return

    with open(sys.argv[1]) as file:
        config = json.load(file)["config"]

    place_launchers_once(config, sys.argv[1])

    # the wallet asks for the desktop portal once it has the login, and the portal needs the display
    tell_services(config, state_dir)
    hand_login_to_wallet()
    let_shell_start(state_dir)
    wait_for_x11_primary(config)
    start_xsettings(sys.argv[1])
    start_icon_cache_keeper()
    start_wine_entries_keeper()
    start_wine_menu()
    start_steam_unread()
    set_up_steam_buttons(config, sys.argv[1])
    start_listed_programs(config)
    if config.get("session", {}).get("users_autostart", True):
        wait_for_tray(config)
        start_users_programs()
    offer_new_theme_imports()


if __name__ == "__main__":
    main()
