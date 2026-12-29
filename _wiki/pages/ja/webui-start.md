title: WebUI の起動
lead: WebUI を起動すると、ブラウザでソースフォルダのファイルを表示・検索できます。

## WebUI を起動する {#start data-alias="起動 開く ブラウザ ウェブ Web Start WebUI Open WebUI Browser Wafer-Web.exe"}

1. [メニュー](menu.md)の [**Process › Start WebUI**](commands-process.md#webui.start) を選択する

    Wafer WebUI のウィンドウが表示されます。

2. メニューの [**Process › Open WebUI Browser**](commands-process.md#webui.open_browser) を選択する

    ※ WebUI を起動していないときは、ブラウザは開きません。Viewer のメニューから選んだときは、**WebUI is not running** と表示されます。**WebUI is starting** と表示されたときは、少し待ってからもう一度選択してください。

ブラウザに WebUI の画面が表示されます。

※ 展開したフォルダの **Wafer-Web.exe** をダブルクリックしても起動します（ブラウザは開きません）。Viewer を開かずに、WebUI だけを使えます。

※ タスクバーの Wafer のアイコンを右クリックしたメニューの **Process** にも、**Start WebUI** と **Open WebUI Browser** があります。くわしくは「[Wafer の構成](structure.md#tray)」をご覧ください。

![メニューの Process › Start WebUI で Wafer WebUI のウィンドウが表示され、Process › Open WebUI Browser でブラウザに WebUI の画面が表示されるところ](webui_start)

## Wafer WebUI のウィンドウ {#window .stack data-alias="ウィンドウ 管理 アドレス URL ログ Open WebUI Browser Settings Restart All Menu Restart WebUI"}

WebUI を起動すると表示されるウィンドウです。WebUI を使っている間は開いておきます。

<figure><div class="shot"><img data-themed src="media/webui_window.webp" srcset="media/webui_window@2x.webp 2x" width="804" height="523" loading="lazy" alt="Wafer WebUI のウィンドウ。1 アドレス、2 Open WebUI Browser、3 Settings、4 Restart All、5 Menu、6 ログ"></div>
<figcaption><span><i class="n">1</i>アドレス</span><span><i class="n">2</i>Open WebUI Browser</span><span><i class="n">3</i>Settings</span><span><i class="n">4</i>Restart All</span><span><i class="n">5</i>Menu</span><span><i class="n">6</i>ログ</span></figcaption></figure>

- アドレス（1）：ブラウザで開く WebUI のアドレスです。初期設定では `http://127.0.0.1:8787` です。ほかの機器から表示できるようにすると、その下に、ほかの機器から開くアドレスも表示されます。くわしくは「[ほかの機器からの表示](webui-mobile.md#open)」をご覧ください。
- **Open WebUI Browser**（2）：ブラウザに WebUI の画面を表示します。ブラウザを閉じたときは、ここで開き直します。
- **Settings**（3）：**WebUI Settings** の画面を表示します。くわしくは「[ほかの機器からの表示](webui-mobile.md#settings)」をご覧ください。
- **Restart All**（4）：Wafer 全体を再起動します（メニューの [**Process › Restart All**](commands-process.md#win.restart_all) と同じ）。
- **Menu**（5）：Viewer のメニューの一部（**Process** など）と、このウィンドウだけのコマンド（WebUI だけを再起動する [**Process › Restart WebUI**](commands-process.md#webui.restart) など）を表示します。
- ログ（6）：WebUI の動きの記録です。

## WebUI を終了する {#quit data-alias="終了 閉じる 止める 停止 Quit All"}

Wafer WebUI のウィンドウを閉じると、WebUI が終了します。ブラウザのタブを閉じても、WebUI は終了しません。

※ Viewer の[メニュー](menu.md)か、Wafer WebUI のウィンドウの **Menu** の [**Process › Quit All**](commands-process.md#win.close_all) を選択すると、Wafer のすべてのプログラムが終了します。

※ Wafer WebUI のウィンドウを開いたまま **Quit All** で終了すると、次に **Wafer.exe** で起動したときに Wafer WebUI のウィンドウも表示されます。ブラウザは **Open WebUI Browser** で開きます。
