"""Builds an icon theme for the Sea Lion theme from the installer's own icons.

Run it after make_theme.py:

    python make_icons.py WORK OUTPUT/sea-lion

WORK is the folder holding the unpacked installer under root/ and the decoded
shared artwork under artwork/sartfile. The icons that have a freedesktop.org
name, and every program's and System Preferences pane's under its bundle
identifier, are converted from .icns and written as an icon theme into
OUTPUT/share/icons/SeaLion/. So are toolbar icons from AppKit's template
pictures, folders with the emblems in folder-emblems/ engraved as Mavericks
engraves its own, and links giving every other file type of shared-mime-info
the nearest of those; other names fall back to INHERITS.
"""

import argparse
import base64
import io
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageMath

import make_theme

import carfile

ICON_THEME_NAME = "SeaLion"

# Fallback themes, in order. Every application installs its icon into "hicolor".
INHERITS = ["breeze", "Adwaita", "hicolor"]
# lets kde's programs recolour drawings by the row they are on
FOLLOWS_COLOURS = "FollowsColorScheme=true"

SYSTEM_ICONS = "System/Library/CoreServices/CoreTypes.bundle/Contents/Resources"

# Linux icon name -> (context, source). The context decides the sub-folder.
# The source is an .icns file in SYSTEM_ICONS, an .icns path from the top of
# the image (it has a "/"), or a program's or System Preferences pane's
# bundle, whose Info.plist names its icon.
ICONS = {
    "folder": ("places", "GenericFolderIcon.icns"),
    "folder-open": ("places", "OpenFolderIcon.icns"),
    "folder-applications": ("places", "ApplicationsFolderIcon.icns"),
    "folder-utilities": ("places", "UtilitiesFolder.icns"),
    "user-home": ("places", "HomeFolderIcon.icns"),
    "user-desktop": ("places", "DesktopFolderIcon.icns"),
    "folder-documents": ("places", "DocumentsFolderIcon.icns"),
    "folder-download": ("places", "DownloadsFolder.icns"),
    "folder-music": ("places", "MusicFolderIcon.icns"),
    "folder-pictures": ("places", "PicturesFolderIcon.icns"),
    "folder-videos": ("places", "MovieFolderIcon.icns"),
    "folder-publicshare": ("places", "PublicFolderIcon.icns"),
    "folder-saved-search": ("places", "SmartFolderIcon.icns"),
    "folder-remote": ("places", "GenericFileServerIcon.icns"),
    "network-workgroup": ("places", "GenericNetworkIcon.icns"),
    "network-server": ("places", "GenericFileServerIcon.icns"),
    "user-trash": ("places", "TrashIcon.icns"),
    "user-trash-full": ("places", "FullTrashIcon.icns"),

    # GTK programs ask for side-bar icons under "-symbolic" names.
    "user-home-symbolic": ("places", "SidebarHomeFolder.icns"),
    "user-desktop-symbolic": ("places", "SidebarDesktopFolder.icns"),
    "folder-symbolic": ("places", "SidebarGenericFolder.icns"),
    "folder-documents-symbolic": ("places", "SidebarDocumentsFolder.icns"),
    "folder-download-symbolic": ("places", "SidebarDownloadsFolder.icns"),
    "folder-downloads-symbolic": ("places", "SidebarDownloadsFolder.icns"),
    "folder-music-symbolic": ("places", "SidebarMusicFolder.icns"),
    "folder-pictures-symbolic": ("places", "SidebarPicturesFolder.icns"),
    "folder-videos-symbolic": ("places", "SidebarMoviesFolder.icns"),
    "folder-saved-search-symbolic": ("places", "SidebarSmartFolder.icns"),
    "network-workgroup-symbolic": ("places", "SidebarNetwork.icns"),
    "document-open-recent-symbolic": ("places", "SidebarRecents.icns"),
    "drive-harddisk-symbolic": ("devices", "SidebarInternalDisk.icns"),
    "drive-removable-media-symbolic": ("devices", "SidebarRemovableDisk.icns"),
    "media-optical-symbolic": ("devices", "SidebarOpticalDisk.icns"),
    "computer-symbolic": ("devices", "SidebarLaptop.icns"),

    "computer": ("devices", "com.apple.macbookpro-15-unibody.icns"),
    "video-display": ("devices", "com.apple.led-cinema-display-27.icns"),
    "media-optical": ("devices", "CDAudioVolumeIcon.icns"),
    "drive-removable-media": ("devices", "GenericAirDiskIcon.icns"),

    "text-x-generic": ("mimetypes", "GenericDocumentIcon.icns"),
    "application-octet-stream": ("mimetypes", "GenericDocumentIcon.icns"),
    "application-x-zerosize": ("mimetypes", "GenericDocumentIcon.icns"),
    # The installer has no general set of document icons; each program brings its own.
    "text-plain": ("mimetypes", "Applications/TextEdit.app/Contents/Resources/txt.icns"),
    "text-rtf": ("mimetypes", "Applications/TextEdit.app/Contents/Resources/rtf.icns"),
    "application-rtf": ("mimetypes", "Applications/TextEdit.app/Contents/Resources/rtf.icns"),
    "x-office-document": ("mimetypes", "Applications/TextEdit.app/Contents/Resources/rtf.icns"),
    "application-pdf": ("mimetypes", "Applications/Preview.app/Contents/Resources/pdf.icns"),
    "application-postscript": ("mimetypes", "Applications/Preview.app/Contents/Resources/ps.icns"),
    "image-x-generic": ("mimetypes", "Applications/Preview.app/Contents/Resources/jpeg.icns"),
    "image-jpeg": ("mimetypes", "Applications/Preview.app/Contents/Resources/jpeg.icns"),
    "image-png": ("mimetypes", "Applications/Preview.app/Contents/Resources/png.icns"),
    "image-gif": ("mimetypes", "Applications/Preview.app/Contents/Resources/gif.icns"),
    "image-tiff": ("mimetypes", "Applications/Preview.app/Contents/Resources/tiff.icns"),
    "image-bmp": ("mimetypes", "Applications/Preview.app/Contents/Resources/bmp.icns"),
    "image-x-icon": ("mimetypes", "Applications/Preview.app/Contents/Resources/ico.icns"),
    "image-vnd.adobe.photoshop": ("mimetypes", "Applications/Preview.app/Contents/Resources/psd.icns"),
    "video-x-generic": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/Movie.icns"),
    "video-mp4": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/MPEG-4.icns"),
    "video-mpeg": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/MPEG.icns"),
    "video-quicktime": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/QuickTime Movie.icns"),
    "video-x-msvideo": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/AVI.icns"),
    "audio-x-generic": ("mimetypes", "Applications/QuickTime Player.app/Contents/Resources/Audio.icns"),
    "audio-mpeg": ("mimetypes", "Applications/iTunes.app/Contents/Resources/iTunes-mp3.icns"),
    "audio-x-wav": ("mimetypes", "Applications/iTunes.app/Contents/Resources/iTunes-wav.icns"),
    "audio-x-aiff": ("mimetypes", "Applications/iTunes.app/Contents/Resources/iTunes-aiff.icns"),
    "audio-mp4": ("mimetypes", "Applications/iTunes.app/Contents/Resources/iTunes-mpeg4.icns"),
    "audio-x-mpegurl": ("mimetypes", "Applications/iTunes.app/Contents/Resources/iTunes-playlist.icns"),
    "package-x-generic": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah.icns"),
    "application-zip": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-zip.icns"),
    "application-x-tar": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-tar.icns"),
    "application-x-compressed-tar": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-tgz.icns"),
    "application-gzip": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-gz.icns"),
    "application-x-bzip": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-bz2.icns"),
    "application-x-bzip-compressed-tar": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-tbz2.icns"),
    "application-x-cpio": ("mimetypes", "System/Library/CoreServices/Archive Utility.app/Contents/Resources/bah-cpio.icns"),
    "font-ttf": ("mimetypes", "Applications/Font Book.app/Contents/Resources/ttf.icns"),
    "font-otf": ("mimetypes", "Applications/Font Book.app/Contents/Resources/otf.icns"),
    "font-collection": ("mimetypes", "Applications/Font Book.app/Contents/Resources/ttc.icns"),
    "text-calendar": ("mimetypes", "Applications/Calendar.app/Contents/Resources/ics.icns"),
    "text-x-log": ("mimetypes", "Applications/Utilities/Console.app/Contents/Resources/LogFile.icns"),
    "application-x-shellscript": ("mimetypes", "Applications/Utilities/Terminal.app/Contents/Resources/command_icon.icns"),
    "text-x-script": ("mimetypes", "Applications/Utilities/Terminal.app/Contents/Resources/command_icon.icns"),
    "application-x-raw-disk-image": ("mimetypes", "System/Library/CoreServices/DiskImageMounter.app/Contents/Resources/diskcopy-doc.icns"),
    "application-x-cd-image": ("mimetypes", "System/Library/CoreServices/DiskImageMounter.app/Contents/Resources/diskcopy-doc.icns"),
    "message-rfc822": ("mimetypes", "Applications/Mail.app/Contents/Resources/document.icns"),
    "application-x-executable": ("mimetypes", "ExecutableBinaryIcon.icns"),
    "font-x-generic": ("mimetypes", "GenericFontIcon.icns"),
    "text-html": ("mimetypes", "Applications/TextEdit.app/Contents/Resources/html.icns"),
    "text-vcard": ("mimetypes", "VCard.icns"),
    "unknown": ("mimetypes", "UnknownFSObjectIcon.icns"),
    "application-x-desktop": ("mimetypes", "GenericApplicationIcon.icns"),
    "application-x-sharedlib": ("mimetypes", "ExecutableBinaryIcon.icns"),
    "application-vnd.debian.binary-package": ("mimetypes", "System/Library/CoreServices/Installer.app/Contents/Resources/package.icns"),
    "application-x-rpm": ("mimetypes", "System/Library/CoreServices/Installer.app/Contents/Resources/package.icns"),

    "dialog-warning": ("status", "AlertCautionIcon.icns"),
    "emblem-important": ("emblems", "AlertCautionIcon.icns"),
    "emblem-warning": ("emblems", "AlertCautionIcon.icns"),
    "stock_folder": ("places", "GenericFolderIcon.icns"),
    "desktop": ("places", "DesktopFolderIcon.icns"),
    "dialog-information": ("status", "AlertNoteIcon.icns"),
    "dialog-error": ("status", "AlertStopIcon.icns"),
    "dialog-question": ("status", "GenericQuestionMarkIcon.icns"),
    # laid over a whole link icon, so not named like kde's small corner emblems
    "emblem-alias-badge": ("emblems", "AliasBadgeIcon.icns"),

    # The apps of the App Store's mavernix-apps, by the names their desktop
    # entries ask for, wear the programs they stand in for.
    "mavernix-textedit": ("apps", "Applications/TextEdit.app"),
    "mavernix-activity-monitor": ("apps", "Applications/Utilities/Activity Monitor.app"),
    "mavernix-font-book": ("apps", "Applications/Font Book.app"),
    "mavernix-stickies": ("apps", "Applications/Stickies.app"),
    "mavernix-notes": ("apps", "Applications/Notes.app"),
    "mavernix-ical": ("apps", "Applications/Calendar.app"),
    "mavernix-mail": ("apps", "Applications/Mail.app"),
    "mavernix-terminal": ("apps", "Applications/Utilities/Terminal.app"),
    "mavernix-quicktime": ("apps", "Applications/QuickTime Player.app"),
    "mavernix-preview": ("apps", "Applications/Preview.app"),

    "system-file-manager": ("apps", "System/Library/CoreServices/Finder.app"),
    "utilities-terminal": ("apps", "Applications/Utilities/Terminal.app"),
    "accessories-calculator": ("apps", "Applications/Calculator.app"),
    "accessories-text-editor": ("apps", "Applications/TextEdit.app"),
    "accessories-dictionary": ("apps", "Applications/Dictionary.app"),
    "preferences-system": ("apps", "Applications/System Preferences.app"),
    "preferences-desktop": ("apps", "Applications/System Preferences.app"),
    "preferences-dock": ("apps", "System/Library/PreferencePanes/Dock.prefPane/Contents/Resources/Dock.icns"),
    "preferences-desktop-theme": ("apps", "System/Library/PreferencePanes/Appearance.prefPane/Contents/Resources/General.icns"),
    "preferences-desktop-wallpaper": ("apps", "System/Library/PreferencePanes/DesktopScreenEffectsPref.prefPane/Contents/Resources/DesktopScreenEffectsPref.icns"),
    "preferences-desktop-sound": ("apps", "System/Library/PreferencePanes/Sound.prefPane/Contents/Resources/SoundPref.icns"),
    "input-touchpad": ("devices", "System/Library/PreferencePanes/Trackpad.prefPane/Contents/Resources/Trackpad.icns"),
    "preferences-desktop-display": ("apps", "System/Library/PreferencePanes/Displays.prefPane/Contents/Resources/Displays.icns"),
    "preferences-system-power-management": ("apps", "System/Library/PreferencePanes/EnergySaver.prefPane/Contents/Resources/EnergySaver.icns"),
    "preferences-desktop-virtual": ("apps", "System/Library/PreferencePanes/Expose.prefPane/Contents/Resources/MissionControlPrefPane.icns"),
    "preferences-system-bluetooth": ("apps", "System/Library/PreferencePanes/Bluetooth.prefPane/Contents/Resources/NewBluetoothLogo.icns"),
    "bluetooth": ("apps", "System/Library/PreferencePanes/Bluetooth.prefPane/Contents/Resources/NewBluetoothLogo.icns"),
    "web-browser": ("apps", "Applications/Safari.app"),
    "internet-mail": ("apps", "Applications/Mail.app"),
    "office-calendar": ("apps", "Applications/Calendar.app"),
    "multimedia-audio-player": ("apps", "Applications/iTunes.app"),
    "office-address-book": ("apps", "Applications/Contacts.app"),
    "utilities-system-monitor": ("apps", "Applications/Utilities/Activity Monitor.app"),
    "system-software-install": ("apps", "Applications/App Store.app"),
    "help-browser": ("apps", "HelpIcon.icns"),
    "system-help": ("apps", "HelpIcon.icns"),
    "applications-other": ("apps", "GenericApplicationIcon.icns"),
    "system-software-update": ("apps", "System/Library/CoreServices/Software Update.app"),
    "utilities-log-viewer": ("apps", "Applications/Utilities/Console.app"),
    "applets-screenshooter": ("apps", "Applications/Utilities/Grab.app"),
    "preferences-desktop-font": ("apps", "Applications/Font Book.app"),
    "preferences-desktop-font-installer": ("apps", "Applications/Font Book.app"),
    "preferences-desktop-color": ("apps", "Applications/Utilities/ColorSync Utility.app"),
    "preferences-desktop-notification": ("apps", "Notifications.icns"),

    # The other System Preferences panes, for the panes of Settings and of
    # other desktops' settings programs.
    "input-keyboard": ("devices", "System/Library/PreferencePanes/Keyboard.prefPane"),
    "preferences-desktop-keyboard": ("apps", "System/Library/PreferencePanes/Keyboard.prefPane"),
    "input-mouse": ("devices", "System/Library/PreferencePanes/Mouse.prefPane"),
    "preferences-desktop-peripherals": ("apps", "System/Library/PreferencePanes/Mouse.prefPane"),
    "input-trackball": ("devices", "System/Library/PreferencePanes/Mouse.prefPane"),
    "input-tablet": ("devices", "System/Library/PreferencePanes/Trackpad.prefPane/Contents/Resources/Trackpad.icns"),
    "input-dialpad": ("devices", "System/Library/PreferencePanes/Keyboard.prefPane"),
    "input-headset": ("devices", "System/Library/PreferencePanes/Sound.prefPane/Contents/Resources/SoundPref.icns"),
    "audio-headset": ("devices", "System/Library/PreferencePanes/Sound.prefPane/Contents/Resources/SoundPref.icns"),
    "audio-headphones": ("devices", "System/Library/PreferencePanes/Sound.prefPane/Contents/Resources/SoundPref.icns"),
    "preferences-system-network": ("apps", "System/Library/PreferencePanes/Network.prefPane"),
    "preferences-system-users": ("apps", "System/Library/PreferencePanes/Accounts.prefPane"),
    "system-users": ("apps", "System/Library/PreferencePanes/Accounts.prefPane"),
    # Login items are among a user's settings on OS X.
    "preferences-system-startup": ("apps", "System/Library/PreferencePanes/Accounts.prefPane"),
    "preferences-system-login": ("apps", "System/Library/PreferencePanes/Accounts.prefPane"),
    "preferences-system-time": ("apps", "System/Library/PreferencePanes/DateAndTime.prefPane"),
    "preferences-desktop-locale": ("apps", "System/Library/PreferencePanes/Localization.prefPane"),
    "preferences-desktop-accessibility": ("apps", "System/Library/PreferencePanes/UniversalAccessPref.prefPane"),
    "preferences-desktop-screensaver": ("apps", "System/Library/PreferencePanes/DesktopScreenEffectsPref.prefPane"),
    "preferences-system-privacy": ("apps", "System/Library/PreferencePanes/Security.prefPane"),
    "preferences-system-sharing": ("apps", "System/Library/PreferencePanes/SharingPref.prefPane"),
    "preferences-system-search": ("apps", "System/Library/PreferencePanes/Spotlight.prefPane"),
    "preferences-devices-printer": ("apps", "System/Library/PreferencePanes/PrintAndScan.prefPane"),
    "printer": ("devices", "System/Library/CoreServices/AddPrinter.app"),

    "phone": ("devices", "com.apple.iphone-4-black.icns"),
    "smartphone": ("devices", "com.apple.iphone-4-black.icns"),
    "multimedia-player": ("devices", "com.apple.ipod-touch-4-black.icns"),
    "avatar-default": ("status", "UserIcon.icns"),
    "user-identity": ("status", "UserIcon.icns"),
    "folder-development": ("places", "DeveloperFolderIcon.icns"),
    "inode-directory": ("mimetypes", "GenericFolderIcon.icns"),
    "text-x-generic-template": ("mimetypes", "GenericStationeryIcon.icns"),
    "text-x-vcard": ("mimetypes", "VCard.icns"),
    "application-vnd.iccprofile": ("mimetypes", "ColorSyncProfileIcon.icns"),
    "application-x-apple-diskimage": ("mimetypes", "System/Library/CoreServices/DiskImageMounter.app/Contents/Resources/diskcopy-doc.icns"),

    # Single applications, by the Icon= name in their desktop entry.
    "org.kde.dolphin": ("apps", "System/Library/CoreServices/Finder.app"),
    "system-file-manager-symbolic": ("apps", "System/Library/CoreServices/Finder.app"),
    "org.gnome.Nautilus": ("apps", "System/Library/CoreServices/Finder.app"),
    "foot": ("apps", "Applications/Utilities/Terminal.app"),
    "org.kde.konsole": ("apps", "Applications/Utilities/Terminal.app"),
    "featherpad": ("apps", "Applications/TextEdit.app"),
    "knotes": ("apps", "Applications/Notes.app"),
    "kamoso": ("apps", "Applications/Photo Booth.app"),
    "org.kde.kate": ("apps", "Applications/TextEdit.app"),
    "galculator": ("apps", "Applications/Calculator.app"),
    "org.kde.kcalc": ("apps", "Applications/Calculator.app"),
    "firefox": ("apps", "Applications/Safari.app"),
    "view-app-grid": ("apps", "Applications/Launchpad.app"),
    "org.kde.okular": ("apps", "Applications/Preview.app"),
    "org.kde.gwenview": ("apps", "Applications/Preview.app"),
    "nemo": ("apps", "System/Library/CoreServices/Finder.app"),
    "thunar": ("apps", "System/Library/CoreServices/Finder.app"),
    "org.xfce.thunar": ("apps", "System/Library/CoreServices/Finder.app"),
    "org.gnome.Console": ("apps", "Applications/Utilities/Terminal.app"),
    "org.gnome.Terminal": ("apps", "Applications/Utilities/Terminal.app"),
    "org.xfce.terminal": ("apps", "Applications/Utilities/Terminal.app"),
    "kitty": ("apps", "Applications/Utilities/Terminal.app"),
    "Alacritty": ("apps", "Applications/Utilities/Terminal.app"),
    "com.mitchellh.ghostty": ("apps", "Applications/Utilities/Terminal.app"),
    "kate": ("apps", "Applications/TextEdit.app"),
    "kwrite": ("apps", "Applications/TextEdit.app"),
    "org.gnome.TextEditor": ("apps", "Applications/TextEdit.app"),
    "org.gnome.gedit": ("apps", "Applications/TextEdit.app"),
    "org.xfce.mousepad": ("apps", "Applications/TextEdit.app"),
    "org.gnome.Calculator": ("apps", "Applications/Calculator.app"),
    "qalculate": ("apps", "Applications/Calculator.app"),
    "chromium": ("apps", "Applications/Safari.app"),
    "org.mozilla.firefox": ("apps", "Applications/Safari.app"),
    "org.gnome.Epiphany": ("apps", "Applications/Safari.app"),
    "org.kde.falkon": ("apps", "Applications/Safari.app"),
    "thunderbird": ("apps", "Applications/Mail.app"),
    "org.mozilla.Thunderbird": ("apps", "Applications/Mail.app"),
    "org.kde.kmail2": ("apps", "Applications/Mail.app"),
    "org.gnome.Evolution": ("apps", "Applications/Mail.app"),
    "org.gnome.Geary": ("apps", "Applications/Mail.app"),
    "org.gnome.Calendar": ("apps", "Applications/Calendar.app"),
    "korganizer": ("apps", "Applications/Calendar.app"),
    "org.gnome.Contacts": ("apps", "Applications/Contacts.app"),
    "kaddressbook": ("apps", "Applications/Contacts.app"),
    "elisa": ("apps", "Applications/iTunes.app"),
    "org.kde.elisa": ("apps", "Applications/iTunes.app"),
    "rhythmbox": ("apps", "Applications/iTunes.app"),
    "org.gnome.Rhythmbox3": ("apps", "Applications/iTunes.app"),
    "strawberry": ("apps", "Applications/iTunes.app"),
    "bandstand": ("apps", "Applications/iTunes.app"),
    "vlc": ("apps", "Applications/QuickTime Player.app"),
    "mpv": ("apps", "Applications/QuickTime Player.app"),
    "totem": ("apps", "Applications/QuickTime Player.app"),
    "org.gnome.Totem": ("apps", "Applications/QuickTime Player.app"),
    "org.kde.haruna": ("apps", "Applications/QuickTime Player.app"),
    "dragonplayer": ("apps", "Applications/QuickTime Player.app"),
    "okular": ("apps", "Applications/Preview.app"),
    "gwenview": ("apps", "Applications/Preview.app"),
    "org.gnome.Evince": ("apps", "Applications/Preview.app"),
    "org.gnome.Papers": ("apps", "Applications/Preview.app"),
    "org.gnome.Loupe": ("apps", "Applications/Preview.app"),
    "org.gnome.eog": ("apps", "Applications/Preview.app"),
    "org.gnome.Snapshot": ("apps", "Applications/Photo Booth.app"),
    "org.gnome.Cheese": ("apps", "Applications/Photo Booth.app"),
    "org.gnome.SystemMonitor": ("apps", "Applications/Utilities/Activity Monitor.app"),
    "systemsettings": ("apps", "Applications/System Preferences.app"),
    "org.gnome.Settings": ("apps", "Applications/System Preferences.app"),
    "plasmadiscover": ("apps", "Applications/App Store.app"),
    "org.gnome.Software": ("apps", "Applications/App Store.app"),
    "org.gnome.Dictionary": ("apps", "Applications/Dictionary.app"),
    "kfontview": ("apps", "Applications/Font Book.app"),
    "org.gnome.font-viewer": ("apps", "Applications/Font Book.app"),
    "gparted": ("apps", "Applications/Utilities/Disk Utility.app"),
    "partitionmanager": ("apps", "Applications/Utilities/Disk Utility.app"),
    "org.gnome.DiskUtility": ("apps", "Applications/Utilities/Disk Utility.app"),
    "kwalletmanager": ("apps", "Applications/Utilities/Keychain Access.app"),
    "org.gnome.seahorse.Application": ("apps", "Applications/Utilities/Keychain Access.app"),
    "spectacle": ("apps", "Applications/Utilities/Grab.app"),
    "org.gnome.Screenshot": ("apps", "Applications/Utilities/Grab.app"),
    "org.gnome.Logs": ("apps", "Applications/Utilities/Console.app"),
    "hwinfo": ("apps", "Applications/Utilities/System Information.app"),
    "ark": ("apps", "System/Library/CoreServices/Archive Utility.app"),
    "org.gnome.FileRoller": ("apps", "System/Library/CoreServices/Archive Utility.app"),
    "org.gnome.SimpleScan": ("apps", "Applications/Image Capture.app"),
    "org.kde.skanlite": ("apps", "Applications/Image Capture.app"),
    "org.gnome.DejaDup": ("apps", "Applications/Time Machine.app"),
    "timeshift": ("apps", "Applications/Time Machine.app"),
    "org.gnome.Chess": ("apps", "Applications/Chess.app"),
    "knights": ("apps", "Applications/Chess.app"),
    "org.gnome.Maps": ("apps", "Applications/Maps.app"),
    "marble": ("apps", "Applications/Maps.app"),
    "com.github.johnfactotum.Foliate": ("apps", "Applications/iBooks.app"),
    "org.gnome.Todo": ("apps", "Applications/Reminders.app"),
    "org.remmina.Remmina": ("apps", "System/Library/CoreServices/Screen Sharing.app"),
    "krdc": ("apps", "System/Library/CoreServices/Screen Sharing.app"),
    "kcolorchooser": ("apps", "Applications/Utilities/DigitalColor Meter.app"),
    "org.gnome.Yelp": ("apps", "System/Library/CoreServices/HelpViewer.app"),
}

