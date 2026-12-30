title: Search Panel
lead: 条件を入力して、選択しているフォルダのファイルを絞り込みます。行を足すと、条件をいくつでも組み合わせられます。

<figure class="full">
<div class="shot"><img data-themed src="media/panels.webp" srcset="media/panels@2x.webp 2x" width="992" height="690" alt="Viewer の画面。1 Toolbar Panel、2 Folder Tree Panel、3 Search Panel、4 GridViewer Panel、5 FileViewer Panel、6 MetaViewer Panel"></div>
<figcaption><span><i class="n">1</i><a href="panel-toolbar.md">Toolbar Panel</a></span><span><i class="n">2</i><a href="panel-folder-tree.md">Folder Tree Panel</a></span><span><i class="n">3</i><b>Search Panel</b></span><span><i class="n">4</i><a href="panel-grid.md">GridViewer Panel</a></span><span><i class="n">5</i><a href="panel-content-viewer.md">FileViewer Panel</a></span><span><i class="n">6</i><a href="panel-meta-viewer.md">MetaViewer Panel</a></span></figcaption>
</figure>

## 条件の行の見かた {#screen .stack data-alias="画面 見かた 行 部品 番号 Filter 歯車 入力欄 ＋ ⇅ × AND OR NOT"}

1 行が 1 つの条件です。条件を変えると、すぐに検索し直され、結果が [GridViewer Panel](panel-grid.md) に表示されます。

| 部品 | 動作 |
|---|---|
| **AND**・**OR**・**NOT**（1） | 上の条件とのつなぎ方を選択する。2 行目から表示される |
| **Filter**（2） | 文字を探す項目を選択する |
| 歯車（3） | 検索のしかたを変更する |
| 入力欄（4） | 探す文字を入力する |
| ⇅（5） | ファイルをソートする |
| ＋（6） | 条件の行を足す |
| ×（7） | 行を消す。右クリックすると、行のメニューを表示する |

※ 画像は **Text** の行です。ほかの種類の行では、**Filter**（2）・歯車（3）・入力欄（4）の部分が変わります。⇅ と ＋ は、いちばん下の行にだけ表示されます。

