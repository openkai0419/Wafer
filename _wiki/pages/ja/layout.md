title: 画面レイアウトの変更
lead: パネルの配置とサイズを変更し、保存して切り替えられます。

## パネルのサイズを変更する {#resize data-alias="サイズ 幅 高さ 広げる 狭める つまみ 境目 ドラッグ"}

パネルとパネルの間にある、点が並んだつまみをドラッグすると、両側のパネルのサイズが変わります。

※ [GridViewer Panel](panel-grid.md) のレイアウト（**Justified** など）は、画面レイアウトとは別の設定です。くわしくは「[GridViewer Panel](panel-grid.md#layout)」をご覧ください。

![GridViewer Panel と FileViewer Panel の間のつまみを左へドラッグし、FileViewer Panel を広げるところ](layout_resize)

## パネルを表示する・隠す {#show data-alias="表示 隠す 開く 閉じる 出す パネル Panel Menu Edit Layout Log 別のウィンドウ"}

1. [Toolbar Panel](panel-toolbar.md) の **Edit Layout** ボタン（下の段の左から 4 つ目）をクリックする

    Panel Menu が表示されます。

    ※ [メニュー](menu.md)の [**Panel**](commands-panel.md) と同じ中身です。

2. 表示するパネル（動画では **Builtin** の下の [**Log**](panel-log.md)）をクリックする

チェックが付き、パネルが別のウィンドウで表示されます。

※ Panel Menu で、Viewer のウィンドウに並んでいるパネル（GridViewer Panel など）の項目をクリックすると、そのパネルが隠れ、ほかのパネルが広がります。チェックは、Viewer のウィンドウか別のウィンドウに置いてあるパネルに付くので、隠しても外れません。もう一度クリックすると元の場所に戻ります。

※ 別のウィンドウのパネルは、Panel Menu の項目をもう一度クリックするか、そのウィンドウの右上の × で閉じます。

![Toolbar Panel の Edit Layout ボタンで Panel Menu を表示し、Log をクリックすると、Log Panel が別のウィンドウで表示されるところ](layout_show)

## パネルを編集する {#edit data-alias="移動 配置 並べ替え 動かす ドラッグ 名前 Edit Mode 編集 別のウィンドウ Reset Panel Layout Reset Floating Position 初期設定 元に戻す"}

1. Toolbar Panel の **Edit Layout** ボタンをクリックする
2. Panel Menu の [**Edit Mode**](commands-panel.md#win.toggle_layout_mode) をクリックする

    各パネルの上に、パネルの名前の行が表示されます。

3. 移動するパネルの名前の行を、置きたい場所へドラッグする

    ※ Viewer のウィンドウの外へドラッグすると、そのパネルは別のウィンドウになります。別のウィンドウのパネルも、名前の行を Viewer のウィンドウの中へドラッグすると並べられます。

4. もう一度 **Edit Layout** ボタンをクリックする
5. **Edit Mode** をクリックする

パネルが移動した配置で固定されます。

※ 配置を初期設定に戻すには、Panel Menu の [**Reset Panel Layout**](commands-panel.md#panel.reset_layout) をクリックします。別のウィンドウのパネルが画面の外に出てしまったときは、[**Reset Floating Position**](commands-panel.md#panel.reset_floating) をクリックします。

![Edit Mode で MetaViewer Panel の名前の行を Folder Tree Panel の下へドラッグし、Edit Mode を終えるところ](layout_edit)

## 1 つのパネルだけを表示する {#solo data-alias="単独 最大化 ひとつ 1 つ Space ソロ Solo 広く いっぱい"}

GridViewer Panel・[FileViewer Panel](panel-content-viewer.md)・[Mapping Panel](panel-mapping.md) にカーソルを合わせて Space キーを押すと、そのパネルだけがウィンドウいっぱいに表示されます。もう一度押すと元に戻ります。

![GridViewer Panel で Space キーを押すと GridViewer Panel だけが表示され、もう一度押すと元に戻るところ](layout_solo)

## レイアウトを保存する・切り替える {#save data-alias="保存 切り替え 呼び出す プリセット UI Save current Restore Window pos 上書き 名前の変更 削除"}

1. Toolbar Panel の **UI** ボタン（上の段の左から 2 つ目）をクリックする

    保存した画面レイアウトの一覧が表示されます。

2. **Save current** をクリックする

今の画面レイアウトが「UI 1」のような名前で、**Save current** の下に並びます。

一覧の名前をクリックすると、その画面レイアウトに切り替わります。

※ 名前の右のボタンで、上書き（フロッピーの印）・名前の変更（鉛筆の印）・削除（ごみ箱の印）ができます。

※ GridViewer Panel のサムネイルのサイズとレイアウト（**Justified** など）、FileViewer Panel の表示と再生の設定（見開き・音量など）も、一緒に保存されます。

※ ウィンドウの位置とサイズ、[**Always on Top**](commands-widgets-window.md#win.toggle_always_on_top)（いつも手前に表示する設定）のオン／オフも保存されますが、一覧から切り替えたときに戻るのは、一覧の下の **Restore Window pos** にチェックを付けたときだけです。メニューの [**Workspace › Apply UI Preset**](commands-workspace.md#ui_preset.apply) で切り替えたときは、このチェックに関係なく、初期設定では戻ります。

※ Viewer のウィンドウを閉じると、そのときの配置が記憶され、次に開くと同じ配置で表示されます（一覧は変わりません）。

![Toolbar Panel の UI で Save current をクリックして UI 1 を保存し、保存してあった Gallery をクリックしてレイアウトを切り替えるところ](layout_save)