# Every program and System Preferences pane that has an icon of its own,
# under its bundle identifier ("com.apple.Chess"), so that the Icons pane
# offers all of Mavericks' icons, also those no Linux program asks for.
BUNDLES = [
    "Applications/App Store.app",
    "Applications/Automator.app",
    "Applications/Calculator.app",
    "Applications/Calendar.app",
    "Applications/Chess.app",
    "Applications/Contacts.app",
    "Applications/DVD Player.app",
    "Applications/Dashboard.app",
    "Applications/Dictionary.app",
    "Applications/FaceTime.app",
    "Applications/Font Book.app",
    "Applications/Game Center.app",
    "Applications/Image Capture.app",
    "Applications/Launchpad.app",
    "Applications/Mail.app",
    "Applications/Maps.app",
    "Applications/Messages.app",
    "Applications/Mission Control.app",
    "Applications/Notes.app",
    "Applications/Photo Booth.app",
    "Applications/Preview.app",
    "Applications/QuickTime Player.app",
    "Applications/Reminders.app",
    "Applications/Safari.app",
    "Applications/Stickies.app",
    "Applications/System Preferences.app",
    "Applications/TextEdit.app",
    "Applications/Time Machine.app",
    "Applications/iBooks.app",
    "Applications/iTunes.app",
    "Applications/Utilities/Activity Monitor.app",
    "Applications/Utilities/AirPort Utility.app",
    "Applications/Utilities/AppleScript Editor.app",
    "Applications/Utilities/Audio MIDI Setup.app",
    "Applications/Utilities/Bluetooth File Exchange.app",
    "Applications/Utilities/Boot Camp Assistant.app",
    "Applications/Utilities/ColorSync Utility.app",
    "Applications/Utilities/Console.app",
    "Applications/Utilities/DigitalColor Meter.app",
    "Applications/Utilities/Disk Utility.app",
    "Applications/Utilities/Firmware Password Utility.app",
    "Applications/Utilities/Grab.app",
    "Applications/Utilities/Grapher.app",
    "Applications/Utilities/Keychain Access.app",
    "Applications/Utilities/Migration Assistant.app",
    "Applications/Utilities/Reset Password.app",
    "Applications/Utilities/System Information.app",
    "Applications/Utilities/Terminal.app",
    "Applications/Utilities/VoiceOver Utility.app",
    "System/Library/CoreServices/AddPrinter.app",
    "System/Library/CoreServices/AppleScript Utility.app",
    "System/Library/CoreServices/Applications/Feedback Assistant.app",
    "System/Library/CoreServices/Applications/Network Utility.app",
    "System/Library/CoreServices/Applications/RAID Utility.app",
    "System/Library/CoreServices/Applications/Wireless Diagnostics.app",
    "System/Library/CoreServices/Archive Utility.app",
    "System/Library/CoreServices/Bluetooth Setup Assistant.app",
    "System/Library/CoreServices/Certificate Assistant.app",
    "System/Library/CoreServices/Directory Utility.app",
    "System/Library/CoreServices/DiskImageMounter.app",
    "System/Library/CoreServices/Dock.app",
    "System/Library/CoreServices/Finder.app",
    "System/Library/CoreServices/Folder Actions Setup.app",
    "System/Library/CoreServices/HelpViewer.app",
    "System/Library/CoreServices/Installer.app",
    "System/Library/CoreServices/Network Diagnostics.app",
    "System/Library/CoreServices/Problem Reporter.app",
    "System/Library/CoreServices/Screen Sharing.app",
    "System/Library/CoreServices/Setup Assistant.app",
    "System/Library/CoreServices/Software Update.app",
    "System/Library/CoreServices/Spotlight.app",
    "System/Library/CoreServices/System Image Utility.app",
    "System/Library/CoreServices/Ticket Viewer.app",
    "System/Library/CoreServices/VoiceOver.app",
    "System/Library/PreferencePanes/Accounts.prefPane",
    "System/Library/PreferencePanes/Appearance.prefPane",
    "System/Library/PreferencePanes/Bluetooth.prefPane",
    "System/Library/PreferencePanes/DateAndTime.prefPane",
    "System/Library/PreferencePanes/DesktopScreenEffectsPref.prefPane",
    "System/Library/PreferencePanes/DigiHubDiscs.prefPane",
    "System/Library/PreferencePanes/Displays.prefPane",
    "System/Library/PreferencePanes/Dock.prefPane",
    "System/Library/PreferencePanes/EnergySaver.prefPane",
    "System/Library/PreferencePanes/Expose.prefPane",
    "System/Library/PreferencePanes/FibreChannel.prefPane",
    "System/Library/PreferencePanes/Ink.prefPane",
    "System/Library/PreferencePanes/Keyboard.prefPane",
    "System/Library/PreferencePanes/Localization.prefPane",
    "System/Library/PreferencePanes/Mouse.prefPane",
    "System/Library/PreferencePanes/Network.prefPane",
    "System/Library/PreferencePanes/ParentalControls.prefPane",
    "System/Library/PreferencePanes/PrintAndScan.prefPane",
    "System/Library/PreferencePanes/Profiles.prefPane",
    "System/Library/PreferencePanes/Security.prefPane",
    "System/Library/PreferencePanes/SharingPref.prefPane",
    "System/Library/PreferencePanes/Sound.prefPane",
    "System/Library/PreferencePanes/Speech.prefPane",
    "System/Library/PreferencePanes/Spotlight.prefPane",
    "System/Library/PreferencePanes/StartupDisk.prefPane",
    "System/Library/PreferencePanes/TimeMachine.prefPane",
    "System/Library/PreferencePanes/Trackpad.prefPane",
    "System/Library/PreferencePanes/UniversalAccessPref.prefPane",
    "System/Library/PreferencePanes/Xsan.prefPane",
    "System/Library/PreferencePanes/iCloudPref.prefPane",
]