※ 条件を変えたときに検索し直さない設定もあります。くわしくは「[検索・絞り込み](search.md#settings)」をご覧ください。

![Search Panel の条件の行。上の条件とのつなぎ方（1）、Filter（2）、歯車（3）、入力欄（4）、⇅（5）、＋（6）、×（7）](search_rows)

## 文字で検索する {#text data-alias="検索 キーワード 項目 キー path name 件数 Filter Search keys Enter search terms"}

**Filter** で項目を選択し、入力欄に文字を入力します。選択した項目のどれかが入力に合うファイルが表示されます。

| 入力の例 | 表示されるファイル |
|---|---|
| `cat` | cat を含む |
| `cat,dog` | 1 つの項目の中に、cat と dog の両方を含む |
| `cat,-dog` | cat を含み、選択した項目のどれにも dog を含まない |
| `photo_1?` | photo_1 のあとに、どれか 1 文字がある（photo_10・photo_1a など。photo_123 のように、さらに続いてもよい） |

※ **Filter** の画面で、項目の右の数字は、選択しているフォルダの中で、その項目があるファイルの数です。

※ 初期設定では、英字の大文字と小文字を区別します。区別しないときは、歯車で **LIKE** を選択します。

※ **Filter** をクリックすると表示される画面では、選択した項目が上の枠に並びます。枠はすべての行で共通で、項目を枠から外すと、ほかの行でも探さなくなります。チェックは行ごとに付けられます。

※ 項目を選択する手順について、くわしくは「[検索・絞り込み](search.md#text)」をご覧ください。

![Search Panel の Filter で name を足して path のチェックを外し、photo_12 と入力すると、ファイル名に photo_12 を含むファイルに絞り込まれるところ](search_text)

## 検索のしかたを変更する {#options .stack data-alias="歯車 設定 オプション Text Filter Options 大文字 小文字 区別 GLOB LIKE AND OR Split by Trim spaces 区切り 空白 スペース"}

**Text** の行の歯車をクリックすると、**Text Filter Options** の画面が表示されます。設定は、その行にだけ使われます。

| 設定 | 動作 | 初期設定 |
|---|---|---|
| **GLOB**・**LIKE**（1） | **GLOB** は、英字の大文字と小文字を区別し、`*`（0 文字以上）と `?`（1 文字）を使える<br>**LIKE** は、大文字と小文字を区別しない。`*` と `?` は、ふつうの文字として探す | **GLOB** |
| **AND**・**OR**（2） | 区切った語をすべて同じ 1 つの項目の中に含むファイルを探すか、どれかを含むファイルを探すか | **AND** |
| **Split by:** | 語を区切る文字 | 「,」 |
| **Trim spaces** | 語の前後の空白を無視する | オン |

※ **GLOB** では `[` `]` も特別な文字です。`[` を含む名前は **LIKE** で探します。

※ **AND**・**OR** は、行の左の **AND**・**OR**・**NOT**（条件の行どうしのつなぎ方）とは別の設定です。

※ 画像では、開いたプルダウンの選択肢を、画面の右に並べています。

![Search Panel の歯車で表示した画面。プルダウンの選択肢 GLOB と LIKE（1）と、AND・OR（2）](search_gear)

## 条件の種類 {#kinds data-alias="種類 Text Mark Color Datetime Regex 文字 マーク 色 日時 日付 正規表現 追加 Add Filter"}

＋ をクリックすると、足す条件の種類を選択できます。

| 種類 | 絞り込めるファイル |
|---|---|
| **Text** | **Filter** で選択した項目（初期設定は **path**）に、入力した文字を含むファイル |
| **Mark** | 選択した[マーク](commands-selection.md#mark)を付けたファイル |
| [**Color**](extension-color.md#filter-color) | 指定した色に近い色が使われているファイル |
| [**Datetime**](extension-additional_filters.md#filter-date-range) | 更新日時などが、指定した期間に入るファイル |
| [**Regex**](extension-additional_filters.md#filter-regex) | 名前などが、正規表現（文字の並びを記号で表す書き方）に合うファイル |

※ 足した行は、**Filter** のチェックや歯車の設定を、上の行から引き継ぎます。入力した文字・マーク・色・期間は引き継ぎません。

※ **Color** は灰色、**Datetime** は過去 7 日間の更新日時が初めから指定されていて、足すとすぐに絞り込まれます。

## 条件を組み合わせる {#combine data-alias="条件 組み合わせ AND OR NOT 除外 複数 行"}

2 行目からは、行の左で **AND**・**OR**・**NOT** を選択して、上の条件とつなぎます。

- **AND**：両方の条件に合うファイルを表示します。
- **OR**：どちらかの条件に合うファイルを表示します。
- **NOT**：上の行の結果から、**NOT** の行と、それより下の行をつないだ結果に合うファイルを除きます。

※ A から B と C をどちらも除くときは、A の下に B の行を **NOT**、その下に C の行を **OR** で足します。

※ **AND** は **OR** より先に計算されます。A **OR** B **AND** C は、A に合うファイルと、B と C の両方に合うファイルになります。

![Search Panel で、＋ から行を 2 つ足し、Animals を OR、Food を NOT でつないだあと、× で 2 つの行を消すところ](search_combine)

## 条件を一時的に使わない・移動する {#row-menu data-alias="一時的 外す オフ 無効 戻す 右クリック 移動 並べ替え 上 下 Enabled Add filter after this Move up Move down Delete filter Filter Menu"}

行の × を右クリックし、メニューの **Enabled** を選択すると、行が灰色になり、その条件が使われなくなります。もう一度選択すると戻ります。

同じメニューで、行を上下に移動したり、行の下に別の条件を足したりできます。

※ 項目ごとの動作について、くわしくは「[検索・絞り込み](search.md#row-menu)」をご覧ください。

![3 行目の × を右クリックし、Enabled を選択して行を灰色にしたあと、もう一度 Enabled で戻すところ](search_disable)

## ファイルをソートする {#sort .stack data-alias="ソート 並べ替え 順番 名前順 日付順 サイズ順 ランダム 昇順 降順 Sort Order Ascending Descending Path Name Modified Created Size Collected Random None"}

1. ⇅ をクリックする
2. **Sort** からソートの基準を選択する
3. もう一度 ⇅ をクリックする
4. **Order** で **Ascending**（昇順）か **Descending**（降順、初期設定）を選択する

選択した基準と向きで、GridViewer Panel のファイルが並びます。

| **Sort** | ソートの基準 |
|---|---|
| **None** | ソートしない（初期設定） |
| **Path** | フォルダを含めたファイルの場所 |
| **Name** | ファイル名 |
| **Modified** | 更新日時 |
| **Created** | 作成日時 |
| **Size** | ファイルのサイズ |
| **Collected** | Wafer がファイルを見つけて、データベースに登録した日時 |
| **Random** | 順番を決めず、ばらばらに並べる |

※ **None** と **Random** では、**Order** は使われません。

※ ソートの基準は、プラグイン（[SortPlugin](kind-sort.md)）を作成して増やせます。くわしくは「[プラグインの作成](dev-plugin.md)」をご覧ください。

![Search Panel の ⇅ のメニューで Size を選択し、もう一度 ⇅ から Ascending を選択するところ](search_sort)

## 条件を保存する {#save data-alias="保存 プリセット 呼び出す 登録 Filter Save current"}

[Toolbar Panel](panel-toolbar.md) の **Filter** で、検索条件とソートを保存して、切り替えられます。くわしくは「[検索・絞り込み](search.md#preset)」をご覧ください。

※ Search Panel の **Filter** とは別のボタンです。
