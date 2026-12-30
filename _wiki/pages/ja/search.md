title: 検索・絞り込み
lead: 収集したファイルの情報から、ファイルを検索して絞り込み、ソートできます。

## フォルダで絞り込む {#folder data-alias="フォルダ 選択 範囲 複数 まとめて サブフォルダ 中のフォルダ Ctrl Shift Folder Tree Include Subfolders"}

[Folder Tree Panel](panel-folder-tree.md) でフォルダをクリックすると、そのフォルダのファイルが [GridViewer Panel](panel-grid.md) に表示されます。

複数のフォルダを表示したいときは、Ctrl + クリックでフォルダを足します。Shift + クリックでは、間のフォルダもまとめて選択できます。

※ 初期設定では、下の階層のファイルも表示されます。[メニュー](menu.md)の [**Query › Include Subfolders**](commands-query.md#qry.toggle_include_subfolders) で切り替えられます。

※ GridViewer Panel・FileViewer Panel・Mapping Panel のどれかにカーソルを合わせて S キー・W キーを押すと同じ階層の次・前のフォルダ、A キー・D キーを押すと上・下の階層のフォルダを選択できます（Folder Tree Panel にカーソルを合わせたときは効きません）。くわしくは「[Widgets › FolderTree Commands](commands-widgets-foldertree.md#ft.next_folder)」をご覧ください。

![Folder Tree Panel で 2025 Flowers をクリックし、Ctrl + クリックで 2024 Coast を足すと、GridViewer Panel のファイルが変わるところ](search_folder)

## 項目を選択して文字で検索する {#text data-alias="検索 キーワード 探す 入力 除外 マイナス カンマ 区切り 複数の語 項目 キー 範囲 ファイル名だけ name path 件数 Filter Search"}

**path**（フォルダ名とファイル名）や **name**（ファイル名）など、ファイルの情報の種類（項目）を選択して、文字で検索できます。

1. [Search Panel](panel-search.md) の入力欄の左の **Filter** をクリックする

    ※ 初期設定では **path** から探します。項目を変えないときは、手順 4 の入力だけで探せます。

2. 表示された画面の **Search keys...** の欄の下の一覧で、項目をクリックする

    ※ クリックした項目は、チェックが付いた状態で、**Search keys...** の欄の上の枠に加わります。もう一度クリックすると、枠から外れます。

3. 上の枠の中で、探さない項目をクリックして、チェックを外す

    ※ 枠の項目は、クリックするたびにチェックが付く・外れるが切り替わります。× をクリックすると、枠から外れます。チェックが 1 つもないと、ファイルは表示されません。画面の外をクリックすると、画面が閉じます。

4. 入力欄（**Enter search terms...**）に文字を入力する

    ※ 初期設定では、「,」で区切ると、すべての語を同じ 1 つの項目の中に含むファイルが表示されます。語の頭に「-」を付けると、その語を含むファイルが除かれます。

選択しているフォルダのファイルのうち、チェックを付けた項目が入力に合うものだけが表示されます。動画では **name** を足して **path** のチェックを外し、ファイル名だけから探しています。

※ 英字の大文字と小文字は区別されます。区別しない方法は、このページの「検索のしかたを変える」をご覧ください。

※ 項目の右の数字は、選択しているフォルダの中で、その項目があるファイルの数です。太字の見出しの右の数字は、その中の項目の数です。それぞれの項目について、くわしくは「[ファイル情報の収集](metadata.md#view)」をご覧ください。

![Search Panel の Filter で name を足して path のチェックを外し、photo_12 と入力すると、ファイル名に photo_12 を含むファイルに絞り込まれるところ](search_text)

## 検索のしかたを変える {#options data-alias="歯車 設定 オプション 大文字 小文字 区別 GLOB LIKE AND OR すべて どれか"}

入力欄の左の歯車をクリックすると、**Text Filter Options** の画面が表示されます。

プルダウンの選択肢（1）から、文字の合わせかたを選択します。初期設定の **GLOB** では、英字の大文字と小文字を区別し、`*` は 0 文字以上のどんな文字にも、`?` はどれか 1 文字に合います。**LIKE** では、大文字と小文字を区別せず、`*` と `?` もふつうの文字として探します。

**AND**・**OR**（2）で、「,」で区切った語をすべて同じ 1 つの項目の中に含むファイル（**AND**、初期設定）か、どれかを含むファイル（**OR**）かを選択します。条件の行どうしのつなぎ方（「条件を組み合わせる」）とは別の設定です。

※ **GLOB** では `[` `]` も特別な文字です。`[` を含む名前は **LIKE** で探します。

※ 画像では、開いたプルダウンの選択肢を、画面の右に並べています。

※ 条件の行を増やしたとき（「条件を組み合わせる」）は、歯車は行ごとにあり、設定はその行にだけ効きます。＋ で足した行は、上の行の設定で始まります。

![Search Panel の歯車で表示した画面。プルダウンの選択肢 GLOB と LIKE（1）と、AND・OR（2）](search_gear)

## 条件を組み合わせる {#combine data-alias="条件 追加 組み合わせ AND OR NOT 除外 複数 行 Mark Color Datetime Regex 色 日付 正規表現 マーク"}

1. いちばん下の行の右の ＋ をクリックする
2. 条件の種類を選択する

    ※ **Text** は文字、**Mark** は[マーク](commands-selection.md#mark)を付けたファイル、**Color** は[色](extension-color.md#filter-color)、**Datetime** は[日時](extension-additional_filters.md#filter-date-range)、**Regex** は[正規表現](extension-additional_filters.md#filter-regex)で絞り込みます。どれも、インストールしなくても使えます。

3. 加わった行に条件を入力する
4. 行の左で、上の条件とのつなぎ方（**AND**・**OR**・**NOT**）を選択する

    ※ AND は両方の条件に合うファイル、OR はどちらかに合うファイルです。NOT は、NOT の行から下の行をつないだ結果に合うファイルを、上の行の結果から除きます。AND は OR より先に計算されます。

すべての条件で、ファイルが絞り込まれます。動画の例では、2024 か Animals を含み、Food を含まないファイルが表示されます。

※ 行を消すときは、その行の × をクリックします。

![Search Panel で、＋ から行を 2 つ足し、Animals を OR、Food を NOT でつないだあと、× で 2 つの行を消すところ](search_combine)

## 条件を右クリックで操作する {#row-menu data-alias="一時的 外す オフ 無効 戻す 右クリック 移動 並べ替え 上へ 下へ 追加 挿入 削除 Enabled Add filter after this Move up Move down Move to top Move to bottom Delete filter Filter Menu"}

行の右の × を右クリックすると、その行のメニューが表示されます。

- **Enabled**：チェックを外すと行が灰色になり、その条件が一時的に使われなくなります。もう一度選択すると戻ります。
- **Add filter after this**：選択した種類の条件を、その行のすぐ下に足します。
- **Move up**・**Move down**：行を 1 つ上・下へ移します。
- **Move to top**・**Move to bottom**：行をいちばん上・下へ移します。
- **Delete filter**：行を消します。

![3 行目の × を右クリックし、Enabled を選択して行を灰色にしたあと、もう一度 Enabled で戻すところ](search_disable)

## ファイルをソートする {#sort data-alias="ソート 並べ替え 順番 名前順 日付順 サイズ順 ランダム 昇順 降順 Sort Order Ascending Descending"}

1. いちばん下の行の右の ⇅ をクリックする
2. ⇅ のメニューの **Sort** で、ソートの基準（**Name**・**Size** など）を選択する

    ※ **None** はソートしない設定で、初期設定です。

3. もう一度 ⇅ をクリックする
4. ⇅ のメニューの **Order** で **Ascending**（昇順）か **Descending**（降順）を選択する

選択した基準と向き（昇順・降順）で、ファイルが並びます。

※ [メニュー](menu.md)の [**Query › Sort By**](commands-query.md#sort-by)・[**Query › Sort Order**](commands-query.md#sort-order) でも選択できます。

![Search Panel の ⇅ のメニューで Size を選択し、もう一度 ⇅ から Ascending を選択するところ](search_sort)

## 検索条件を保存する {#preset data-alias="保存 プリセット 呼び出す 登録 お気に入り 切り替え Workspace Query Preset Save current"}

1. [Toolbar Panel](panel-toolbar.md) の **Filter** をクリックする

    ※ Search Panel の **Filter** とは別のボタンです。

2. **Save current** をクリックする

今の検索条件とソート、[**Query › Contained Order**](commands-query.md#contained-order) の設定が、「Filter 1」のような名前で **Save current** の下に並びます。

※ 名前をクリックすると、その検索条件に切り替わります。名前の右のボタンで、上書き（フロッピーの印）・名前の変更（鉛筆の印）・削除（ごみ箱の印）ができます。

※ [メニュー](menu.md)の [**Workspace › Save Query Preset**](commands-workspace.md#query_preset.save_current) でも保存できます。

![Toolbar Panel の Filter をクリックし、Save current で Filter 1 を保存するところ](search_preset)

## その他の検索設定 {#settings data-alias="設定 ZIP 書庫 自動 再検索 オプション Re-query on Parameter Change Auto Execute Include Contained"}

次の設定は、[メニュー](menu.md)の [**Query**](commands-query.md) で切り替えます。

| 設定 | オンのとき | 初期設定 |
|---|---|---|
| [**Re-query on Parameter Change**](commands-query.md#qry.toggle_auto_execute) | 条件を変えるたびに検索し直す<br>（オフのときは [**Query › Search**](commands-query.md#qry.search) で検索） | オン |
| [**Auto Execute on File Update**](commands-query.md#qry.toggle_auto_execute_on_file_update) | フォルダのファイルが変わると検索し直す | オン |
| [**Auto Execute on Metadata Update**](commands-query.md#qry.toggle_auto_execute_on_meta_update) | 収集した情報が変わると検索し直す | オン |
| [**Include Contained/Virtual Files**](commands-query.md#qry.toggle_include_contained_files) | ZIP ファイルの中のファイルも表示する<br>（並び順は [**Query › Contained Order**](commands-query.md#contained-order)） | オン |

※ ZIP ファイルの中のファイルを表示するには、拡張機能 [zip](extension-zip.md) が必要です。