# KDE programs ask for side-bar icons under ordinary names at 22 pixels, as
# KDE's own theme keeps its one-colour drawings; these go there only.
SIDE_BAR_ICONS = {
    "user-home": ("places", "SidebarHomeFolder.icns"),
    "user-desktop": ("places", "SidebarDesktopFolder.icns"),
    "folder": ("places", "SidebarGenericFolder.icns"),
    "folder-documents": ("places", "SidebarDocumentsFolder.icns"),
    "folder-download": ("places", "SidebarDownloadsFolder.icns"),
    "folder-downloads": ("places", "SidebarDownloadsFolder.icns"),
    "folder-music": ("places", "SidebarMusicFolder.icns"),
    "folder-pictures": ("places", "SidebarPicturesFolder.icns"),
    "folder-videos": ("places", "SidebarMoviesFolder.icns"),
    "folder-saved-search": ("places", "SidebarSmartFolder.icns"),
    "folder-network": ("places", "SidebarNetwork.icns"),
    "network-workgroup": ("places", "SidebarNetwork.icns"),
    "folder-root": ("places", "SidebarInternalDisk.icns"),
    # KDE falls back to it for any folder-*-symbolic a user picks for a place
    "folder-symbolic": ("places", "SidebarGenericFolder.icns"),
    "inode-directory": ("places", "SidebarGenericFolder.icns"),
    "folder-open-recent": ("places", "SidebarRecents.icns"),
    "folder-saved-search-symbolic": ("places", "SidebarSmartFolder.icns"),
    "folder-applications": ("places", "SidebarApplicationsFolder.icns"),
    "folder-utilities": ("places", "SidebarUtilitiesFolder.icns"),
    "folder-development": ("places", "SidebarUtilitiesFolder.icns"),
    "folder-publicshare": ("places", "SidebarDropBoxFolder.icns"),
    "document-open-recent": ("places", "SidebarRecents.icns"),
    "view-calendar-day": ("places", "SidebarRecents.icns"),
    "drive-harddisk": ("devices", "SidebarInternalDisk.icns"),
    "drive-harddisk-root": ("devices", "SidebarInternalDisk.icns"),
    "drive-removable-media": ("devices", "SidebarRemovableDisk.icns"),
    "media-optical": ("devices", "SidebarOpticalDisk.icns"),
    "computer": ("devices", "SidebarLaptop.icns"),
}

