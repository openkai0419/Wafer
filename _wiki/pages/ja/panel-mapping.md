title: Mapping Panel
lead: 似ているファイルが近くに集まるように、ファイルを 1 枚のマップに並べます。色やタグの近いファイルを、まとめて見つけて選択できます。

## Mapping Panel の画面 {#screen data-alias="画面 見かた マップ 一覧 グループ 色 点線 四角 waiting for placement Thumbnails Single Group"}

拡張機能 [mapping](extension-mapping.md) の画面です。先に、mapping を[インストール](extensions.md#install)します。

[メニュー](menu.md)の [**Panel › Mapping**](commands-panel.md#panel.toggle_mapping) を選択すると表示されます。**Map** Tab に、並べたファイルが表示されます。

- ツールバー（1）：サムネイルの表示や、グループの細かさを変更します。
- ファイルの一覧（2）：マップに並んでいるファイルです。グループごとに続けて並びます。
- マップ（3）：近くにあるファイルほど、似ています。ファイルの枠の色と、一覧の左端の線の色は、グループを表します。
- 左下の文字（4）：データベースの名前と、並べたファイルとグループの数です。

※ 灰色の枠のファイルは、どのグループにも入っていません。点線の枠のファイルは、ほかのファイルから特に離れています。

※ 位置が決まっていないファイルは、マップの下に並びます。その数は、左下の文字に **waiting for placement** と表示されます。

![Mapping Panel の Map Tab。ツールバー（1）、ファイルの一覧（2）、マップ（3）、左下の文字（4）](mapping_screen)

## マップを使う準備をする {#setup data-alias="準備 初めて 学習 訓練 トレーニング Train Retrain Save and Retrain Settings Keys 有効 Parser trained map yet Enable the Mapping parser"}

初めて使うときは、色やタグなど、似ているかを比べる項目を決めて、データベース全体のマップを作ります。

※ 色で比べるときは、先に拡張機能 [color](extension-color.md) で色を記録します。

1. [Plugin Manager Panel](panel-plugin-manager.md) の **Collectors** Tab の **Per-Database Assignment** で、Mapping の行の、使うデータベースの列にチェックを付ける

    ※ くわしくは「[収集に使うプラグインを選ぶ](metadata.md#collectors)」をご覧ください。

2. **Save** をクリックする
3. **Restart Required** の画面の **Restart** をクリックする
4. Mapping Panel の **Settings** Tab を表示する
5. いちばん上の **Database** で、手順 1 でチェックを付けたデータベースを選択する
6. **Keys** の ＋ をクリックし、比べる項目を選択する

    ※ 項目は、いくつでも足せます。色の近いファイルを集めるときは、**[Color] Palette** を選択します。

7. **Save and Retrain** をクリックする

**Settings** Tab の **Saved map** の表示が、**Training…** から **Ready** に変わると、マップの完成です。右に、データベース全体のマップが表示されます。

※ ファイルが多いと時間がかかります。待つ間も、Wafer のほかの操作ができます。

※ データベース全体のマップは、ファイルの位置を決めるもとになります。ふだんは **Map** Tab に、見たいファイルだけを並べて使います。並べる手順は、次の「ファイルをマップに並べる」をご覧ください。

※ 準備は、データベースごとに 1 回です。あとから追加したファイルの位置は、自動で決まります。

![Settings Tab の Keys の ＋ から [Color] Palette を選択し、Save and Retrain をクリックすると、データベース全体のマップが表示されるところ](mapping_setup)

## ファイルをマップに並べる {#add data-alias="追加 並べる ドロップ 外す Set Add Remove Selection Mapping"}

1. [GridViewer Panel](panel-grid.md#select) で、並べるファイルを選択する
2. 選択したファイルを右クリックする
3. メニューの [**Selection › Mapping › Set**](commands-selection.md#mapping.set) を選択する

Mapping Panel の **Map** Tab に、選択したファイルが並びます。

※ **Set** を選択すると、前に並べたファイルと入れ替わります。残したままファイルを足すときは [**Add**](commands-selection.md#mapping.add)、外すときは [**Remove**](commands-selection.md#mapping.remove) を選択します。外しても、ファイルは消えません。

※ エクスプローラーなどから **Map** Tab にファイルをドロップしても、**Add** と同じように追加できます。フォルダは追加できません。

## マップを動かして見る {#look data-alias="拡大 縮小 ズーム 移動 スクロール パン ホイール 名前 プレビュー 拡大画像 開く 全体 Frame Selection"}

- ホイールを回すと、カーソルの位置を中心に、マップを拡大・縮小します。
- ホイールボタンを押したままドラッグすると、見る位置が動きます。
- サムネイルの中心にカーソルを合わせると、大きい画像とファイル名が表示されます。
- ダブルクリックすると、Windows でその種類のファイルに関連付けたアプリで、ファイルを開きます。
- F キーを押すと、選択したファイルがすべて見えるように、位置と倍率を合わせます。選択していないときは、マップの全体が見えるようになります。

![マップをホイールで拡大し、ホイールボタンでドラッグして、見る位置を動かすところ](mapping_look)

## ファイルを選択する {#select data-alias="選択 グループ選択 まとめて選択 囲む Group Single 右クリック コピー 移動 マーク Select Whole Groups"}

マップのファイルをクリックすると、同じグループのファイルをまとめて選択します。どのグループにも入っていないファイルは、そのファイルだけを選択します。選択したファイルを右クリックすると、GridViewer Panel と同じように、コピーや[マーク](commands-selection.md#mark)などのコマンドを実行できます。

| 操作 | 動作 |
|---|---|
| クリック | グループを選択する |
| ドラッグ | 囲んだファイルのグループを選択する |
| Alt + クリック、Shift + ドラッグ | 今の選択に追加する |
| Ctrl + クリック | 選択と解除を切り替える |
| Ctrl + ドラッグ | 囲んだファイルのグループを選択から外す |
| 何もない所をクリック | 選択をすべて解除する |

※ ファイルを 1 つずつ選択するときは、ツールバーの **Single** をクリックします。**Group** をクリックすると、グループごとの選択に戻ります。

※ 左の一覧で選択しても、マップで選択されます。

## 選択したファイルだけで並べ直す {#drill data-alias="絞り込む 掘り下げる 細かく 戻る Map Selection Only Back All Selection"}

似たファイルが重なって見分けにくいときは、そのファイルだけのマップを作れます。

1. マップで、3 つ以上のファイルを選択する
2. 右クリックし、メニューの [**Widgets › Mapping › Map Selection Only**](commands-widgets-mapping.md#mapping.drill_down) を選択する

選択したファイルだけのマップが表示されます。マップでファイルを選択して、さらに絞り込むこともできます。

※ 元のマップに戻すときは、ツールバーの左端の **All** をクリックします。1 つ前のマップに戻すときは、メニューの [**Widgets › Mapping › Back**](commands-widgets-mapping.md#mapping.drill_up) を選択します。

![マップのファイルをドラッグで囲んで選択し、Map Selection Only で並べ直してから、All をクリックして元のマップに戻すところ](mapping_drill)

## マップの表示を変更する {#display data-alias="表示 設定 歯車 Display settings 点 サムネイル 間隔 グループの大きさ Spacing Subgroup size Outliers Point size Image spacing Image limit Hover size Thumbnail cache 一覧を隠す"}

**Map** Tab のツールバーで、次の項目を変更できます。

| 項目 | 変わること |
|---|---|
| **Thumbnails** | オフにすると、サムネイルの代わりに点で表示する。初期設定はオン |
| **Spacing** | **Map** Tab のマップの、ファイルどうしの間隔。0〜1 で、小さいほど似たファイルが密集する。初期設定は 0.1 |
| **Subgroup size** | グループの細かさ。左へ動かすほど、細かいグループに分かれる。右端では、**Settings** Tab の右のマップと同じグループになる。初期設定は ×1/20 |
| **Single**・**Group** | クリックで 1 つずつ選択するか、グループごとに選択するか。初期設定は **Group** |
| 歯車 | 次の表の設定を開く |
| 三本線 | 左のファイルの一覧を表示する・隠す |
| 回転矢印のアイコン（**Recompute**） | ファイルの情報を読み直して、並べ直す |

歯車で開く画面の設定は、**Map** Tab と **Settings** Tab の両方に使われます。

| 設定 | 変わること |
|---|---|
| **Outliers (%)** | 特に離れたファイル（点線の枠）として扱う割合。マップの上下左右の端から、それぞれこの割合のファイルを数える。そのファイルを除いて、マップの表示範囲を決める。大きくすると、残りのファイルが大きく見える。0〜20 で、初期設定は 1 |
| **Point size** | 点のサイズ。1〜16 で、初期設定は 3 |
| **Image spacing** | サムネイルどうしの重なりを減らすために空ける幅。大きいほど重なりが減る。0.01〜2 で、初期設定は 0.01 |
| **Image limit** | 一度に表示するサムネイルの数。残りは点で表示する。0〜2000 で、初期設定は 300 |
| **Hover size** | カーソルを合わせたときに表示する画像のサイズ。マップを拡大したときの、サムネイルのサイズの上限にもなる。0 にすると、カーソルを合わせても画像を表示しない。0〜1024 で、初期設定は 256 |
| **Thumbnail cache (MiB)** | サムネイルに使うメモリの量。64〜65536 で、初期設定は 352 |

※ サムネイルのサイズは、Ctrl キーを押したままホイールを回すと変更できます。

## 似ているかを比べる項目を変更する {#keys data-alias="項目 キー 比べ方 重み Keys Number Tags Folders Text Category Color palette Rank Difference Magnitude Separator Regex Min chars Max chars Detail"}

**Settings** Tab の **Keys** には、比べる項目が並びます。＋ で足し、× で外します。変更したあとに **Save and Retrain** をクリックすると、新しい項目でマップを作り直します。

ファイルどうしは、選択した項目の値で比べます。項目ごとに、比べ方をプルダウンで選択できます。項目を足したときは、値に合う比べ方が自動で選択されます。

| 比べ方 | 近くに集まるファイル | 選択できる設定 |
|---|---|---|
| **Number** | 日付やサイズなど、数の近いファイル | 比べる基準：**Rank**（小さい順に並べたときの順番）・**Difference**（数の差）・**Magnitude**（1 KB と 1 MB のような、桁の違い） |
| **Tags** | 値がタグのように区切られていて、同じ言葉を多く含むファイル。めずらしい言葉ほど重く見る | 言葉の区切り：**Auto**・**,**・**New line**（改行）・**;**・**\|**・**Space**（空白）・**Regex**（正規表現）。**Detail**（下の ※） |
| **Folders** | 同じフォルダや、近い階層のフォルダのファイル | **Detail**（下の ※） |
| **Text** | 値が文章で、文字の並びの似たファイル。日本語の文章にも使える | 何文字ずつ比べるか：**Min chars**（最小。初期設定は 2）・**Max chars**（最大。初期設定は 4）。どちらも 1〜12。**Detail**（下の ※） |
| **Category** | 値がまったく同じファイル | **Detail**（下の ※） |
| **Color palette** | 使われている色の近いファイル。**[Color] Palette** 専用 | なし |

項目ごとの **×1.00** の数で、その項目をどれくらい重く見るかを変更できます。0〜3 で、大きいほど重く見ます。

※ **Tags**・**Folders**・**Text**・**Category** の **Detail** は、どこまで細かい違いを見るかです。2〜300 で、初期設定は 50 です。大きいほど細かい違いを見ますが、時間がかかります。

## マップの作り方を変更する {#training data-alias="学習 設定 Training Neighbors Training files Spacing Random seed Quick Train Show whole map Files on the whole map Revert Reset to defaults"}

**Settings** Tab の **Training** で、データベース全体のマップの作り方を変更できます。**Save and Retrain** をクリックすると、マップを作り直します。

作り直す前に、**Quick Train** をクリックすると、一部のファイルだけで今の設定を試せます。結果は右に表示され、保存はされません。よければ **Save and Retrain** をクリックします。

| 設定 | 変わること |
|---|---|
| **Neighbors** | 1 つのファイルの位置を決めるときに、似たファイルをどれくらい多く見るか。小さいと細かい集まりが、大きいと全体の大まかな分かれ方が見やすくなる。0.25〜4 で、初期設定は 1 |
| **Training files** | マップの形を決めるのに使うファイルの数。残りのファイルは、似たファイルのそばに置く。0 にすると、すべてのファイルを使う。0〜10,000,000 で、初期設定は 10,000 |
| **Spacing** | データベース全体のマップの、ファイルどうしの間隔。小さいほど密集する。0〜1 で、初期設定は 0.1 |
| **Random seed** | 数を変えると、別の形のマップになる。0〜9999 で、初期設定は 42 |

※ **Show whole map** をクリックすると、試した結果から、保存したマップの表示に戻ります。

※ 試すファイルの数は、**Files to train on** で変更できます。初期設定は 3,000 です。

※ 右に表示するファイルの数は、**Files on the whole map** で変更できます。100〜200,000 で、初期設定は 5,000 です。

※ **Revert** をクリックすると、保存していない変更を取り消します。

## グループの分け方を変更する {#grouping data-alias="グループ 分け方 細かく 増やす 減らす 灰色 Group size Strictness Fine groups"}

グループの分け方は、**Settings** Tab の右のマップの上に並ぶ、次の設定で変更します。マップを作り直さなくても、すぐに **Map** Tab のグループにも反映されます。

※ **Map** Tab のグループだけを細かくするときは、**Map** Tab のツールバーの **Subgroup size** を使います。

| 設定 | 変わること |
|---|---|
| **Group size** | 何個のファイルが集まればグループにするか。ファイルの数に合わせて自動で決まる数の、何倍にするかで指定する。小さいほど、細かいグループが増える。×1/4〜×16 で、初期設定は ×1 |
| **Strictness** | どれくらい密集していればグループにするか。自動で決まる値の、何倍にするかで指定する。小さいほど、グループに入らないファイルが減る。×1/4〜×16 で、初期設定は ×1 |
| **Fine groups** | オンにすると、大きいグループを、その中の細かい集まりに分ける。初期設定はオフ |

## マップが表示されないとき {#trouble data-alias="表示されない 出ない エラー 困った No files have been placed yet trained map yet Not enough files waiting Enable the Mapping parser"}

| 表示される文字 | すること |
|---|---|
| **Enable the Mapping parser for this database in Plugin Manager.** | Plugin Manager Panel の **Collectors** Tab で、Mapping の行の、使うデータベースの列にチェックを付け、**Save** と、表示された画面の **Restart** をクリックする |
| **This database has no trained map yet. Train one in Settings.** | **Settings** Tab で **Keys** を足し、**Save and Retrain** をクリックする。**Saved map** が **Ready** に変わったら、**Map** Tab の回転矢印のアイコン（**Recompute**）をクリックする |
| **No files have been placed yet. …** | しばらく待ってから、**Map** Tab の回転矢印のアイコン（**Recompute**）をクリックする。変わらないときは、**Keys** で選択した項目の情報があるファイルを並べる |
| **Not enough files have values for the selected keys.** | 選択した項目の情報があるファイルが、少なすぎる。**Settings** Tab の **Keys** で別の項目を選択し、**Save and Retrain** をクリックする |
| **Select at least 3 files.** | 3 つ以上のファイルを選択してから、**Map Selection Only** を選択する |

※ 比べる項目の情報がないファイルは、位置が決まらず、マップの下に並びます。たとえば、**[Color] Palette** だけで作ったマップでは、色が記録されていないファイルが下に並びます。
