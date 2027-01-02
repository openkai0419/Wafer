title: Toolbar Panel
lead: メニュー・設定・フォルダの追加のボタンが並んでいます。画面レイアウト・選択しているフォルダ・検索条件を保存して、切り替えることもできます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><b>Toolbar Panel</b></span><span><i class="n">2</i><a href="panel-folder-tree.md">Folder Tree Panel</a></span><span><i class="n">3</i><a href="panel-search.md">Search Panel</a></span><span><i class="n">4</i><a href="panel-grid.md">GridViewer Panel</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewer Panel</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewer Panel</a></span></figcaption>
</figure>

## ボタンの働き {#buttons data-alias="アイコン ツールバー 上の段 下の段 三本線 歯車 時計 All Menu Settings Process Edit Layout Open Wiki ヘルプ はてな ? Add Folder Query Recent UI Path Filter バー 進み具合 収集"}

アイコンだけのボタンにカーソルを合わせると、ボタンの名前が表示されます。

![Toolbar Panel のボタン。上の段は左から Recent（1）、UI（2）、Path（3）、Filter（4）。下の段は左から All Menu（5）、Settings（6）、Process（7）、Edit Layout（8）、Open Wiki（9）、右端に Add Folder（10）、Query（11）](toolbar_buttons)

| ボタン | クリックすると表示されるもの |
|---|---|
| **Recent**（1） | 最近使った Workspace（ウィンドウごとの画面レイアウト・フォルダ・検索条件） |
| **UI**（2） | 保存した画面レイアウト |
| **Path**（3） | 保存したフォルダ |
| **Filter**（4） | 保存した検索条件 |
| **All Menu**（5） | Wafer の[メニュー](menu.md) |
| **Settings**（6） | Setting Menu（メニューの [**Setting**](commands-setting.md)） |
| **Process**（7） | Process Menu（メニューの [**Process**](commands-process.md)） |
| **Edit Layout**（8） | Panel Menu（メニューの [**Panel**](commands-panel.md)） |
| **Open Wiki**（9） | この wiki（ブラウザで開く） |
| **Add Folder**（10） | 追加するフォルダを選択する画面 |
| **Query**（11） | Query Menu（メニューの [**Query**](commands-query.md)） |

※ ファイルの情報を収集している間は、上の段と下の段の間に、進み具合のバーが表示されます。くわしくは「[フォルダの追加](folders.md#progress)」をご覧ください。

※ Toolbar Panel は、Panel Menu の **Toolbar** で隠せます。戻すときは、GridViewer Panel を右クリックして、メニューの [**Panel › Toolbar**](commands-panel.md#panel.toggle_toolbar) を選択します。場所とサイズの変更について、くわしくは「[画面レイアウトの変更](layout.md)」をご覧ください。

## 選択しているフォルダを保存する・切り替える {#path data-alias="Path パス プリセット 保存 呼び出す お気に入り ブックマーク 登録 フォルダ データベース Save current Path Preset"}

よく見るフォルダを保存しておくと、クリックするだけで表示できます。

1. [Folder Tree Panel](panel-folder-tree.md) で、保存するフォルダを選択する
2. **Path** をクリックする

    保存したフォルダの一覧が表示されます。

3. **Save current** をクリックする

選択しているフォルダが、「Path 1」のような名前で **Save current** の下に並びます。名前をクリックすると、保存したフォルダが選択されます。

※ 別の[データベース](folders.md#database)のフォルダを保存してあるときは、データベースも切り替わります。

※ ほかの場所をクリックすると、一覧が閉じます。

![Toolbar Panel の Path で Save current をクリックして Path 1 を保存し、保存してあった Animals をクリックして、選択するフォルダを切り替えるところ](toolbar_path)

## 画面レイアウトと検索条件も保存する {#presets data-alias="プリセット 保存されるもの Restore Window pos Restore Sort Replace Append UI Filter"}

**UI** と **Filter** も、**Path** と同じように **Save current** で保存し、名前をクリックして切り替えられます。切り替えるときの設定は、一覧の下にあります。

| ボタン | 保存されるもの | 切り替えるときの設定 |
|---|---|---|
| **UI** | パネルの配置とサイズ、ウィンドウの位置とサイズ、[**Always on Top**](commands-widgets-window.md#win.toggle_always_on_top) のオン／オフ、GridViewer Panel のレイアウトとサムネイルサイズなどの表示の設定、FileViewer Panel の表示と再生の設定（見開き・音量など）、そのほかのパネルの表示の設定 | **Restore Window pos**：ウィンドウの位置とサイズ、**Always on Top** も切り替える（初期設定はオフ） |
| **Path** | データベース、選択しているフォルダ、Folder Tree Panel でのフォルダの開閉の状態 | なし |
| **Filter** | [Search Panel](panel-search.md) の検索条件とソート、[**Query › Contained Order**](commands-query.md#contained-order) の設定 | **Restore Sort**：ソートと **Query › Contained Order** も切り替える（初期設定はオン）<br>**Replace**：今の検索条件と入れ替える（初期設定）<br>**Append**：今の検索条件を残したまま加える |

※ **Filter** は、Search Panel の **Filter** とは別のボタンです。

※ 保存する手順について、くわしくは「[画面レイアウトの変更](layout.md#save)」と「[検索・絞り込み](search.md#preset)」をご覧ください。

## 保存したものを変更する・削除する {#change data-alias="上書き 名前の変更 リネーム 削除 消す Overwrite Rename Delete フロッピー 鉛筆 ごみ箱"}

**UI**・**Path**・**Filter** の一覧では、名前の右のボタンで、今の状態での上書き（フロッピーの印）・名前の変更（鉛筆の印）・削除（ごみ箱の印）ができます。

※ 上書きと削除は、確認の画面を表示せずにすぐ行います。

※ 保存したものは、Viewer のすべてのウィンドウで使えます。

## Workspace を開く {#recent data-alias="Recent 最近 ワークスペース 履歴 ウィンドウ 複数 もう 1 つ 新しいウィンドウ New workspace Open 名前 Workspace Slot"}

Workspace は、[Viewer](structure.md#viewer) のウィンドウごとの画面レイアウト・選択しているフォルダ・検索条件をまとめたものです。ウィンドウを閉じると自動で保存されます。

**Recent**（時計の印）をクリックすると、最近使った Workspace が、開いているものも含めて 8 つまで並びます。クリックした Workspace が、別のウィンドウで開きます。

**New workspace** をクリックすると、今の画面レイアウトとデータベースのまま、新しい Workspace が別のウィンドウで開きます。選択しているフォルダと検索条件は引き継がれません。

※ **Open** と付いているのは、もう開いている Workspace です。クリックすると、そのウィンドウが前に表示されます。左に線が付いているのは、今のウィンドウの Workspace です。

※ 初めは「Photos / 2025 City」のように、データベースとフォルダの名前で並びます。鉛筆の印で名前を付けられ、ごみ箱の印で一覧から削除できます。開いている Workspace は削除できません。

![Toolbar Panel の Recent をクリックし、New workspace と最近使った Workspace が表示されたところ](toolbar_recent)