# finder's side bar glyph paint, measured on its generic folder
SIDE_BAR_GLYPH_TOP = (116, 126, 140)
SIDE_BAR_GLYPH_BOTTOM = (102, 113, 128)
SIDE_BAR_GLYPH_EMBOSS = {1: (255, 255, 255, 150), 2: (255, 255, 255, 64)}

# mavericks draws few file types: text is TextEdit's, the rest the plain document
MIME_DATABASE = Path("/usr/share/mime")
PROGRAM_ICONS = Path("/usr/share/icons/hicolor")
ANY_FILE_ICON = "text-x-generic"
TEXT_FILE_ICON = "text-plain"

# a type's generic icon in shared-mime-info -> the theme's icon
GENERIC_FILE_ICONS = {
    "text-x-generic": TEXT_FILE_ICON,
    "text-plain": TEXT_FILE_ICON,
    "text-x-script": TEXT_FILE_ICON,
    "text-html": "text-html",
    "image-x-generic": "image-x-generic",
    "audio-x-generic": "audio-x-generic",
    "video-x-generic": "video-x-generic",
    "font-x-generic": "font-x-generic",
    "package-x-generic": "package-x-generic",
    "application-x-executable": "application-x-executable",
    "media-optical": "application-x-cd-image",
    "x-office-calendar": "text-calendar",
    "x-office-address-book": "text-vcard",
}

MEDIA_FILE_ICONS = {
    "image": "image-x-generic",
    "audio": "audio-x-generic",
    "video": "video-x-generic",
    "font": "font-x-generic",
}

NOT_FILE_TYPES = {"inode", "x-content"}

# The 16-pixel drawing is centred, unscaled, in KDE's 22-pixel square.
SIDE_BAR_SIZE = 22
SIDE_BAR_DRAWING_SIZE = 16

# A side-bar .icns file holds a black drawing at the top level and, nested in
# an element of this type, the blue-grey engraved set Finder shows.
SIDE_BAR_SET_TYPE = b"sbpp"

