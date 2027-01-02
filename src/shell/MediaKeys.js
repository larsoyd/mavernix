// the shell's action for a volume, light or media key, "" for any other
// whoever holds the compositor's shortcuts back passes these on by hand

.pragma library

const actions = {
    [Qt.Key_VolumeUp]: "volume_up", [Qt.Key_VolumeDown]: "volume_down", [Qt.Key_VolumeMute]: "volume_mute",
    [Qt.Key_MonBrightnessUp]: "brightness_up", [Qt.Key_MonBrightnessDown]: "brightness_down",
    [Qt.Key_MediaPlay]: "media_play_pause", [Qt.Key_MediaTogglePlayPause]: "media_play_pause",
    [Qt.Key_MediaNext]: "media_next", [Qt.Key_MediaPrevious]: "media_previous"
}
function actionOf(key) {
    return actions[key] ?? ""
}

const modifiers = [Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta, Qt.Key_Super_L, Qt.Key_Super_R,
                   Qt.Key_CapsLock]
function isModifier(key) {
    return modifiers.includes(key)
}
