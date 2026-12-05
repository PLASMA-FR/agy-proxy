#pragma once
#include <QJsonArray>
#include <QJsonObject>
#include <QMainWindow>
#include <QPointer>
#include <functional>

class QCheckBox;
class QComboBox;
class QLabel;
class QLineEdit;
class QListWidget;
class QStackedWidget;
class QSystemTrayIcon;
class QTableWidget;
class QVBoxLayout;
class QPushButton;

class Window final : public QMainWindow {
  public:
    Window();
    ~Window() override;

  protected:
    void closeEvent(QCloseEvent *event) override;

  private:
    using Done = std::function<void(bool, const QByteArray &)>;
    void run(const QStringList &args, Done done);
    void refresh();
    void applySnapshot(const QJsonObject &snapshot);
    void setTheme(const QString &theme);
    void showAccounts();
    void showModels();
    void loadModels();
    void modelDetail();
    void nativeUsage();
    void manage(const QStringList &args);
    void launchSession(bool resume = false);
    void addAccount();
    void removeAccount();
    void syncService();
    void setLogin(bool enable);
    void openPage(int i);
    QWidget *page(const QString &title, const QString &subtitle, QVBoxLayout *&layout);
    QLabel *catalogLabel, *healthLabel, *detailLabel, *daemonLabel, *runtimeLabel, *identityLabel,
        *registrationsLabel, *quotaLabel, *overviewActivity, *notice, *modelStatus, *accountInfo,
        *settingsStatus;
    QStackedWidget *pages;
    QListWidget *nav, *accounts, *events;
    QLineEdit *search;
    QComboBox *provider, *theme;
    QCheckBox *notifications, *traySetting, *history, *login;
    QTableWidget *models, *buckets, *fields;
    QSystemTrayIcon *tray;
    QPushButton *discover, *add, *remove, *forget;
    QJsonObject data;
    QJsonArray catalog;
    bool reading = false;
    QString currentTheme;
};