# PNG element types and their size in pixels. libicns skips some of these
# (the 128-pixel one among others), so they are read here directly.
PNG_ELEMENT_SIZES = {
    b"icp4": 16, b"icp5": 32, b"icp6": 64,
    b"ic07": 128, b"ic08": 256, b"ic09": 512,
    # Double-density pictures, by their pixel size.
    b"ic11": 32, b"ic12": 64, b"ic13": 256, b"ic14": 512,
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

ICNS_HEADER_LENGTH = 8

SIZES = [16, 32, 48, 64, 128, 256, 512]

# Sizes from this one up are declared scalable.
SMALLEST_SCALABLE_SIZE = 128

SCREEN_SHARING = "System/Library/CoreServices/Screen Sharing.app/Contents/Resources"
MAIL = "Applications/Mail.app/Contents/Resources"
PREVIEW = "Applications/Preview.app/Contents/Resources"
QUICKTIME = "Applications/QuickTime Player.app/Contents/Resources"
FINDER_TAG = "System/Library/CoreServices/Finder.app/Contents/Resources/TagToolbarIconTemplate.pdf"
# toolbar icons, by shared art entry or drawing: black templates, painted as a toolbar paints them
TOOLBAR_TEMPLATES = Path(__file__).resolve().parent / "toolbar-templates"
ACTION_TEMPLATES = {
    "edit-delete": 150, "user-trash": 150, "trash-empty": 150,
    "document-properties": 153, "documentinfo": 153, "help-about": 153,
    "document-share": 298, "document-export": 298, "edit-undo": 199, "edit-rename": 133,
    "list-add": 113, "list-remove": 184, "view-fullscreen": 167, "view-restore": 168, "view-visible": 178,
    "window-close": 198, "dialog-close": 198, "view-close": 198, "document-close": 198, "tab-close": 198,
    "process-stop": 318, "go-home": 174, "go-down": 125, "arrow-up": 126, "arrow-down": 125,
    "arrow-left": 127, "arrow-right": 128, "search": 295, "quickopen": 295, "document-print": 287,
    "player-volume": 129, "tools-report-bug": 140, "activities": 156, "overflow-menu": 154,
    "view-more-symbolic": 154, "view-split-top-bottom": 352, "view-choose": 353, "view-group": 331,
    "character-set": 282, "show-menu": 169, "link": 349, "media-skip-backward": 344, "media-skip-forward": 345,
    "tag": FINDER_TAG, "tag-new-symbolic": FINDER_TAG,
    "archive-insert": f"{MAIL}/TB_ArchiveTemplate.pdf", "notifications": f"{MAIL}/TB_ListsTemplate.pdf",
    "system-switch-user": f"{MAIL}/TB_AddressBookTemplate.pdf",
    "view-sidetree": f"{MAIL}/TB_SidebarTemplate.pdf", "sidebar-expand-left": f"{MAIL}/TB_SidebarTemplate.pdf",
    "edit-select-none": f"{PREVIEW}/TB_selection.pdf", "edit-select-text": f"{PREVIEW}/TB_text.pdf",
    "quickwizard": f"{PREVIEW}/TB_selection_magicwand.pdf",
    "zoom-original": f"{PREVIEW}/TB_actualSize.pdf", "zoom-fit-best": f"{PREVIEW}/TB_fitPopup.pdf",
    "transform-crop": f"{PREVIEW}/TB_crop.pdf", "edit-image": f"{PREVIEW}/TB_edit.pdf",
    "object-rotate-left": f"{PREVIEW}/TB_rotate.pdf", "object-rotate-right": f"{PREVIEW}/TB_rotate_right.pdf",
    "media-playback-start": f"{QUICKTIME}/PlayTemplate.pdf",
    "media-playback-pause": f"{QUICKTIME}/PauseTemplate.pdf",
    "media-playback-stop": f"{QUICKTIME}/RecordingControls_Stop_StatusItem.pdf",
    "view-media-playlist": f"{QUICKTIME}/ChaptersPopUpTemplate.pdf",
    "emblem-pause": f"{QUICKTIME}/PauseTemplate.pdf",
    "view-presentation": f"{PREVIEW}/TB_slideshow.pdf",
    "format-justify-left": f"{MAIL}/NSSmallTextAlignLeftTemplate.pdf",
    "format-justify-center": f"{MAIL}/NSSmallTextAlignCenterTemplate.pdf",
    "format-justify-right": f"{MAIL}/NSSmallTextAlignRightTemplate.pdf",
    "format-list-unordered": f"{MAIL}/InspectorBarListTemplate.pdf",
    "format-indent-more": f"{MAIL}/InspectorBarIndentationTemplate.pdf",
    "state-offline": f"{MAIL}/TB_OfflineTemplate.pdf",
    "user-offline": f"{MAIL}/TB_OfflineTemplate.pdf",
    "dialog-scripts": "Applications/iTunes.app/Contents/Resources/Scripts.pdf",
    "run-build": "Applications/iTunes.app/Contents/Resources/Scripts.pdf",
    # no glyph in mavericks for these so they are drawn here in its toolbar manner
    "edit-cut": TOOLBAR_TEMPLATES / "cut.pdf", "edit-duplicate": TOOLBAR_TEMPLATES / "duplicate.pdf",
    "document-multiple": TOOLBAR_TEMPLATES / "duplicate.pdf",
    "document-new": TOOLBAR_TEMPLATES / "new-document.pdf", "document-open": TOOLBAR_TEMPLATES / "open.pdf",
    "document-open-folder": TOOLBAR_TEMPLATES / "open.pdf", "project-open": TOOLBAR_TEMPLATES / "open.pdf",
    "document-save": TOOLBAR_TEMPLATES / "save.pdf", "document-save-as": TOOLBAR_TEMPLATES / "save.pdf",
    "document-save-all": TOOLBAR_TEMPLATES / "save.pdf",
    "window-new": TOOLBAR_TEMPLATES / "new-window.pdf", "application-exit": TOOLBAR_TEMPLATES / "quit.pdf",
    "help-contents": TOOLBAR_TEMPLATES / "help.pdf", "help-contextual": TOOLBAR_TEMPLATES / "help.pdf",
    "swap-panels": TOOLBAR_TEMPLATES / "swap.pdf", "exchange-positions": TOOLBAR_TEMPLATES / "swap.pdf",
    "document-swap": TOOLBAR_TEMPLATES / "swap.pdf", "archive-extract": TOOLBAR_TEMPLATES / "extract.pdf",
    "edit-select-all": TOOLBAR_TEMPLATES / "select-all.pdf",
    "edit-select-invert": TOOLBAR_TEMPLATES / "select-invert.pdf",
    "go-previous": 127, "go-next": 128, "go-up": 126, "view-refresh": 290,
    "view-list-icons": 353, "view-list-details": 351, "view-list-text": 351, "view-list-tree": 354,
    "view-split-left-right": 351, "view-preview": 178, "view-sort": 331,
    "bookmarks": 138, "bookmark-new": 138, "folder-new": 188,
    "configure": 334, "application-menu": 169, "edit-find": 295,
    "dialog-ok": 145, "dialog-ok-apply": 145, "object-locked": 182, "object-unlocked": 183,
    "changes-prevent": 182, "changes-allow": 183,
    "security-high": 182, "security-low": 183,
    "document-encrypted": 182, "document-decrypt": 183,
    "folder-locked": 182, "folder-unlocked": 183,
    "folder-encrypted": 182, "folder-decrypted": 183,
    "emblem-locked": 182, "emblem-unlocked": 183,
    "emblem-encrypted-locked": 182, "emblem-encrypted-unlocked": 183,
    "emblem-readonly": 182,
    "emblem-added": 113, "emblem-remove": 184,
    "emblem-checked": 145, "emblem-success": 145, "checkmark": 145, "state-ok": 145,
    "emblem-information": 153,
    "bookmark-new-list": 138,
    "favorites": "Applications/FaceTime.app/Contents/Resources/vc-contacts-favorites-badge.pdf",
    "folder-favorites": "Applications/FaceTime.app/Contents/Resources/vc-contacts-favorites-badge.pdf",
    "emblem-favorite": "Applications/FaceTime.app/Contents/Resources/vc-contacts-favorites-badge.pdf",
    "rating": "Applications/FaceTime.app/Contents/Resources/vc-contacts-favorites-badge.pdf",
    "state-sync": 290, "sync-synchronizing": 290, "mail-send-receive": 290,
    "document-import": 290, "folder-sync": 290,
    "emblem-shared": 298, "emblem-symbolic-link": 349,
    "emblem-error": 318, "state-error": 318, "user-busy": 318,
    "view-grid": 353,
    "go-previous-view": 127, "go-next-view": 128, "go-first": 127, "go-last": 128,
    "emblem-system": 334, "configure-shortcuts": 334, "document-revert": 199,
    "dialog-cancel": 318,
    # open with is finder's applications glyph as mavericks has no run glyph
    "system-run": f"{SYSTEM_ICONS}/SidebarApplicationsFolder.icns",
    "tab-new": "Applications/Safari.app/Contents/Resources/ToolbarNewTabTemplate.pdf",
    # mavericks has no copy or paste glyph, these are screen sharing's clipboard pair
    "edit-copy": f"{SCREEN_SHARING}/tb-getclipboard-Template.pdf",
    "edit-paste": f"{SCREEN_SHARING}/tb-sendclipboard-Template.pdf",
    # mavericks has no funnel, so this one is drawn here
    "filter-symbolic": TOOLBAR_TEMPLATES / "filter.pdf",
    "view-filter": TOOLBAR_TEMPLATES / "filter.pdf",
}
IMAGE_KIT = "System/Library/Frameworks/Quartz.framework/Versions/A/Frameworks/ImageKit.framework/Versions/A/Resources"
# drawn in their own colours: the search field's clear button and the zoom slider's ends
ACTION_PICTURES = {
    "edit-clear": 239, "edit-clear-locationbar-rtl": 239, "edit-clear-locationbar-ltr": 239,
    "zoom-out": f"{IMAGE_KIT}/ik_zoomp_small.tiff", "zoom-in": f"{IMAGE_KIT}/ik_zoomp_big.tiff",
}
# kde and gtk scale the nearest file, so each size they ask for gets its own
# by drawing density, 32 takes the 2x one like finder's 32 px side bar glyphs
ACTION_SIZES = {16: 1, 18: 1, 22: 1, 24: 1, 32: 2}
# glyphs that are another one turned around, by name of the one they turn
ACTION_MIRRORS = {"edit-redo": "edit-undo"}

STATUS_ICON_SIZES = (16, 22, 24, 32, 48)
# semantic battery names mapped to their canonical level or state icon
BATTERY_ALIASES = {
    "battery": "battery-level-100",
    "battery-empty": "battery-level-0",
    "battery-caution": "battery-level-10",
    "battery-low": "battery-level-20",
    "battery-good": "battery-level-60",
    "battery-full": "battery-level-100",
    "battery-empty-charging": "battery-good-charging",
    "battery-caution-charging": "battery-good-charging",
    "battery-low-charging": "battery-good-charging",
    "battery-full-charging": "battery-good-charging",
    **{f"battery-level-{level}-charging": "battery-good-charging" for level in range(0, 100, 10)},
    "battery-level-100-charged": "battery-full-charged",
    "audio-speakers": "audio-volume-high",
}
STATUS_THEME_PICTURES = {
    "battery-good-charging": make_theme.STATUS_PICTURES["battery-good-charging"],
    "battery-full-charged": make_theme.STATUS_PICTURES["battery-full-charged"],
    "battery-missing": make_theme.STATUS_PICTURES["battery-missing"],
    "network-wireless": make_theme.STATUS_PICTURES["network-wireless-signal-excellent"],
    "network-wireless-disconnected": make_theme.STATUS_PICTURES["network-wireless-offline"],
    "network-wireless-connected-00": make_theme.STATUS_PICTURES["network-wireless-signal-none"],
    "network-wireless-connected-25": make_theme.STATUS_PICTURES["network-wireless-signal-weak"],
    "network-wireless-connected-50": make_theme.STATUS_PICTURES["network-wireless-signal-ok"],
    "network-wireless-connected-75": make_theme.STATUS_PICTURES["network-wireless-signal-good"],
    "network-wireless-connected-100": make_theme.STATUS_PICTURES["network-wireless-signal-excellent"],
    "network-bluetooth": make_theme.STATUS_PICTURES["bluetooth-active"],
    "audio-volume-muted": make_theme.STATUS_PICTURES["audio-volume-muted"],
    "audio-volume-low": make_theme.STATUS_PICTURES["audio-volume-low"],
    "audio-volume-medium": make_theme.STATUS_PICTURES["audio-volume-medium"],
    "audio-volume-high": make_theme.STATUS_PICTURES["audio-volume-high"],
}

EMBLEM_FOLDERS = Path(__file__).resolve().parent / "folder-emblems"
# fitted on mavericks' music, developer and utilities folders, by size
# a channel's fill (k, b, across, down), then the dark and light edge as (offset, blur, opacity)
ENGRAVINGS = {
    512: (((1.008, -44.4, 19.4, 14.2), (1.064, -61.3, 25.1, 24.0), (1.052, -60.6, 27.0, 26.6)),
          (2.57, 1.93, 0.05), (2.0, 0.75, 0.29)),
    256: (((0.998, -41.9, 19.3, 12.9), (1.054, -58.8, 24.9, 23.2), (1.026, -54.1, 26.7, 25.3)),
          (0.72, 0.88, 0.1), (0.41, 0.49, 0.4)),
    128: (((0.922, -19.8, 8.8, 0.5), (1.171, -78.6, 18.5, 22.7), (1.094, -63.5, 22.2, 21.3)),
          (0.44, 0.94, 0.27), (0.77, 0.09, 0.31)),
    64: (((1, -25.0, 0, 0), (1, -21.7, 0, 0), (1, -19.0, 0, 0)), (0.41, 0.22, 0.25), (0.34, 0.06, 0.37)),
    32: (((1, -37.8, 0, 0), (1, -32.3, 0, 0), (1, -27.2, 0, 0)), (0.17, 0.09, 0.35), (0.19, 0.03, 0.28)),
    16: (((1, -49.0, 0, 0), (1, -42.7, 0, 0), (1, -34.0, 0, 0)), (0.09, 0.05, 0.36), (0.06, 0.02, 0.46)),
}
# apple draws small emblems on whole pixels, a soft edge there reads too faint
CRISP_EMBLEM_UP_TO = 32


def fail(message):
    sys.exit(f"make_icons: {message}")


def bundle_info(bundle):
    with open(bundle / "Contents" / "Info.plist", "rb") as file:
        return plistlib.load(file)


# Sources that were renamed in later macOS releases (e.g. Mojave).
SOURCE_FALLBACKS = {
    "Applications/Utilities/Grab.app": ["Applications/Utilities/Screenshot.app"],
    "Applications/Utilities/AppleScript Editor.app": ["Applications/Utilities/Script Editor.app"],
    "Applications/iBooks.app": ["Applications/Books.app"],
    "System/Library/PreferencePanes/Appearance.prefPane/Contents/Resources/General.icns": [
        "System/Library/PreferencePanes/Appearance.prefPane",
    ],
    "System/Library/PreferencePanes/Bluetooth.prefPane/Contents/Resources/NewBluetoothLogo.icns": [
        "System/Library/PreferencePanes/Bluetooth.prefPane",
    ],
    "Applications/DVD Player.app": ["System/Library/CoreServices/Applications/DVD Player.app"],
    "Applications/Utilities/DigitalColor Meter.app": ["Applications/Utilities/Digital Color Meter.app"],
    "System/Library/CoreServices/Archive Utility.app": ["System/Library/CoreServices/Applications/Archive Utility.app"],
    "System/Library/CoreServices/Screen Sharing.app": ["System/Library/CoreServices/Applications/Screen Sharing.app"],
    "System/Library/CoreServices/Directory Utility.app": ["System/Library/CoreServices/Applications/Directory Utility.app"],
    "System/Library/CoreServices/Folder Actions Setup.app": ["System/Library/CoreServices/Applications/Folder Actions Setup.app"],
    "System/Library/CoreServices/System Image Utility.app": ["System/Library/CoreServices/Applications/System Image Utility.app"],
    "Applications/Font Book.app/Contents/Resources/ttf.icns": ["Applications/Font Book.app/Contents/Resources/FontbookDocument_ttf.icns"],
    "Applications/Font Book.app/Contents/Resources/otf.icns": ["Applications/Font Book.app/Contents/Resources/FontbookDocument_otf.icns"],
    "Applications/Font Book.app/Contents/Resources/ttc.icns": ["Applications/Font Book.app/Contents/Resources/FontbookDocument_ttc.icns"],
    "Applications/Mail.app/Contents/Resources/document.icns": ["Applications/Mail.app/Contents/Resources/ApplicationIcon.icns"],
    "Applications/Utilities/Console.app/Contents/Resources/LogFile.icns": ["Applications/Utilities/Console.app/Contents/Resources/Archive.icns"],
    **{
        f"System/Library/CoreServices/Archive Utility.app/Contents/Resources/{name}": [
            f"System/Library/CoreServices/Applications/Archive Utility.app/Contents/Resources/{name}"
        ]
        for name in ("bah.icns", "bah-zip.icns", "bah-tar.icns", "bah-tgz.icns",
                     "bah-gz.icns", "bah-bz2.icns", "bah-tbz2.icns", "bah-cpio.icns")
    },
}

# Icons present in later macOS versions (written only when the source exists).
OPTIONAL_ICONS = {
    "preferences-plugin": ("apps", "System/Library/PreferencePanes/Extensions.prefPane"),
    "preferences-system-windows": ("apps", "GenericWindowIcon.icns"),
    "drive-harddisk": ("devices", "System/Library/Extensions/IOStorageFamily.kext/Contents/Resources/Internal.icns"),
    "drive-harddisk-root": ("devices", "System/Library/Extensions/IOStorageFamily.kext/Contents/Resources/Internal.icns"),
}


def resolve_source(root, source):
    """Returns the matching relative source path, checking fallbacks if absent."""
    candidates = [source] + SOURCE_FALLBACKS.get(source, [])
    for candidate in candidates:
        if candidate.endswith(".icns"):
            path = (root / candidate) if "/" in candidate else (root / SYSTEM_ICONS / candidate)
            if path.is_file():
                return candidate
        else:
            if (root / candidate / "Contents" / "Info.plist").is_file():
                return candidate
    return source


def icns_file_for(root, source, allow_missing=False):
    """The .icns file a source in ICONS stands for."""
    source = resolve_source(root, source)
    if source.endswith(".icns"):
        if "/" in source:
            return root / source
        return root / SYSTEM_ICONS / source

    bundle = root / source
    plist_path = bundle / "Contents" / "Info.plist"
    if not plist_path.is_file():
        if allow_missing:
            return None
        fail(f"{plist_path} is missing")
    plist = bundle_info(bundle)
    name = plist.get("CFBundleIconFile") or plist.get("CFBundleIconName")
    if name is None:
        fallback_icns = bundle / "Contents" / "Resources" / "AppIcon.icns"
        if fallback_icns.is_file():
            return fallback_icns
        if allow_missing:
            return None
        fail(f"{bundle} names no icon in its Info.plist")
    if not name.endswith(".icns"):
        name += ".icns"
    return bundle / "Contents" / "Resources" / name


def extract_car_sizes(car_file, work_directory):
    """Extracts square app/prefpane icon PNGs from an Assets.car into {size: path}."""
    import json

    if work_directory.exists():
        shutil.rmtree(work_directory)
    work_directory.mkdir(parents=True)
    decoded = work_directory / "car"
    carfile.decode(car_file, decoded)
    index_path = decoded / "index.json"
    if not index_path.is_file():
        return {}
    entries = json.loads(index_path.read_text()).get("renditions", [])
    by_size = {}
    for pattern in (r"(?:^icon_|^AppIcon|^Spotlight_)\d", r"icon"):
        rx = re.compile(pattern, re.IGNORECASE)
        for entry in entries:
            rel = entry.get("file")
            name = entry.get("source_name") or entry.get("name") or ""
            w, h = int(entry.get("width", 0)), int(entry.get("height", 0))
            if not rel or w <= 0 or w != h or not rx.search(name):
                continue
            src = decoded / rel
            if not src.is_file():
                continue
            if w in SIZES and w not in by_size:
                by_size[w] = src
        if by_size:
            break
    if by_size and 48 not in by_size:
        largest = max((s for s in by_size if s >= 64), default=max(by_size))
        resized = work_directory / "icon-48.png"
        Image.open(by_size[largest]).convert("RGBA").resize((48, 48), Image.LANCZOS).save(resized)
        by_size[48] = resized
    return by_size


def icns_elements(icns_file):
    """The elements of an .icns file, as (four-letter type, content) pairs.

    After the 8-byte header, each element is a four-letter type, a big-endian
    32-bit length that counts these 8 bytes too, and the data.
    """
    data = icns_file.read_bytes()
    position = ICNS_HEADER_LENGTH
    while position + 8 <= len(data):
        element_type = data[position:position + 4]
        element_length = int.from_bytes(data[position + 4:position + 8], "big")
        if element_length < 8:
            break
        yield element_type, data[position + 8:position + element_length]
        position += element_length


def nested_set(icns_file, set_type, target):
    """Writes the icon set nested in one element as an .icns file of its own
    (the content only lacks the header)."""
    for element_type, content in icns_elements(icns_file):
        if element_type == set_type:
            length = ICNS_HEADER_LENGTH + len(content)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"icns" + length.to_bytes(4, "big") + content)
            return target
    fail(f"{icns_file} has no nested icon set of type {set_type.decode()}")


