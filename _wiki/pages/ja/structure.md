title: Wafer の構成
lead: Wafer は Viewer・WebUI・Tray・Indexer の 4 つのプログラムで構成されています。

<figure class="full">
<div class="shot flow"><div class="map">
<img class="lines wide" data-themed src="media/map_wide.png" width="904" height="597" alt=""><img class="lines tall" data-themed src="media/map_tall.png" width="320" height="682" alt="">
<div class="node n-tray"><img src="media/flow_tray.webp" srcset="media/flow_tray@2x.webp 2x" width="104" height="48" alt=""><b>Tray</b><small>全体を管理</small></div>
<div class="node n-viewer"><img src="media/flow_viewer.webp" srcset="media/flow_viewer@2x.webp 2x" width="210" height="147" alt=""><b>Viewer</b><small>ウィンドウで表示</small></div>
<div class="node n-webui"><img src="media/flow_webui.webp" srcset="media/flow_webui@2x.webp 2x" width="210" height="147" alt=""><b>WebUI</b><small>ブラウザで表示</small></div>
<div class="node n-db"><img data-themed src="media/s_database.png" width="72" height="60" alt=""><b>データベース</b><small>ファイルの情報</small></div>
<div class="node n-indexer"><img data-themed src="media/s_indexer.png" width="72" height="60" alt=""><b>Indexer</b><small>ファイルの情報を収集</small></div>
<div class="node n-folder"><img data-themed src="media/s_folder.png" width="72" height="60" alt=""><b>フォルダ</b><small>ファイル</small></div>
<small class="t1">通信</small>
<small class="t2">通信</small>
<small class="t3">通信</small>
<small class="r1">読み取り</small>
<small class="r2">読み取り</small>
<small class="w">記録</small>
<small class="f">変更を検知</small>
</div></div>
</figure>

## Viewer {#viewer data-alias="ビューワ ビューアー ウィンドウ 複数 開く Open Viewer"}

ファイルを表示・検索するウィンドウです。複数のウィンドウを同時に表示できます。[メニュー](menu.md)の [**Process › Open Viewer**](commands-process.md#ws.open_viewer) を選択すると、ウィンドウが追加されます。

※ Viewer の画面について、くわしくは「[ファイルの表示](view.md#panels)」をご覧ください。

![Viewer を 2 つ表示したところ](windows)

## WebUI {#webui data-alias="ウェブ ブラウザ スマホ スマートフォン 携帯 タブレット Start WebUI"}

ブラウザでファイルを表示・検索できます。メニューの [**Process › Start WebUI**](commands-process.md#webui.start) で起動し、[**Process › Open WebUI Browser**](commands-process.md#webui.open_browser) を選択すると、ブラウザに表示されます。くわしくは「[WebUI の起動](webui-start.md)」をご覧ください。

※ 初期設定では Wafer を起動しているパソコンだけで表示できます。スマートフォンなどで表示するには設定の変更が必要です。くわしくは「[ほかの機器からの表示](webui-mobile.md)」をご覧ください。

![WebUI をパソコンとスマートフォンで表示したところ](webui)

## Tray {#tray data-alias="トレイ 常駐 タスクバー 通知領域 アイコン バックグラウンド"}

Windows のタスクバーに常駐し、Viewer・WebUI・Indexer と通信して Wafer 全体を管理します。Viewer をすべて閉じても終了しません。

Wafer のアイコンはタスクバー右端の通知領域にあります。クリックすると Viewer の表示と最小化を切り替えられます。右クリックすると、[Widgets](commands-widgets.md)・[Workspace](commands-workspace.md)・[Process](commands-process.md)・[Setting](commands-setting.md) の項目が並んだメニューが表示されます。

※ アイコンが見えないときは通知領域の ^ をクリックします。

![タスクバーの Wafer のアイコンを右クリックしてメニューを表示したところ](tray)

## Indexer {#indexer data-alias="インデクサ インデックス 収集 記録 データベース 自動 更新"}

[ソースフォルダ](folders.md)（Wafer に追加したフォルダ）のファイルの情報を収集し、データベースに記録します。ファイルを追加・変更すると自動で収集し直します。画面は表示されません。

※ Tray が終了すると Indexer も終了します。

## Wafer を終了する {#quit data-alias="終了 閉じる 止める やめる Quit All 再起動 Restart"}

[メニュー](menu.md)の [**Process › Quit All**](commands-process.md#win.close_all) を選択すると、すべてのプログラムが終了します。

※ Viewer の閉じるボタンをクリックした場合は、その Viewer だけが終了します。

![Process Menu の Quit All](quit)
