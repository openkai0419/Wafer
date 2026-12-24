title: 検索・絞り込み
lead: 収集したファイルの情報から、ファイルを検索して絞り込み、並べ替えできます。

## フォルダで絞り込む {#folder data-alias="フォルダ 選択 範囲 複数 まとめて サブフォルダ 中のフォルダ Ctrl Shift Folder Tree Include Subfolders"}

[Folder Tree Panel](panel-folder-tree.md) でフォルダをクリックすると、そのフォルダのファイルが [GridViewer Panel](panel-grid.md) に表示されます。

複数のフォルダを表示したいときは、Ctrl + クリックでフォルダを足します。Shift + クリックでは、間のフォルダもまとめて選択できます。

※ 初期設定では、下の階層のファイルも表示されます。[メニュー](menu.md)の [**Query › Include Subfolders**](commands-query.md#qry.toggle_include_subfolders) で切り替えられます。

※ S キー・W キーで次・前のフォルダ、A キー・D キーで上・下の階層のフォルダを選択できます。くわしくは「[Widgets › FolderTree Commands](commands-widgets-foldertree.md#ft.next_folder)」をご覧ください。

![Folder Tree Panel で 2025 Flowers をクリックし、Ctrl + クリックで 2024 Coast を足すと、GridViewer Panel のファイルが変わるところ](search_folder)

## 文字で検索する {#text data-alias="検索 キーワード 探す 入力 除外 マイナス カンマ 区切り 複数の語 Search"}

[Search Panel](panel-search.md) の入力欄（**Enter search terms...**）に文字を入力すると、選択しているフォルダのファイルのうち、パス（フォルダ名とファイル名）にその文字を含むものだけが表示されます。

※ 「,」で区切ると、すべての語を含むファイルが表示されます。語の頭に「-」を付けると、その語を含むファイルが除かれます。

※ 英字の大文字と小文字は区別されます。区別しない方法は、このページの「大文字と小文字を区別せずに検索する」をご覧ください。

![Search Panel に Flowers と入力すると、GridViewer Panel のファイルが絞り込まれるところ](search_text)

## 大文字と小文字を区別せずに検索する {#case data-alias="大文字 小文字 区別 歯車 GLOB LIKE オプション 設定"}

1. 入力欄の左の歯車（1）をクリックする
2. プルダウン（2）で **LIKE** を選択する

    ※ 初期設定の **GLOB** では、`*` が何文字かの文字、`?` が 1 文字の代わりになります。**LIKE** では、`*` と `?` もふつうの文字として探します。

英字の大文字と小文字を区別せずに探します。

※ 条件の行を増やしたとき（「条件を組み合わせる」）は、歯車は行ごとにあり、設定はその行にだけ効きます。＋ で足した行は、上の行の設定で始まります。

![Search Panel の歯車をクリックして表示した設定。1 は歯車、2 は GLOB・LIKE のプルダウン](search_gear)

## 検索する情報を選ぶ {#keys data-alias="項目 キー 情報 範囲 ファイル名だけ name path 件数 Filter"}

1. 入力欄の左の **Filter**（1）をクリックする
2. **Search keys...** の下（2）の情報をクリックする

    ※ クリックした情報は、チェックが付いた状態で上の枠（3）に加わります。もう一度クリックすると、枠から外れます。

3. 枠（3）の中で、探す情報だけにチェックを付ける

    ※ 初期設定では **path** だけにチェックが付いています。× をクリックすると、枠から外れます。

チェックを付けた情報から探します。画像は **name** だけにチェックを付け、ファイル名だけから探す状態です。

※ 情報の右の数字は、選択しているフォルダの中で、その情報があるファイルの数です。情報の種類について、くわしくは「[ファイル情報の収集](metadata.md#view)」をご覧ください。

※ チェックが 1 つもないと、ファイルは表示されません。

![Search Panel の Filter で表示される情報の一覧。1 は Filter、2 は Search keys... の下の情報、3 は探す情報の枠](search_keys)

## 条件を組み合わせる {#combine data-alias="条件 追加 組み合わせ AND OR NOT 除外 複数 行 Mark Color Datetime Regex 色 日付 正規表現 マーク"}

1. いちばん下の行の右の ＋ をクリックする
2. 条件の種類を選択する

    ※ **Text** は文字、**Mark** は[マーク](commands-selection.md#mark)を付けたファイルで絞り込みます。**Datetime**（日時）・**Regex**（正規表現）は拡張機能 [additional_filters](extension-additional_filters.md)、**Color**（色）は [color](extension-color.md) で増えます。

3. 加わった行に条件を入力する
4. 行の左で、上の条件とのつなぎ方（**AND**・**OR**・**NOT**）を選択する

    ※ AND は両方の条件に合うファイル、OR はどちらかに合うファイルです。NOT は、NOT の行から下の行をつないだ結果に合うファイルを、上の行の結果から除きます。AND は OR より先に計算されます。

すべての条件で、ファイルが絞り込まれます。動画の例では、2024 か Animals を含み、Food を含まないファイルが表示されます。

※ 行を消すときは、その行の × をクリックします。

![Search Panel で、＋ から行を 2 つ足し、Animals を OR、Food を NOT でつないだあと、× で 2 つの行を消すところ](search_combine)

## 条件を右クリックで操作する {#row-menu data-alias="一時的 外す オフ 無効 戻す 右クリック 移動 並べ替え 上へ 下へ 追加 挿入 削除 Enabled Add filter after this Move up Move down Move to top Move to bottom Delete filter Filter Menu"}

行の右の × を右クリックすると、その行のメニューが表示されます。

- **Enabled**：チェックを外すと行が灰色になり、その条件が一時的に使われなくなります。もう一度選択すると戻ります。
- **Add filter after this**：選んだ種類の条件を、その行のすぐ下に足します。
- **Move up**・**Move down**：行を 1 つ上・下へ移します。
- **Move to top**・**Move to bottom**：行をいちばん上・下へ移します。
- **Delete filter**：行を消します。

![3 行目の × を右クリックし、Enabled を選択して行を灰色にしたあと、もう一度 Enabled で戻すところ](search_disable)

## 並べ替える {#sort data-alias="並べ替え ソート 順番 名前順 日付順 サイズ順 ランダム 昇順 降順 Sort Order Ascending Descending"}

1. いちばん下の行の右の ⇅（1）をクリックする
2. **Sort**（2）で、並べ替える基準を選択する

    ※ **None** は並べ替えない設定で、初期設定です。

3. **Order**（3）で **Ascending**（昇順）か **Descending**（降順）を選択する

選択した基準と順で、ファイルが並びます。

※ [メニュー](menu.md)の [**Query › Sort By**](commands-query.md#sort-by)・[**Query › Sort Order**](commands-query.md#sort-order) でも選択できます。

![Search Panel の ⇅ をクリックして表示したメニュー。1 は ⇅、2 は Sort、3 は Order](search_sort)

## 検索条件を保存する {#preset data-alias="保存 プリセット 呼び出す 登録 お気に入り 切り替え Workspace Query Preset Save current"}

1. [Toolbar Panel](panel-toolbar.md) の **Filter**（1）をクリックする

    ※ Search Panel の **Filter** とは別のボタンです。

2. **Save current**（2）をクリックする

今の検索条件と並べ替えが、「Filter 1」のような名前で **Save current** の下に並びます。

※ 名前をクリックすると、その検索条件に切り替わります。名前の右のボタンで、上書き（フロッピーの印）・名前の変更（鉛筆の印）・削除（ごみ箱の印）ができます。

※ [メニュー](menu.md)の [**Workspace › Save Query Preset**](commands-workspace.md#query_preset.save_current) でも保存できます。

![Toolbar Panel の Filter をクリックして表示した、保存した検索条件の一覧。1 は Filter、2 は Save current](search_preset)

## その他の検索設定 {#settings data-alias="設定 ZIP 書庫 自動 再検索 オプション Re-query on Parameter Change Auto Execute Include Contained"}

次の設定は、[メニュー](menu.md)の [**Query**](commands-query.md) で切り替えます。

| 設定 | オンのとき | 初期設定 |
|---|---|---|
| [**Re-query on Parameter Change**](commands-query.md#qry.toggle_auto_execute) | 条件を変えるたびに検索し直す<br>（オフのときは [**Query › Search**](commands-query.md#qry.search) で検索） | オン |
| [**Auto Execute on File Update**](commands-query.md#qry.toggle_auto_execute_on_file_update) | フォルダのファイルが変わると検索し直す | オン |
| [**Auto Execute on Metadata Update**](commands-query.md#qry.toggle_auto_execute_on_meta_update) | 収集した情報が変わると検索し直す | オン |
| [**Include Contained/Virtual Files**](commands-query.md#qry.toggle_include_contained_files) | ZIP ファイルの中のファイルも表示する<br>（並び順は [**Query › Contained Order**](commands-query.md#contained-order)） | オン |

※ ZIP ファイルの中のファイルを表示するには、拡張機能 [zip](extension-zip.md) が必要です。