def png_elements(icns_file):
    """The pictures an .icns file stores as PNG; returns {size: PNG bytes}."""
    pictures = {}
    for element_type, content in icns_elements(icns_file):
        size = PNG_ELEMENT_SIZES.get(element_type)
        # JPEG 2000 pictures under the same types are left to icns2png.
        if size is not None and content.startswith(PNG_SIGNATURE):
            pictures.setdefault(size, content)
    return pictures


def extract_sizes(icns_file, work_directory):
    """Converts one .icns file; returns {size: path of the PNG}.

    PNG elements are copied out; icns2png converts the older packed kinds,
    naming each NAME_WIDTHxHEIGHTxDEPTH.png, of which the 32-bit ones are kept.
    """
    if work_directory.exists():
        shutil.rmtree(work_directory)
    work_directory.mkdir(parents=True)
    result = subprocess.run(
        ["icns2png", "-x", "-o", str(work_directory), str(icns_file)],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    direct_pngs = png_elements(icns_file)
    if result.returncode != 0 and not direct_pngs:
        fail(f"icns2png could not read {icns_file}: {result.stderr.strip()}")

    by_size = {}
    for picture in work_directory.glob("*.png"):
        match = re.search(r"_(\d+)x(\d+)x32\.png$", picture.name)
        if match and match.group(1) == match.group(2):
            by_size[int(match.group(1))] = picture

    for size, content in direct_pngs.items():
        picture = work_directory / f"direct-{size}.png"
        picture.write_bytes(content)
        by_size[size] = picture
    return by_size


def icon_name_of(mime_type):
    return mime_type.replace("/", "-")


def is_text(mime_type, parents):
    """Whether a type is text, by its name or by what it is a kind of."""
    if mime_type.startswith("text/"):
        return True
    return any(is_text(parent, parents) for parent in parents.get(mime_type, []))


def file_type_icons(database, program_icons):
    """{icon name: the theme's icon}, for each file type the inherited themes
    would draw. A type whose program brought an icon keeps it, as on OS X."""
    def lines(name):
        return (database / name).read_text().split("\n")

    parents = {}
    for line in filter(None, lines("subclasses")):
        child, parent = line.split(" ")
        parents.setdefault(child, []).append(parent)
    generic = dict(line.split(":", 1) for line in lines("generic-icons") if line)
    own_icons = {line.split(":", 1)[0] for line in lines("icons") if line}

    icons = {}
    for mime_type in filter(None, lines("types")):
        name = icon_name_of(mime_type)
        family = mime_type.split("/")[0]
        if name in ICONS or name in program_icons or mime_type in own_icons or family in NOT_FILE_TYPES:
            continue
        target = GENERIC_FILE_ICONS.get(generic.get(mime_type))
        if target is None:
            target = MEDIA_FILE_ICONS.get(family)
        if target is None:
            target = TEXT_FILE_ICON if is_text(mime_type, parents) else ANY_FILE_ICON
        icons[name] = target
    return icons


def write_file_type_links(theme_directory, icons):
    """Links each name to its icon, in every size that icon has."""
    for folder in theme_directory.glob("*/mimetypes"):
        for name, target in icons.items():
            if (folder / f"{target}.png").is_file():
                (folder / f"{name}.png").symlink_to(f"{target}.png")


def write_file_icons(theme_directory):
    """Copies the drawn file type icons, named NAME-SIZE.png, over the links to
    borrowed icons, so the borrowed picture stays as it was."""
    for artwork in sorted(Path(__file__).with_name("file-icons").glob("*.png")):
        name, size = artwork.stem.rsplit("-", 1)
        target = theme_directory / folder_name(int(size), 1) / "mimetypes" / f"{name}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)
        shutil.copyfile(artwork, target)


def centred(drawing, square_size, emboss_rows=0):
    box = drawing.getchannel("A").getbbox()
    if box is not None and emboss_rows:
        _, top, _, bottom = box
        body_height = max(1, bottom - top - emboss_rows)
        y = max(-top, min(square_size - bottom, (square_size - body_height) // 2 - top))
    else:
        body_height = max(1, drawing.height - emboss_rows)
        y = max(0, min(square_size - drawing.height, (square_size - body_height) // 2))
    square = Image.new("RGBA", (square_size, square_size), (0, 0, 0, 0))
    square.paste(drawing, ((square_size - drawing.width) // 2, y))
    return square


# kde swaps the sheet's text colour for the highlighted text's on a selected row
# the mask takes its light from that colour so the white copy shows only there
SIDE_BAR_SVG = """<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" \
width="{size}" height="{size}" viewBox="0 0 {size} {size}">
<style type="text/css" id="current-color-scheme">.ColorScheme-Text{{color:#000000;}}</style>
<defs><mask id="lit"><rect width="{size}" height="{size}" class="ColorScheme-Text" fill="currentColor"/></mask></defs>
<image width="{size}" height="{size}" xlink:href="data:image/png;base64,{glyph}"/>
<g mask="url(#lit)"><image width="{size}" height="{size}" xlink:href="data:image/png;base64,{white}"/></g>
</svg>
"""
PICTURE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" \
width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<image width="{width}" height="{height}" xlink:href="data:image/png;base64,{picture}"/>
</svg>
"""


def png_text(picture):
    data = io.BytesIO()
    picture.save(data, "PNG")
    return base64.b64encode(data.getvalue()).decode()


def side_bar_svg(glyph):
    """A side bar glyph as a drawing, itself while text is dark and white where text is white."""
    white = Image.new("RGBA", glyph.size, (255, 255, 255, 0))
    white.putalpha(glyph.getchannel("A"))
    return SIDE_BAR_SVG.format(size=glyph.width, glyph=png_text(glyph), white=png_text(white))


def picture_svg(picture):
    return PICTURE_SVG.format(width=picture.width, height=picture.height, picture=png_text(picture))


def draw_side_bar_names(theme_directory):
    """Every size of each name the side bar has a glyph for becomes a drawing, since kde
    takes a picture of any size before a drawing. Returns how many files it changed."""
    side_bar = {folder_name(SIDE_BAR_SIZE, scale) for scale in (1, 2)}
    names = {picture.stem for folder in side_bar for context in ("places", "devices")
             for picture in (theme_directory / folder / context).glob("*.png")
             if not picture.stem.endswith("-symbolic")}
    changed = 0
    for picture in sorted(theme_directory.glob("*/*/*.png")):
        if picture.stem not in names:
            continue
        image = Image.open(picture).convert("RGBA")
        lit = picture.parent.parent.name in side_bar and picture.parent.name in ("places", "devices")
        picture.with_suffix(".svg").write_text(side_bar_svg(image) if lit else picture_svg(image))
        picture.unlink()
        changed += 1
    index_file = theme_directory / "index.theme"
    index = index_file.read_text()
    if FOLLOWS_COLOURS not in index:
        index_file.write_text(index.replace("\nInherits=", f"\n{FOLLOWS_COLOURS}\nInherits=", 1))
    return changed


def write_centred(picture, square_size, target):
    """Writes a picture into the middle of a transparent square."""
    target.parent.mkdir(parents=True, exist_ok=True)
    centred(Image.open(picture).convert("RGBA"), square_size).save(target)


def shared_art(work, entry, density):
    """A shared art entry at density 1 or 2, or None when it has only the single size."""
    if density > 2:
        return None
    path = work / "artwork" / "sartfile" / f"{entry:03d}-{density}x.png"
    if not path.is_file():
        if density == 2 and (work / "artwork" / "sartfile" / f"{entry:03d}-1x.png").is_file():
            return None
        fail(f"{path} is missing. Decode SArtFile.bin first.")
    return Image.open(path).convert("RGBA")


def drawn_template(pdf, density, room):
    """A vector template at its own size, or shrunk so its longer side is `room` pixels."""
    def drawn(*scale):
        result = subprocess.run(["pdftocairo", "-png", "-transp", "-singlefile", *scale, str(pdf), "-"],
                                capture_output=True, timeout=30)
        if result.returncode != 0:
            fail(f"pdftocairo cannot draw {pdf}: {result.stderr.decode().strip()}")
        return Image.open(io.BytesIO(result.stdout)).convert("RGBA")

    shape = drawn("-r", str(72 * density))
    return shape if max(shape.size) <= room else drawn("-scale-to", str(room))


def side_bar_template(icns_file, density, room):
    """A side bar file's black drawing at 16 points where it fits, else that drawing at double density
    shrunk to `room`, as its larger drawings have thinner lines."""
    with tempfile.TemporaryDirectory() as scratch:
        pictures = {size: Image.open(path).convert("RGBA")
                    for size, path in extract_sizes(icns_file, Path(scratch) / "sizes").items()}
    own = pictures.get(16 * density)
    if own is not None and own.width <= room:
        return own
    finest = max(32, 16 * density)
    if finest not in pictures:
        fail(f"{icns_file} has no {finest // 2} point drawing at double density")
    return shrunk(pictures[finest], room)


def shrunk(shape, room):
    scale = room / max(shape.size)
    return shape.resize((max(1, round(shape.width * scale)), max(1, round(shape.height * scale))), Image.LANCZOS)


def action_picture(work, source, density, painted, square):
    """One toolbar picture at density 1 or 2 for a square that many pixels wide, or None where
    the installer has no such size."""
    if isinstance(source, int):
        shape = shared_art(work, source, density)
        if shape is not None and max(shape.size) > square:
            shape = shrunk(shared_art(work, source, 2) or shape, square - 2 * density)
    else:
        path = source if isinstance(source, Path) else work / "root" / source
        if not path.is_file():
            fail(f"{path} is missing")
        if path.suffix == ".pdf":
            shape = drawn_template(path, density, square - 2 * density)
        elif path.suffix == ".icns":
            shape = side_bar_template(path, density, square - 2 * density)
        else:
            shape = Image.open(path).convert("RGBA") if density == 1 else None
            if shape is not None and max(shape.size) > square:
                shape = shrunk(shape, square - 2 * density)
    if shape is None or not painted:
        return shape
    return make_theme.paint_glyph(shape, make_theme.TOOLBAR_GLYPH_TOP, make_theme.TOOLBAR_GLYPH_BOTTOM,
                                  make_theme.TOOLBAR_GLYPH_EMBOSS, density)


def compose_battery(pieces, level, density):
    """Composites one battery level picture at the given integer density."""
    picture = pieces[("outline", density)].copy()
    cap_width = pieces[("bar_left", density)].width
    bar_pixels = round(make_theme.BATTERY_BAR_WIDTH * level / 100) * density
    for column in range(0, bar_pixels, cap_width):
        if column == 0:
            piece = "bar_left"
        elif column + cap_width >= bar_pixels:
            piece = "bar_right"
        else:
            piece = "bar_middle"
        picture.alpha_composite(
            pieces[(piece, density)],
            (make_theme.BATTERY_BAR_LEFT * density + column, make_theme.BATTERY_BAR_TOP * density),
        )
    return picture


def _render_status_pdf(pdf_path, density):
    result = subprocess.run(
        ["pdftocairo", "-png", "-transp", "-singlefile", "-r", str(72 * density), str(pdf_path), "-"],
        capture_output=True, timeout=30,
    )
    if result.returncode != 0:
        fail(f"pdftocairo cannot draw {pdf_path}: {result.stderr.decode(errors='replace').strip()}")
    return Image.open(io.BytesIO(result.stdout)).convert("RGBA")


def _fit_status(picture, square):
    if max(picture.size) > square:
        picture = shrunk(picture, square)
    return centred(picture, square)


def write_status_icons(work, theme_directory, allow_missing=False):
    """Writes battery and wireless status icons from the installer's PDFs.
    Returns the (size, scale) folders written."""
    root = work / "root"
    needed = {**make_theme.BATTERY_PIECES, **STATUS_THEME_PICTURES}
    missing = [src for src in needed.values() if not (root / src).is_file()]
    if missing:
        if allow_missing:
            return set()
        fail(f"{root / missing[0]} is missing")

    written = set()
    pieces = {}
    for piece, source in make_theme.BATTERY_PIECES.items():
        for density in (1, 2, 3, 4):
            pieces[(piece, density)] = _render_status_pdf(root / source, density)
    singles = {}
    for name, source in STATUS_THEME_PICTURES.items():
        for density in (1, 2, 3, 4):
            singles[(name, density)] = _render_status_pdf(root / source, density)

    for scale in (1, 2):
        for size in STATUS_ICON_SIZES:
            square = size * scale
            folder = theme_directory / folder_name(size, scale) / "status"
            folder.mkdir(parents=True, exist_ok=True)
            if square in (22, 24):
                density = 1
            elif square in (44, 48) or square < 22:
                density = 2
            elif square <= 66:
                density = 3
            else:
                density = 4
            for level in range(0, 101, 10):
                _fit_status(compose_battery(pieces, level, density), square).save(
                    folder / f"battery-level-{level}.png"
                )
            for name in STATUS_THEME_PICTURES:
                _fit_status(singles[(name, density)], square).save(folder / f"{name}.png")
            for alias, target in BATTERY_ALIASES.items():
                link = folder / f"{alias}.png"
                link.unlink(missing_ok=True)
                link.symlink_to(f"{target}.png")
            written.add((size, scale))
    return written


def write_action_icons(work, theme_directory, templates, pictures, mirrors=None, allow_missing=False):
    """Writes toolbar icons in the middle of each square, at their own size where they fit and
    shrunk from their finest art where they do not. Returns the (size, scale) folders written.
    With allow_missing, an icon whose art the installer lacks is left out."""
    written = set()
    sources = [(name, source, True) for name, source in templates.items()]
    sources += [(name, source, False) for name, source in pictures.items()]
    for name, source, painted in sources:
        for scale in (1, 2):
            for size, density in ACTION_SIZES.items():
                square = size * scale
                try:
                    picture = action_picture(work, source, density * scale, painted, square)
                except SystemExit:
                    if not allow_missing:
                        raise
                    picture = None
                if picture is None or picture.width > square or picture.height > square:
                    continue
                target = theme_directory / folder_name(size, scale) / "actions" / f"{name}.png"
                target.parent.mkdir(parents=True, exist_ok=True)
                centred(picture, square, emboss_rows=density * scale if painted else 0).save(target)
                written.add((size, scale))
    for name, turned in (mirrors or {}).items():
        for size, scale in written:
            folder = theme_directory / folder_name(size, scale) / "actions"
            if (folder / f"{turned}.png").is_file():
                Image.open(folder / f"{turned}.png").transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(folder / f"{name}.png")
    return written


def shifted(mask, dy):
    return mask.transform(mask.size, Image.AFFINE, (1, 0, 0, 0, 1, -dy), resample=Image.BILINEAR)


def blurred(mask, radius):
    return mask.filter(ImageFilter.GaussianBlur(radius)) if radius > 0.05 else mask


def engraved_fill(folder, fill):
    width, height = folder.size
    across = Image.linear_gradient("L").rotate(90).resize((width, height))
    down = Image.linear_gradient("L").resize((width, height))
    bands = []
    for band, (k, b, along_x, along_y) in zip(folder.split()[:3], fill):
        bands.append(ImageMath.lambda_eval(
            lambda a: a["v"] * k + b + a["x"] * (along_x / 255) + a["y"] * (along_y / 255),
            v=band.convert("F"), x=across.convert("F"), y=down.convert("F")).convert("L"))
    return Image.merge("RGBA", bands + [folder.getchannel("A")])


def engrave(folder, mask, size):
    """The folder with `mask` pressed into it as Mavericks presses its emblems."""
    if size not in ENGRAVINGS:
        fail(f"no engraving was fitted for {size} pixel folders")
    fill, (shadow_dy, shadow_blur, shadow_opacity), (light_dy, light_blur, light_opacity) = ENGRAVINGS[size]
    out = Image.composite(engraved_fill(folder, fill), folder, mask)
    shadow = ImageChops.multiply(mask, ImageChops.invert(blurred(shifted(mask, shadow_dy), shadow_blur)))
    out = Image.composite(Image.new("RGBA", out.size, (0, 0, 0, 255)), out,
                          shadow.point(lambda value: value * shadow_opacity))
    light = ImageChops.multiply(blurred(shifted(mask, light_dy), light_blur), ImageChops.invert(mask))
    light = ImageChops.multiply(light, folder.getchannel("A"))
    out = Image.composite(Image.new("RGBA", out.size, (255, 255, 255, 255)), out,
                          light.point(lambda value: value * light_opacity))
    out.putalpha(folder.getchannel("A"))
    return out


def emblem_mask(artwork, size):
    result = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), str(artwork)],
                            capture_output=True, timeout=30)
    if result.returncode != 0:
        fail(f"rsvg-convert could not draw {artwork}: {result.stderr.decode(errors='replace').strip()}")
    mask = Image.open(io.BytesIO(result.stdout)).getchannel("A")
    if size <= CRISP_EMBLEM_UP_TO:
        mask = mask.point(lambda value: min(255, max(0, (value - 51) * 255 // 153)))
    return mask


def write_side_bar_emblems(theme_directory):
    """Each emblem on its own as a side bar glyph, so a place given an emblem folder's name
    matches its neighbours. Returns the (size, scale) folders written."""
    written = set()
    for artwork in sorted(EMBLEM_FOLDERS.glob("*.svg")):
        shape = emblem_mask(artwork, 512)
        shape = shape.crop(shape.getbbox())
        for scale in (1, 2):
            fit = SIDE_BAR_DRAWING_SIZE * scale / max(shape.size)
            mask = shape.resize((round(shape.width * fit), round(shape.height * fit)), Image.LANCZOS)
            glyph = Image.new("RGBA", mask.size, (0, 0, 0, 255))
            glyph.putalpha(mask)
            painted = make_theme.paint_glyph(glyph, SIDE_BAR_GLYPH_TOP, SIDE_BAR_GLYPH_BOTTOM,
                                             SIDE_BAR_GLYPH_EMBOSS[scale], scale)
            target = theme_directory / folder_name(SIDE_BAR_SIZE, scale) / "places" / f"{artwork.stem}.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            centred(painted, SIDE_BAR_SIZE * scale).save(target)
            written.add((SIDE_BAR_SIZE, scale))
    return written


def write_emblem_folders(theme_directory):
    """Engraves every emblem into each size of the plain folder. Returns how many it wrote."""
    artworks = sorted(EMBLEM_FOLDERS.glob("*.svg"))
    if not artworks:
        fail(f"{EMBLEM_FOLDERS} holds no emblems")
    written = 0
    for size in sorted(ENGRAVINGS):
        # the 22 pixel folder is the side bar's glyph, not the folder
        folder_file = theme_directory / folder_name(size, 1) / "places" / "folder.png"
        if not folder_file.is_file():
            continue
        folder = Image.open(folder_file).convert("RGBA")
        for artwork in artworks:
            engrave(folder, emblem_mask(artwork, folder.width), folder.width).save(
                folder_file.parent / f"{artwork.stem}.png")
            written += 1
    return written


def folder_name(size, scale):
    """A size folder's name: "22x22", or "22x22@2" for double density."""
    if scale == 1:
        return f"{size}x{size}"
    return f"{size}x{size}@{scale}"


def write_program_art(theme_directory):
    """Copies the drawn program icons, named NAME-SIZE.png, into the theme
    and returns the sizes written."""
    written = set()
    for artwork in sorted(Path(__file__).with_name("program-art").glob("*.png")):
        name, size = artwork.stem.rsplit("-", 1)
        target = theme_directory / folder_name(int(size), 1) / "apps" / f"{name}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(artwork, target)
        written.add((int(size), 1))
    return written


def index_text(contexts_by_size, theme_name=ICON_THEME_NAME):
    """The theme's index file; contexts_by_size is {(size, scale): contexts}."""
    directories = []
    sections = []
    for size, scale in sorted(contexts_by_size):
        for context in sorted(contexts_by_size[(size, scale)]):
            directory = f"{folder_name(size, scale)}/{context}"
            directories.append(directory)
            context_name = {"apps": "Applications", "places": "Places", "devices": "Devices",
                            "mimetypes": "MimeTypes", "status": "Status", "actions": "Actions",
                            "emblems": "Emblems"}[context]
            lines = [f"[{directory}]", f"Size={size}", f"Context={context_name}"]
            if scale != 1:
                lines += [f"Scale={scale}"]
            if size >= SMALLEST_SCALABLE_SIZE:
                lines += ["Type=Scalable", "MinSize=64", "MaxSize=1024"]
            else:
                lines += ["Type=Fixed"]
            sections.append("\n".join(lines))

    comment = (
        "Sea Lion's icons, made by make_icons.py"
        if theme_name == ICON_THEME_NAME
        else f"{theme_name}'s icons, made by make_icons.py"
    )
    head = "\n".join([
        "[Icon Theme]",
        f"Name={theme_name}",
        f"Comment={comment}",
        FOLLOWS_COLOURS,
        f"Inherits={','.join(INHERITS)}",
        "MainToolbarDefault=16",
        "ToolbarDefault=16",
        f"Directories={','.join(directories)}",
    ])
    return head + "\n\n" + "\n\n".join(sections) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("work", type=Path, help="the work folder, holding the unpacked installer under root/")
    parser.add_argument("output", type=Path, help="theme directory, e.g. OUTPUT/sea-lion")
    parser.add_argument("--theme-name", default=ICON_THEME_NAME,
                        help=f"icon theme directory/name (default: {ICON_THEME_NAME})")
    parser.add_argument("--allow-missing", action="store_true",
                        help="skip installer icons that are absent or use unsupported formats")
    arguments = parser.parse_args()

    root = arguments.work / "root"
    theme_directory = arguments.output / "share" / "icons" / arguments.theme_name
    if theme_directory.exists():
        shutil.rmtree(theme_directory)

    contexts_by_size = {}  # (size, scale) -> the contexts that have a folder there
    converted = {}  # .icns path -> {size: PNG path}, so each file is converted once
    written = 0
    with tempfile.TemporaryDirectory() as scratch:

        def sizes_of(icon_name, source):
            resolved = resolve_source(root, source)
            icns_file = icns_file_for(root, resolved, allow_missing=arguments.allow_missing)
            if icns_file is not None and icns_file.is_file():
                if icns_file not in converted:
                    try:
                        converted[icns_file] = extract_sizes(icns_file, Path(scratch) / str(len(converted)))
                    except SystemExit:
                        if arguments.allow_missing:
                            converted[icns_file] = {}
                        else:
                            raise
                return converted[icns_file]

            car_file = None
            if not resolved.endswith(".icns"):
                candidate = root / resolved / "Contents" / "Resources" / "Assets.car"
                if candidate.is_file():
                    car_file = candidate
            if arguments.allow_missing and car_file is not None:
                if car_file not in converted:
                    try:
                        converted[car_file] = extract_car_sizes(car_file, Path(scratch) / str(len(converted)))
                    except Exception:
                        converted[car_file] = {}
                return converted[car_file]

            if arguments.allow_missing:
                return None
            fail(f"{icns_file} is missing (wanted for the icon \"{icon_name}\")")

        def write_icon(icon_name, context, source):
            nonlocal written
            sizes = sizes_of(icon_name, source)
            if not sizes:
                return
            wrote_any = False
            for size, picture in sizes.items():
                if size not in SIZES:
                    continue
                target = theme_directory / folder_name(size, 1) / context / f"{icon_name}.png"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(picture, target)
                contexts_by_size.setdefault((size, 1), set()).add(context)
                wrote_any = True
            if wrote_any:
                written += 1

        for icon_name, (context, source) in ICONS.items():
            write_icon(icon_name, context, source)
        for icon_name, (context, source) in OPTIONAL_ICONS.items():
            resolved = resolve_source(root, source)
            exists = (root / resolved / "Contents" / "Info.plist").is_file() if not resolved.endswith(".icns") else (
                (root / resolved) if "/" in resolved else (root / SYSTEM_ICONS / resolved)
            ).is_file()
            if exists:
                write_icon(icon_name, context, source)
        for bundle in BUNDLES:
            resolved = resolve_source(root, bundle)
            plist_path = root / resolved / "Contents" / "Info.plist"
            if arguments.allow_missing and not plist_path.is_file():
                continue
            bundle_id = bundle_info(root / resolved).get("CFBundleIdentifier")
            if bundle_id:
                write_icon(bundle_id, "apps", resolved)

        for icon_name, (context, source) in SIDE_BAR_ICONS.items():
            whole_file = icns_file_for(root, source, allow_missing=arguments.allow_missing)
            if whole_file is None or not whole_file.is_file():
                if arguments.allow_missing:
                    continue
                fail(f"{whole_file} is missing (wanted for the side-bar icon \"{icon_name}\")")
            side_bar_file = Path(scratch) / "side-bar" / source
            if side_bar_file not in converted:
                try:
                    nested_set(whole_file, SIDE_BAR_SET_TYPE, side_bar_file)
                    converted[side_bar_file] = extract_sizes(
                        side_bar_file, Path(scratch) / str(len(converted)))
                except SystemExit:
                    if arguments.allow_missing:
                        try:
                            converted[side_bar_file] = extract_sizes(
                                whole_file, Path(scratch) / str(len(converted)))
                        except SystemExit:
                            converted[side_bar_file] = {}
                    else:
                        raise
            pictures = converted[side_bar_file]
            wrote_any = False
            for scale in (1, 2):
                wanted = SIDE_BAR_DRAWING_SIZE * scale
                picture = pictures.get(wanted)
                if picture is None and arguments.allow_missing and pictures:
                    nearest = min(pictures, key=lambda s: (abs(s - wanted), -s))
                    scaled = Path(scratch) / f"sb-{len(converted)}-{icon_name}-{scale}.png"
                    Image.open(pictures[nearest]).convert("RGBA").resize(
                        (wanted, wanted), Image.LANCZOS).save(scaled)
                    picture = scaled
                if picture is None:
                    continue
                target = (theme_directory / folder_name(SIDE_BAR_SIZE, scale) / context
                          / f"{icon_name}.png")
                write_centred(picture, SIDE_BAR_SIZE * scale, target)
                contexts_by_size.setdefault((SIDE_BAR_SIZE, scale), set()).add(context)
                wrote_any = True
            if wrote_any:
                written += 1

    emblem_folders = write_emblem_folders(theme_directory)
    for size_and_scale in write_program_art(theme_directory):
        contexts_by_size.setdefault(size_and_scale, set()).add("apps")
    for size_and_scale in write_action_icons(arguments.work, theme_directory, ACTION_TEMPLATES, ACTION_PICTURES,
                                             ACTION_MIRRORS, arguments.allow_missing):
        contexts_by_size.setdefault(size_and_scale, set()).add("actions")
    for size_and_scale in write_status_icons(arguments.work, theme_directory, arguments.allow_missing):
        contexts_by_size.setdefault(size_and_scale, set()).add("status")
    for size_and_scale in write_side_bar_emblems(theme_directory):
        contexts_by_size.setdefault(size_and_scale, set()).add("places")

    if not MIME_DATABASE.is_dir():
        fail(f"{MIME_DATABASE} is missing; install shared-mime-info")
    program_icons = {picture.stem for picture in PROGRAM_ICONS.glob("*/mimetypes/*")}
    write_file_type_links(theme_directory, file_type_icons(MIME_DATABASE, program_icons))
    write_file_icons(theme_directory)
    for size in SIZES:
        contexts_by_size.setdefault((size, 1), set()).add("mimetypes")

    (theme_directory / "index.theme").write_text(index_text(contexts_by_size, arguments.theme_name))
    draw_side_bar_names(theme_directory)
    print(f"wrote {written} icons from {len(converted)} of the installer's "
          f"icon files, {emblem_folders} emblem folders and "
          f"{len(ACTION_TEMPLATES) + len(ACTION_PICTURES)} toolbar icons into {theme_directory}")


if __name__ == "__main__":
    main()
