title: 検索・絞り込み
lead: 収集したファイルの情報から、ファイルを検索して絞り込み、並べ替えできます。

## フォルダで絞り込む {#folder data-alias="フォルダ 選択 範囲 複数 まとめて サブフォルダ 中のフォルダ Ctrl Shift Folder Tree Include Subfolders"}

[Folder Tree Panel](panel-folder-tree.md) でフォルダをクリックすると、そのフォルダのファイルだけが [GridViewer Panel](panel-grid.md) に表示されます。Ctrl + クリックでフォルダを足すと、複数のフォルダのファイルがまとめて表示されます。Shift + クリックでは、間のフォルダもまとめて選択できます。

※ 初期設定では、選択したフォルダより下の階層のファイルも表示されます。切り替えは [**Query › Include Subfolders**](commands-query.md#qry.toggle_include_subfolders) です。

※ S キー・W キーで次・前のフォルダ、A キー・D キーで上・下の階層のフォルダを選択できます。

![Folder Tree Panel で 2025 Flowers をクリックし、Ctrl + クリックで 2024 Coast を足すと、GridViewer Panel のファイルが変わるところ](search_folder)

## 文字で検索する {#text data-alias="検索 キーワード 探す 入力 除外 マイナス カンマ 区切り 複数の語 Search"}

[Search Panel](panel-search.md) の入力欄に文字を入力すると、その文字を含むファイルだけが GridViewer Panel に表示されます。初期設定では、ファイルのパス（フォルダ名とファイル名）から探します。探す範囲は、Folder Tree Panel で選択しているフォルダです。

「,」で区切って複数の語を入力すると、すべての語を含むファイルが表示されます。語の頭に「-」を付けると、その語を含むファイルが除かれます。

※ 大文字と小文字は区別されます。区別しない設定は、このページの「その他の検索設定」にあります。

※ 入力欄を空にすると、フォルダのすべてのファイルが表示されます。

![Search Panel に Flowers と入力すると、GridViewer Panel のファイルが絞り込まれるところ](search_text)

## 検索する情報を選ぶ {#keys data-alias="項目 キー 情報 範囲 ファイル名だけ name path 件数 Filter"}

入力欄の左の **Filter** をクリックすると、情報の一覧が表示されます。一覧の上の **Filter** の枠でチェックを付けた情報から探します。初期設定では **path** だけにチェックが付いています。**Search keys...** の下に並ぶ情報をクリックすると、チェックが付いた状態で **Filter** の枠に加わります（もう一度クリックすると外れます）。たとえば **name** だけにチェックを付けると、ファイル名だけから探します。

※ 情報の右の数字は、その情報があるファイルの数です。

※ チェックが 1 つもないと、ファイルは表示されません。

![Search Panel の Filter で表示される情報の一覧](search_keys)

## 条件を組み合わせる {#combine data-alias="条件 追加 組み合わせ AND OR NOT 除外 複数 行 Mark Color Datetime Regex 色 日付 正規表現 マーク 右クリック 一時的 オフ 無効 移動 Enabled"}

入力欄の右の ＋（1）をクリックし、条件の種類を選択すると、その下に条件の行が加わります（入力欄が 1 行目です）。2 行目からは、左の AND・OR・NOT（2）で上の条件とのつなぎ方を選択します。AND は両方の条件に合うファイル、OR はどちらかに合うファイルが表示されます。NOT は、その行から下の条件に合うファイルを、上の条件の結果から除きます。×（3）をクリックすると、その行が消えます。

条件を消さずに一時的に外すときは、その行の × を右クリックし、メニューの **Enabled** を選択してチェックを外します。行が灰色になり、その条件は使われなくなります。もう一度 **Enabled** を選択すると、元に戻ります。同じメニューで、行の移動と、その行の下への条件の追加もできます。

| 種類 | 絞り込む条件 |
|---|---|
| Text | 文字（入力欄での検索と同じ） |
| Mark | [マーク](commands-selection.md#mark)を付けたファイル |
| Datetime | 日時の範囲（拡張機能 [additional_filters](extension-additional_filters.md)） |
| Regex | 正規表現（拡張機能 [additional_filters](extension-additional_filters.md)） |
| Color | 色（拡張機能 [color](extension-color.md)） |

※ AND は OR より先に計算されます。たとえば「A OR B AND C」は、A か「B と C の両方」に合うファイルです。

![Search Panel で 3 つの条件を組み合わせたところ。1 は ＋、2 はつなぎ方、3 は ×](search_combine)

![× を右クリックしたメニュー。Enabled のチェックを外した 3 行目は灰色になっている](search_row_menu)

## 並べ替える {#sort data-alias="並べ替え ソート 順番 名前順 日付順 サイズ順 ランダム 昇順 降順 Sort Order Ascending Descending"}

入力欄の右の ⇅ をクリックすると、メニューが表示されます。**Sort** で並べ替える基準を、**Order** で **Ascending**（昇順）か **Descending**（降順）を選択します。

基準は **None**（並べ替えない。初期設定）・**Name**（ファイル名）・**Path**・**Modified**（更新日時）・**Created**（作成日時）・**Size**・**Collected**（収集日時）・**Random** から選択できます。

※ [メニュー](menu.md)の [**Query › Sort By**](commands-query.md#sort-by)・[**Query › Sort Order**](commands-query.md#sort-order) でも同じように選択できます。

![Search Panel の ⇅ をクリックして表示したメニュー](search_sort)

## 検索条件を保存する {#preset data-alias="保存 プリセット 呼び出す 登録 お気に入り 切り替え Workspace Query Preset Save current"}

[Toolbar Panel](panel-toolbar.md) の **Filter**（1。Search Panel の **Filter** とは別のボタンです）をクリックし、**Save current**（2）をクリックすると、今の検索条件と並べ替えが保存されます。保存したものの名前をクリックすると、その検索条件に切り替わります。

※ 名前の右のボタンで、上書き・名前の変更・削除ができます。

※ **Restore Sort** をオフにすると、並べ替えは変えずに検索条件だけを切り替えます。**Replace** を **Append** にすると、今の条件の下に保存した条件が加わります。

※ メニューの [**Workspace › Save Query Preset**](commands-workspace.md#query_preset.save_current) でも保存できます。

![Toolbar Panel の Filter をクリックして表示した、保存した検索条件の一覧。1 は Filter、2 は Save current](search_preset)

## その他の検索設定 {#settings data-alias="設定 ZIP 書庫 自動 再検索 オプション 歯車 GLOB LIKE 大文字 小文字 Re-query on Parameter Change Auto Execute"}

入力欄の左の歯車をクリックすると、文字の検索のしかたを変更できます。**GLOB** を **LIKE** にすると、英字の大文字と小文字を区別しなくなります。**AND** を **OR** にすると、区切った語のどれかを含むファイルが表示されます（条件の行の AND・OR とは別の設定です）。**Split by** は語を区切る文字（初期設定は「,」）、**Trim spaces** は語の前後の空白を除く設定です。

次の設定は、[メニュー](menu.md)の [**Query**](commands-query.md) で切り替えます。Toolbar Panel の右端の虫眼鏡のボタンをクリックしても、同じメニューが表示されます。

| 設定 | オンのとき | 初期設定 |
|---|---|---|
| [**Re-query on Parameter Change**](commands-query.md#qry.toggle_auto_execute) | 条件を変えるたびに検索し直す<br>（オフのときは [**Query › Search**](commands-query.md#qry.search) で検索） | オン |
| [**Auto Execute on File Update**](commands-query.md#qry.toggle_auto_execute_on_file_update) | フォルダのファイルが変わると検索し直す | オン |
| [**Auto Execute on Metadata Update**](commands-query.md#qry.toggle_auto_execute_on_meta_update) | 収集した情報が変わると検索し直す | オン |
| [**Include Contained/Virtual Files**](commands-query.md#qry.toggle_include_contained_files) | ZIP ファイルの中のファイルも表示する<br>（並び順は [**Query › Contained Order**](commands-query.md#contained-order)） | オン |

※ ZIP ファイルの中のファイルを表示するには、拡張機能 [zip](extension-zip.md) が必要です。
