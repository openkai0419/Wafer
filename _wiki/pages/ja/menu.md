title: メニューの使い方
lead: Wafer のほとんどの操作はメニューから呼び出せます。

## メニューを表示する {#open data-alias="メニューを開く 出す 右クリック 右クリックメニュー ハンバーガー 三本線 All Menu menu"}

Viewer の左上にある [Toolbar Panel](panel-toolbar.md) のメニューボタンをクリックすると、メニューが表示されます。ファイルが並ぶ [GridViewer Panel](panel-grid.md) と、ファイルを大きく表示する [FileViewer Panel](panel-content-viewer.md) では、右クリックでも同じメニューを表示できます。

※ フォルダが並ぶ [Folder Tree Panel](panel-folder-tree.md) では、右クリックでフォルダ用のメニューが表示されます。

※ メニューの呼び出しは、ほかのボタンやキーに割り当てることもできます。くわしくは「[操作の割り当て](bindings.md)」をご覧ください。

![メニューボタンをクリックしてメニューを表示したところ](menu)

## 項目を選択する {#choose data-alias="サブメニュー 選択 たどる 矢印 表記 見方"}

1. メニューの **Widgets** にカーソルを合わせる

    下の階層の項目が表示されます。

2. **Plugin Manager** をクリックする

[Plugin Manager Panel](panel-plugin-manager.md) が表示されます。

※ この wiki では、選択する順に「›」で区切って [**Widgets › Plugin Manager**](commands-widgets.md#setting.plugin_manager) と書きます。

![メニューの Widgets を開き、Plugin Manager を選択するところ](menu_choose)

## オプションを指定して実行する {#options data-alias="オプション 右端 ボタン Execute Save Reset Cancel 保存 設定"}

1. 項目（例：**Widgets › GridViewer › AutoScroll**）の右にある四角形のボタン（1）をクリックする

    オプションの画面が表示されます。

    ※ ボタンは、オプションのある項目にだけあります。

2. オプションを変更する

    ※ **Reset** をクリックすると、画面のオプションが初期値に戻ります。

3. **Execute**（2）をクリックする

    ※ オプションは保存されず、画面も閉じません。

そのオプションで 1 回だけ実行されます。

※ **Save**（3）をクリックすると、オプションが保存されて画面が閉じ、次からはそのオプションで実行されます。**Save** では実行されません。

※ 画像は **AutoScroll** のオプションです。それぞれのオプションについて、くわしくは「[Widgets › GridViewer Commands](commands-widgets-gridviewer.md#grid.toggle_autoscroll)」をご覧ください。

![Widgets › GridViewer の AutoScroll の項目と、そのオプションの画面。1 は項目の右にある四角形のボタン、2 は Execute、3 は Save](menu_options)

## メニューの項目 {#items data-alias="File Selection Query Widgets Panel Workspace Process Setting 項目 一覧 種類"}

| 項目 | 内容 |
|---|---|
| [File](commands-file.md) | ファイルの表示、コピー、名前の変更など |
| [Selection](commands-selection.md) | 選択したファイルの表示、マーク、名前の一括変更、ファイル情報の再収集 |
| [Query](commands-query.md) | 検索・絞り込み・並べ替え |
| [Widgets](commands-widgets.md) | パネルごとの機能、Plugin Manager Panel など管理用のパネルの表示 |
| [Panel](commands-panel.md) | パネルの表示／非表示、画面レイアウトの変更 |
| [Workspace](commands-workspace.md) | ウィンドウの画面レイアウト、データベースとフォルダ、検索の保存と切り替え |
| [Process](commands-process.md) | Viewer・WebUI の起動、Wafer の再起動と終了 |
| [Setting](commands-setting.md) | 操作の割り当て、表示言語などの設定、更新の確認 |
