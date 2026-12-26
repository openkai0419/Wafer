title: Batch Renamer Panel
lead: 複数のファイルの名前を、まとめて変更します。連番や日付を付けたり、名前の一部を置き換えたりして、変更後の名前を確かめてから実行できます。

## Batch Renamer Panel の画面 {#screen data-alias="画面 見かた Original Result プレビュー 一覧 番号"}

[メニュー](menu.md)の [**Widgets › Batch Renamer**](commands-widgets.md#setting.batch_renamer) を選択すると表示されます。ファイルを追加すると、変更の前と後の名前が 1 行ずつ並びます。

- **Original**（1）：今の名前です。
- **Result**（2）：変更後の名前です。
- 列の表（3）：名前を組み立てる所です。行はファイル、列は名前の一部分です。左から順につないだものが **Result** に表示されます。
- **Rename**（4）：名前の変更を実行します。パネルの左下の **8 files ready** などの文字は、変更できるかどうかを示します。

![Batch Renamer Panel。変更前の名前の Original（1）、変更後の名前の Result（2）、名前を組み立てる列の表（3）、Rename（4）](renamer_screen)

## ファイルを追加する {#add data-alias="追加 読み込む 選択 ドロップ ドラッグ 外す 取り除く Set Add Remove Selection"}

1. [GridViewer Panel](panel-grid.md#select) で、名前を変更するファイルを選択する

    ※ 最初のファイルをクリックし、最後のファイルを Shift + クリックすると、間のファイルもまとめて選択できます。

2. 選択したファイルを右クリックする
3. メニューの [**Selection › Batch Renamer › Set**](commands-selection.md#file.batch_rename) を選択する

Batch Renamer Panel が表示され、選択したファイルが並びます。

※ **Set** を選択すると、前に追加したファイルは外れ、組み立てた名前も最初の状態に戻ります。どちらも残したままファイルを足すときは [**Add**](commands-selection.md#file.batch_rename_add) を選択します。

※ エクスプローラーなどから、Batch Renamer Panel にファイルをドロップしても、**Add** と同じように追加できます。フォルダは追加できません。

※ Viewer で別のデータベースに切り替えてから追加すると、**Add** やドロップでも、**Set** と同じ動きになります。

※ ファイルを外すときは、行を右クリックし、メニューの **Remove "ファイル名"** を選択します。GridViewer Panel で選択して、メニューの [**Selection › Batch Renamer › Remove**](commands-selection.md#file.batch_rename_remove) を選択しても外せます。Batch Renamer Panel から外れるだけで、ファイルは消えません。

![GridViewer Panel でファイルを選択し、右クリックのメニューの Selection › Batch Renamer › Set で Batch Renamer Panel に追加するところ](renamer_add)

## 新しい名前を組み立てる {#build data-alias="列 追加 連番 固定の文字 Fixed Sequential Add Column Remove column 組み合わせ プレフィックス"}

はじめは **Name**（今の名前）と **.ext**（拡張子）の列だけがあります。列を足したり外したりして、新しい名前を組み立てます。

1. 列の表の ＋ をクリックする
2. 足す列の種類を選択する
3. 足した列の見出しをクリックする
4. 表示された画面で、列の中身を設定する

    ※ 設定できることは、このページの「列の種類」と「列の文字を加工する」にあります。

設定するたびに、**Result** の名前が変わります。動画では、**Fixed**（決まった文字）を足して coast_ にし、**Sequential**（連番）を足してから、**Name** を外しています。

※ 列を外すときは、見出しをクリックし、表示された画面の **Remove column** をクリックします。**.ext** 以外の列が残り 1 つのときは外せないので、先に別の列を足します。

※ 列は ＋ の左に加わります。左右に移すときは、見出しをクリックし、表示された画面の **Move left**・**Move right** をクリックします。

![＋ から Fixed と Sequential の列を足し、Name の列を外して、coast_001.jpg から始まる名前を組み立てるところ](renamer_build)

## 名前を変更する {#rename data-alias="実行 確認 Rename Confirm Rename OK 元に戻す 取り消し undo"}

1. **Result** の名前を確かめる
2. **Rename** をクリックする
3. 確認の画面（**Confirm Rename**）の **OK** をクリックする

ファイルの名前が変わり、変更した数が表示されます。

! 変更した名前を元に戻す操作はありません。**OK** をクリックする前に、変更後の名前を確かめてください。

※ 名前が変わらないファイルは、確認の画面に並びません。変わるファイルが 1 つも無いときは、確認の画面の代わりに **No names to change** と表示されます。

※ 変更したあとも、ファイルは Batch Renamer Panel に残ります。列は **Name** と **.ext** だけに戻り、**.ext** の設定は残ります。

![Rename をクリックし、確認の画面の OK をクリックすると、ファイルの名前が変わるところ](renamer_run)

## 列の種類 {#columns data-alias="種類 日付 撮影日 連番 桁数 0埋め ランダム メタデータ 拡張子 Name Fixed Sequential Datetime Meta Raw Random ext strftime 書式"}

列の見出しをクリックすると、中身を設定する画面が表示されます。

| 列 | 名前に入るもの | 種類ごとの設定 |
|---|---|---|
| **Name** | 今の名前（拡張子を除く） | なし |
| **Fixed** | 決まった文字 | 入れる文字 |
| **Sequential** | 連番 | **Start**：始まりの番号<br>**Step**：増える数<br>**Pad**：桁数（足りない桁は 0 で埋める） |
| **Datetime** | 日時 | **Source**：**modified**（更新日時）・**created**（作成日時）・**now**（今の日時）<br>**Source** の下の入力欄：書式（`%Y%m%d` は 20260401 の形） |
| **Meta (Raw)** | [収集した情報](metadata.md#view)の値 | **Key**：情報の項目（一覧から選択） |
| **Random** | でたらめな文字 | **Chars**：使う文字。**alphanum**（英小文字と数字）・**hex**（0〜9 と a〜f）・**digits**（数字）・**alpha**（英小文字）<br>**Len**：文字数 |
| **.ext** | 拡張子 | **Mode**：**keep**（変えない）・**custom**（**Mode** の下の入力欄の文字にする。例：png）・**remove**（付けない） |

※ **.ext** はいつも右端にあり、外せません。拡張子を変えても、ファイルの形式は変わりません。

※ **Datetime** の書式は、`%Y`（年）・`%m`（月）・`%d`（日）・`%H`（時）・`%M`（分）・`%S`（秒）を組み合わせます。

※ **Include in filename** のチェックを外すと、列を残したまま、名前に入れないようにできます。

※ 列の種類は、プラグイン（[RenamePlugin](kind-rename_source.md)）を作成して増やせます。くわしくは「[プラグインの作成](dev-plugin.md)」をご覧ください。

## 列の文字を加工する {#post data-alias="置換 置き換え 切り取り 削る 大文字 小文字 正規表現 前後に付ける Post-process Trim Replace Find Regex Case Insert prefix suffix"}

どの列の文字も、一部を置き換えたり、大文字にしたりできます。

1. 列の見出しをクリックする
2. 表示された画面の **Post-process** の項目をクリックする
3. 表示された入力欄に入力する（**Case** はメニューから選択する）

**Result** の名前が変わります。動画では、**Name** の列の **Replace** で、IMG を coast に置き換えています。

| 項目 | できること |
|---|---|
| **Trim** | **start**：先頭から削る文字数<br>**end**：末尾から削る文字数を、マイナスで入れる（-4 で末尾の 4 文字） |
| **Replace** | **Find** の文字を **Replace** の文字に置き換える<br>**Regex** にチェックを付けると、**Find** を正規表現として扱う |
| **Case** | **none**（変えない）・**upper**（大文字）・**lower**（小文字）・**title**（単語の先頭だけ大文字） |
| **Insert** | **prefix**：前に付ける文字<br>**suffix**：後ろに付ける文字 |

※ 複数の項目を設定すると、**Trim**・**Replace**・**Case**・**Insert** の順に加工されます。

![Name の列の Replace で、IMG を coast に置き換えるところ](renamer_replace)

## 1 つのファイルの名前だけを書き換える {#cell data-alias="個別 直接 編集 手入力 セル ダブルクリック Restore selected override"}

1. 列の表で、書き換える文字をダブルクリックする
2. 新しい文字を入力する
3. Enter キーを押す

そのファイルの、その列の文字だけが変わり、**Result** にも表示されます。

※ 書き換えた文字は、列の設定を変えても変わりません。元に戻すときは、書き換えた文字を右クリックし、メニューの **Restore selected override(s)** を選択します。

※ Enter キーの代わりに Tab キーを押すと、確定して、下のファイルの入力に移ります。Shift + Tab キーでは上に移ります。

![列の表で 1 つのファイルの名前をダブルクリックし、書き換えるところ](renamer_cell)

## 連番を付け直す {#order data-alias="順番 並べ替え ソート ドラッグ 振り直す 番号 Re-sequence Sort by this column Ascending Descending Middle-drag"}

連番は、ファイルを追加したときの並びで付きます。並びを変えたあとに、番号を付け直します。

1. ファイルの行を、ホイールボタンを押したまま、上下にドラッグする
2. **Sequential** の見出しをクリックする
3. **Re-sequence (current order)** をクリックする

上から順に、番号が付け直されます。

※ 複数の行を選択してからドラッグすると、まとめて移せます。

※ 名前の順にソートするときは、**Name** の列の文字を右クリックし、メニューの **Sort by "Name" ascending**（昇順）・**descending**（降順）を選択します。日時の順にするときは、先に **Datetime** の列を足し、その列の文字を右クリックします。

※ GridViewer Panel の並びは変わりません。

![行をホイールボタンでドラッグして移し、Sequential の Re-sequence で番号を付け直すところ](renamer_order)

## Rename をクリックできないとき {#issues data-alias="押せない 灰色 エラー 重複 同じ名前 使えない文字 conflict invalid name missing file regex error ready"}

変更できない名前があると、**Rename** が灰色になり、パネルの左下に理由が表示されます。問題のあるファイルは、**Result** の名前に ⚠（元のファイルが無いときは ✖）が付きます。理由の文字をクリックするたびに、問題のあるファイルが 1 つずつ選択されます。

| 表示 | 理由 | 直し方 |
|---|---|---|
| **conflict(s)** | 変更後の名前が、同じフォルダのほかのファイルの今の名前か、変更後の名前と重なる | 連番を足すなどして、別の名前にする |
| **invalid name(s)** | Windows で使えない名前になっている（`\ / : * ? " < > |` がある、長すぎるなど）か、`.jpg` のように拡張子だけになっている | 使える名前にする |
| **missing file(s)** | 元のファイルが無い | 行を右クリックして外す |
| **regex error(s)** | **Replace** の正規表現が正しくない | **Find** の文字を直す |

※ **regex error(s)** だけのときは、印は付かず、クリックしてもファイルは選択されません。

![同じ名前になるファイルがあり、Result に ⚠ が付き、Rename が灰色になっているところ](renamer_conflict)

## 表示を変更する {#view data-alias="歯車 サムネイル 背景 透明度 高さ 向き レイアウト Thumbnail settings Preview row height Panel layout Preview layout Sync scroll"}

パネルの左下の歯車をクリックすると、表示の設定が表示されます。**Original** の背景には各行のファイル、**Result** の背景には選択したファイルのサムネイルが表示されます。

| 設定 | 変わるもの |
|---|---|
| **Original**・**Result** | サムネイルの濃さ。スライダーの左のボタンで、全体を表示するか、枠いっぱいに広げるかを切り替え |
| **Preview row height** | **Original**・**Result** の行の高さ |
| **Panel layout** | **Original**・**Result** と、列の表の位置 |
| **Preview layout** | **Original** と **Result** の位置 |
| **Sync scroll with editor** | 列の表に合わせて、**Original**・**Result** もスクロールするか |
| **Thumbnail resolution** | サムネイルの解像度 |

![Batch Renamer Panel の左下の歯車をクリックして表示した設定](renamer_view)
