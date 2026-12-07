// a name under an icon in the app grid, placed by its baseline

import QtQuick
import "ThemeValues.js" as ThemeValues

Text {
    required property var appGrid
    required property real baselineY

    anchors.horizontalCenter: parent.horizontalCenter
    width: parent.width - 8
    horizontalAlignment: Text.AlignHCenter
    elide: Text.ElideRight
    y: baselineY - baselineOffset
    color: ThemeValues.color(appGrid.looks.label_color ?? "#ffffff")
    font.family: appGrid.theme.fonts.app_grid_label.family
    font.pixelSize: appGrid.theme.fonts.app_grid_label.size
    font.bold: appGrid.theme.fonts.app_grid_label.bold ?? false
    style: appGrid.looks.label_shadow_color !== undefined ? Text.Raised : Text.Normal
    styleColor: ThemeValues.color(appGrid.looks.label_shadow_color ?? "#00000000")
}
