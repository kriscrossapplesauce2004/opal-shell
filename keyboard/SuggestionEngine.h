#pragma once
#include <QObject>
#include <QHash>
#include <QStringList>

class SuggestionEngine : public QObject {
    Q_OBJECT
    Q_PROPERTY(QStringList suggestions READ suggestions NOTIFY changed)
    Q_PROPERTY(int currentPrefixBytes READ currentPrefixBytes NOTIFY changed)
    Q_PROPERTY(QString currentPrefix READ currentPrefix NOTIFY changed)
    Q_PROPERTY(bool autoCorrectReady READ autoCorrectReady NOTIFY changed)
    Q_PROPERTY(QString autoCorrectWord READ autoCorrectWord NOTIFY changed)
public:
    explicit SuggestionEngine(QObject *parent = nullptr);
    QStringList suggestions() const { return candidates; }
    int currentPrefixBytes() const { return prefixBytes; }
    QString currentPrefix() const { return prefix; }
    bool autoCorrectReady() const { return correctionReady; }
    QString autoCorrectWord() const { return correctionWord; }
    Q_INVOKABLE void updateContext(const QString &text, int cursorByte, bool sensitive, int purpose);
    Q_INVOKABLE void updateEditorContext(const QString &text, int cursorCharacters, bool sensitive, int purpose);
    Q_INVOKABLE void noteAccepted(const QString &word);
    // Rank dictionary words that match a traced glide key sequence.
    Q_INVOKABLE QStringList glideCandidates(const QString &keySequence) const;
signals:
    void changed();
private:
    static int distanceAtMostOne(const QString &left, const QString &right);
    static QString previousWord(const QString &text);
    QStringList words;
    QHash<QString, QString> typos;
    QStringList candidates;
    QString prefix;
    int prefixBytes = 0;
    bool correctionReady = false;
    QString correctionWord;
    QHash<QString, int> accepted;
};
