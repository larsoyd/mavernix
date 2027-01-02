// every row of every pane by its words, so that the search finds it before its pane is made

#pragma once

#include <QList>
#include <QString>
#include <QStringList>
#include <QVariantMap>

#include <functional>

class Choices;

struct Setting
{
    const char* pane;
    // the row's words in [settings.words], and without them
    const char* word;
    const char* fallback;
    // other names for it, each on its own
    const char* also = "";
    // what to call it where the row's own words say too little, NAME_found in [settings.words]
    const char* title = "";
    // what the desktop must have for the row to be there, as has_what_it_needs() reads it
    const char* needs = "";
};

// "bar NAME" is an item of the menu bar, "screens" more than one, else a TABLE.KEY that is on or set
bool has_what_it_needs(const Choices& choices, const QString& needs, int screens);

const QList<Setting>& all_settings();

struct FoundSetting
{
    QString pane;
    QString title;
    // as it reads in the pane, on one line
    QString row;
};

// the settings of these panes that hold the text, the ones that begin with it first
// has is asked about what a setting needs, without it all are there
QList<FoundSetting> find_settings(const QVariantMap& words, const QStringList& panes, const QString& text,
    const std::function<bool(const QString& needs)>& has = {});
