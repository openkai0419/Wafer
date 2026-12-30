title: Update Panel
lead: 新しい Wafer があるかを確かめ、更新の内容を読んで、Wafer を更新します。

## Update Panel の画面 {#screen data-alias="画面 見かた 表示 開く 更新 アップデート 新しいバージョン 最新 リリースノート 自動 起動時 確認 Check for updates on startup"}

Wafer の新しい版があると、[Viewer](structure.md) を起動したときに Update Panel が自動で表示されます。自分で確かめるときは、[メニュー](menu.md)の [**Setting › Check for Updates**](commands-setting.md#update.check) を選択すると表示されます。

- 回転矢印のアイコン（1）：新しい版があるかを、もう一度確かめます。
- **Download Update**（2）：新しい版をダウンロードします。
- **Skip until next version**（3）：今回の新しい版を見送ります。次の版が出るまで、起動したときに Update Panel が表示されなくなります。
- **Remind Me Later**（4）：Update Panel を閉じます。次に起動したときに、また表示されます。

**Latest** は最新の版、**Published** はその公開日時、**Current** は今使っている版です。中央の欄には、新しい版の変更点が英語で表示されます。使っている Wafer が最新のときは、**Up to Date** と表示されます。

※ 起動したときに確かめないようにするには、**Check for updates on startup** のチェックを外します。

![Update Panel。回転矢印のアイコン（1）、Download Update（2）、Skip until next version（3）、Remind Me Later（4）](update_screen)

## Wafer を更新する {#run data-alias="更新 アップデート ダウンロード 適用 再起動 Download Update Restart to Update Cancel Download 進み具合 設定 残る"}

1. **Download Update** をクリックする

    ダウンロードが始まり、進み具合が表示されます。その間も Wafer を使えます。

    ※ 中止するときは **Cancel Download** をクリックします。

2. **Update v0.10.0 is ready** のように表示されたら、**Restart to Update** をクリックする

Wafer が終了し、更新してからもう一度起動します。開いていた Viewer のウィンドウもすべて開き、**Updated to v0.10.0** のように表示されます。

※ **Restart to Update** をクリックするまでは、今の版のまま使えます。クリックせずに [**Process › Quit All**](commands-process.md#win.close_all) で Wafer を終了したときは、次に **Wafer.exe** で起動したときに更新されます。

※ [Viewer の閉じるボタン](structure.md#quit)をクリックしただけのときは、[Tray](structure.md#tray) など、Wafer のほかのプログラムが動いたままです。次に **Wafer.exe** で起動すると、15 秒ほどあとに **Close them now to finish updating** と書かれた画面が表示されます。**OK** をクリックすると、動いているプログラムが終了し、更新されます。

※ 設定・データベース・拡張機能は残ります。

※ 新しい版によっては、拡張機能のインストールがもう一度必要なことがあります。更新のあとに使えなくなった拡張機能があるときは、[Plugin Manager Panel](panel-plugin-manager.md) で、**Install** か **Setup** と表示されている[拡張機能をインストール](extensions.md#install)してください。

![Download Update をクリックし、ダウンロードが終わってから Restart to Update をクリックすると、Wafer が終了するところ](update_run)

## 更新できないとき {#trouble data-alias="失敗 エラー できない 手動 押せない 灰色 Go to Download Use git pull instead Update check failed Update failed オフライン ネットワーク"}

| 表示 | 理由 | 操作 |
|---|---|---|
| **Update check failed** | インターネットに接続できないなど、新しい版があるかを確かめられなかった | 接続を確かめてから、回転矢印のアイコンをクリックする |
| **cached result** | 接続できず、前に確かめた結果を表示している | 接続を確かめてから、回転矢印のアイコンをクリックする |
| **Download Update** の代わりに **Go to Download** | 新しい版が、Update Panel での更新に対応していない | **Go to Download** をクリックし、開いたページから ZIP ファイルをダウンロードする。[**Process › Quit All**](commands-process.md#win.close_all) で Wafer を終了してから、ZIP ファイルを展開し、新しいフォルダの **Wafer.exe** をダブルクリックする。設定とデータベースは残り、拡張機能はインストールし直す |
| **Download Update** の代わりに **Use git pull instead** | Git で取得したソースコードから起動している | ソースコードのフォルダで `git pull` を実行する |
| **Update failed. Previous version was restored** | 更新の途中で失敗し、前の版に戻った | もう一度 **Download Update** からやり直す |

※ 新しいフォルダの Wafer では、自分で追加した拡張機能を、前のフォルダの **extensions** から新しいフォルダの **extensions** にコピーしてください。

※ ダウンロードに失敗したときは、エラーの内容が表示されます。回転矢印のアイコンをクリックしてから、もう一度 **Download Update** をクリックしてください。

※ 何度も失敗するときは、「[フィードバック・不具合の報告](feedback.md)」をご覧になり、お知らせください。
