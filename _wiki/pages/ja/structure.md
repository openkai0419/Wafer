title: Wafer の構成
lead: Wafer は、Viewer・WebUI・Tray・Indexer の 4 つのプログラムで構成されています。

<figure class="full">
<div class="shot flow"><div class="map">
<img class="lines wide" data-themed src="media/map_wide.png" width="1018" height="644" alt=""><img class="lines tall" data-themed src="media/map_tall.png" width="320" height="682" alt="">
<div class="node n-tray"><img src="media/flow_tray.webp" srcset="media/flow_tray@2x.webp 2x" width="104" height="48" alt=""><b>Tray</b><small>全体を管理</small></div>
<div class="node n-viewer"><img src="media/flow_viewer.webp" srcset="media/flow_viewer@2x.webp 2x" width="210" height="147" alt=""><b>Viewer</b><small>ウィンドウで表示</small></div>
<div class="node n-webui"><img src="media/flow_webui.webp" srcset="media/flow_webui@2x.webp 2x" width="210" height="147" alt=""><b>WebUI</b><small>ブラウザーで表示</small></div>
<div class="node n-db"><img data-themed src="media/s_database.png" width="72" height="60" alt=""><b>データベース</b><small>ファイル情報</small></div>
<div class="node n-indexer"><img data-themed src="media/s_indexer.png" width="72" height="60" alt=""><b>Indexer</b><small>ファイル情報を収集</small></div>
<div class="node n-folder"><img data-themed src="media/s_folder.png" width="72" height="60" alt=""><b>フォルダ</b><small>画像・動画など</small></div>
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

ファイルを表示・検索するウィンドウです。複数のウィンドウを同時に表示できます。

[メニュー](menu.md)の **Process › Open Viewer** を選択すると、ウィンドウを追加できます。

![Viewer を 2 つ表示したところ](windows)

## Viewer の画面 {#panels .stack data-alias="パネル 画面 部分 名前 Toolbar FolderTree Search GridViewer FileViewer MetaViewer"}

Viewer の画面は、いくつかのパネルでできています。パネルごとに、表示する内容や操作が違います。

初期設定では、次の 6 つのパネルが表示されます。

※ パネルの配置は変更できます。くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

<figure><div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" loading="lazy" alt="Viewer の画面。1 Toolbarパネル、2 FolderTreeパネル、3 Searchパネル、4 GridViewerパネル、5 FileViewerパネル、6 MetaViewerパネル"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbarパネル</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">FolderTreeパネル</a></span><span><i class="n">3</i><a href="panel-search.md">Searchパネル</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewerパネル</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewerパネル</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewerパネル</a></span></figcaption></figure>

## WebUI {#webui data-alias="ウェブ ブラウザ スマホ スマートフォン 携帯 タブレット Open WebUI"}

ブラウザーでファイルを表示・検索できます。メニューの **Process › Open WebUI** を選択すると、ブラウザーに表示されます。

※ 初期設定では、Wafer を起動しているパソコンだけで表示できます。スマートフォンなどで表示するには、設定の変更が必要です。

![WebUI をパソコンとスマートフォンで表示したところ](webui)

## Tray {#tray data-alias="トレイ 常駐 タスクバー 通知領域 アイコン バックグラウンド"}

Windows のタスクバーに常駐し、Viewer・WebUI・Indexer と通信して、Wafer 全体を管理します。Viewer をすべて閉じても終了しません。

Wafer のアイコンは、タスクバー右端の通知領域にあります。クリックすると、Viewer の表示／非表示を切り替えられます。

右クリックすると、メニューが表示されます。Viewer のメニューのうち、Widgets・Workspace・Process・Setting を選択できます。

※ アイコンが見えないときは、通知領域の ^ をクリックします。

![タスクバーの Wafer のアイコンを右クリックして、メニューを表示したところ](tray)

## Indexer {#indexer data-alias="インデクサ インデックス 収集 記録 データベース 自動 更新"}

[追加したフォルダ](folders.md)のファイル情報を収集し、データベースに記録します。ファイルを追加・変更すると、自動で収集し直します。画面は表示されません。

※ Indexer は、Tray が動いているあいだだけ動きます。

## Wafer を終了する {#quit data-alias="終了 閉じる 止める やめる Quit All 再起動 Restart"}

メニューの **Process › Quit All** を選択すると、すべてのプログラムが終了します。

※ Viewer の閉じるボタンをクリックした場合は、その Viewer だけが終了します。

![Process メニューの Quit All](quit)
